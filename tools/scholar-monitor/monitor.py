"""Independent daily timer. Running --once is distinct from enabling --loop."""
import argparse,copy,datetime as dt,hashlib,json,os,sys,time,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'mail-monitor'))
from event_runtime import Store,atomic,lock,sha,now,due_daily,ZONE
import scholar_read as reader
DEFAULT_STATE=Path(os.environ.get('SCHOLAR_STATE',str(Path(__file__).with_name('state'))))
def observe(store,baseline=reader.BASELINE,read_fn=reader.run):
    with lock(store.root/'collection.lock'):
        legacy_bytes=baseline.read_bytes();legacy=json.loads(legacy_bytes.decode('utf-8-sig'))
        legacy_hash=hashlib.sha256(legacy_bytes).hexdigest()
        # Current canonical input is checked every time; after formal handover its original hash is pinned.
        obs_hash=sha({'total':legacy['observation_baseline']['citation_total'],'papers':legacy['observation_baseline']['paper_level_counts']})
        anchor=store.get('observation_anchor')
        if anchor and anchor!=obs_hash:
            with store.db:event=store.failure('scholar','canonical observation changed; run explicit reconcile-baseline')
            return {'status':'blocked','error':'canonical observation changed; reconcile-baseline required','event_id':event}
        # Analysis changes refresh from the legacy owner; collector observation remains local.
        local=store.get('checkpoint')
        snapshot=copy.deepcopy(legacy)
        if local:
            snapshot['observation_baseline']=local['observation_baseline']
            snapshot['previous_observation_baseline']=local.get('previous_observation_baseline')
        run=store.root/'runs'/(dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8])
        run.mkdir(parents=True);source=run/'input.json';atomic(source,snapshot)
        input_hash=hashlib.sha256(source.read_bytes()).hexdigest()
        atomic(run/'STARTED.json',{'at':now(),'legacy_hash':legacy_hash})
        r=read_fn(run,source)
        if hashlib.sha256(baseline.read_bytes()).hexdigest()!=legacy_hash:
            r.update(status='blocked',error='concurrent_baseline_change',concurrent_baseline_change=True)
        atomic(run/'OBSERVATION.json',r)
        if r['status']!='success':
            with store.db:
                store.put('last_failure',{'signature':sha({'error':r.get('error')}),'at':now(),'evidence':str(run/'OBSERVATION.json')})
                event=store.failure('scholar',r.get('error','unknown'),str(run/'OBSERVATION.json'))
            return {'status':'blocked','evidence':str(run/'OBSERVATION.json'),'error':r.get('error'),'event_id':event}
        after=r['after'];counts={k:v['count'] for k,v in after['papers'].items()}
        updated=copy.deepcopy(snapshot)
        updated['previous_observation_baseline']=snapshot['observation_baseline']
        updated['observation_baseline']={'observed_at':r['observed_at'],'citation_total':after['citation_total'],'paper_level_counts':counts,'source':str(run/'OBSERVATION.json'),'authoritative':True}
        event=None
        with store.db:
            if r['diff']['increases'] or r['diff']['total_delta']>0:
                packet={'schema_version':1,'source_type':'scholar','source_id':reader.PROFILE_ID,'event_type':'citation_count_increase_needs_identification','observed_at':r['observed_at'],'profile_url':reader.PROFILE,'before':r['before'],'after':after,'diff':r['diff'],'new_candidates':[],'identity_status':'not_identified','checkpoint_before_hash':input_hash,'legacy_checkpoint_hash':legacy_hash,'evidence_paths':[str(run/'OBSERVATION.json')],'historical_pending_preserved':True}
                event=store.enqueue(packet)
                pending=store.get('pending_events',{})
                pending[event]={'status':'needs_analysis','diff':r['diff'],'observed_at':r['observed_at'],'analysis':None}
                store.put('pending_events',pending)
            if r['diff']['decreases'] or r['diff']['total_delta']<0:
                reviews=store.get('correction_reviews',[]);reviews.append({'at':now(),'diff':r['diff'],'evidence':str(run/'OBSERVATION.json')});store.put('correction_reviews',reviews)
            # Event and new observation commit in ONE transaction. Old pending/aliases/reported unchanged.
            store.put('observation_anchor',obs_hash);store.put('checkpoint',updated)
            store.put('last_success',now());store.put('last_failure',None)
            store.recovered('scholar')
        return {'status':'success','event_id':event,'diff':r['diff'],'evidence':str(run/'OBSERVATION.json')}
def reconcile(store,baseline):
    with lock(store.root/'collection.lock'):
        legacy=json.loads(baseline.read_text(encoding='utf-8-sig'));obs=legacy['observation_baseline']
        with store.db:
            store.put('checkpoint',legacy);store.put('observation_anchor',sha({'total':obs['citation_total'],'papers':obs['paper_level_counts']}))
            store.put('reconcile_receipt',{'at':now(),'baseline':str(baseline),'pending_events_preserved':True})
def analysis_record(store,path):
    data=json.loads(path.read_text(encoding='utf-8-sig'));eid=data['event_id']
    with store.db:
        pending=store.get('pending_events',{})
        if eid not in pending:raise ValueError('unknown count event')
        pending[eid].update(status='analysis_recorded',analysis=data['analysis'],analysis_recorded_at=now())
        store.put('pending_events',pending)
    return {'event_id':eid,'status':'analysis_recorded','report_delivery_changed':False}
def main():
    p=argparse.ArgumentParser();p.add_argument('--state',type=Path,default=DEFAULT_STATE);p.add_argument('--baseline',type=Path,default=reader.BASELINE)
    p.add_argument('--loop',action='store_true');p.add_argument('--dispatch',action='store_true');p.add_argument('--cli')
    p.add_argument('--analysis',type=Path);p.add_argument('--reconcile-baseline',action='store_true');p.add_argument('--status',action='store_true');a=p.parse_args()
    if a.dispatch and not a.cli:p.error('--dispatch requires explicit --cli')
    s=Store(a.state)
    if a.analysis:print(json.dumps(analysis_record(s,a.analysis)));return
    if a.reconcile_baseline:reconcile(s,a.baseline);print('baseline_reconciled_pending_preserved');return
    if a.status:print(json.dumps({'checkpoint':s.get('checkpoint'),'pending_events':s.get('pending_events',{}),'correction_reviews':s.get('correction_reviews',[])},ensure_ascii=False));return
    with lock(a.state/('timer.lock' if a.loop else 'once.lock')):
        while True:
            if a.loop and (s.root/'STOP').exists():break
            at=dt.datetime.now(dt.timezone.utc)
            atomic(s.root/'runtime_status.json',{'pid':os.getpid(),'status':'running','phase':'checking','heartbeat':now()})
            if not a.loop or (due_daily(at,s.get('daily_success')) and time.time()>=s.get('retry_at',0)):
                try:r=observe(s,a.baseline)
                except Exception as e:
                    with s.db:event=s.failure('scholar',str(e))
                    r={'status':'blocked','error':str(e),'event_id':event}
                with s.db:
                    s.put('last_run',r);s.put('retry_at',time.time()+1800)
                    if r['status']=='success':s.put('daily_success',at.astimezone(ZONE).date().isoformat())
                print(json.dumps(r,ensure_ascii=False),flush=True)
            if a.dispatch:s.dispatch(a.cli)
            local=at.astimezone(ZONE)
            nextday=local.date()+dt.timedelta(days=1 if s.get('daily_success')==local.date().isoformat() else 0)
            nextcheck=dt.datetime.combine(nextday,dt.time(9),ZONE)
            if nextcheck<=local:nextcheck=dt.datetime.fromtimestamp(s.get('retry_at',time.time()),ZONE)
            atomic(s.root/'runtime_status.json',{'pid':os.getpid(),'status':'running','phase':'waiting','heartbeat':now(),'next_check':nextcheck.isoformat(),'last_run':s.get('last_run')})
            if not a.loop:break
            time.sleep(30)
        if a.loop:atomic(s.root/'runtime_status.json',{'pid':os.getpid(),'status':'stopped','at':now()})
if __name__=='__main__':main()
