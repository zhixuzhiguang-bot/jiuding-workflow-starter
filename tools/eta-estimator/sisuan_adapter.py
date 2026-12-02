"""Project complexity mappings; the kernel only receives opaque task IDs.

Called by existing publishers, not a second refresh daemon.
"""
from pathlib import Path
import collections,datetime,hashlib,json,os,time
from eta_engine import estimate

HERE=Path(__file__).resolve().parent
CONFIG_PATH=Path(os.environ.get('ETA_ADAPTER_CONFIG', HERE/'adapter.config.json'))
CONFIG=json.loads(CONFIG_PATH.read_text(encoding='utf-8')) if CONFIG_PATH.exists() else {}
def configured_path(key):
    if key not in CONFIG: raise ValueError('Set '+key+' in '+str(CONFIG_PATH))
    p=Path(CONFIG[key]).expanduser()
    return p if p.is_absolute() else CONFIG_PATH.parent/p
# Project adapter input loading is explicit; importing the module has no side effects.
MAPPING=[];BYID={};ORDER={};LOCAL_REQUEST_MEMORY={};BENCH={}
def configure():
    global FIX,LFL,STATE,MAPPING,BYID,ORDER,LOCAL_REQUEST_MEMORY,BENCH
    FIX=configured_path('project_inputs');LFL=configured_path('telemetry_dir');STATE=configured_path('state_dir')
    STATE.mkdir(parents=True,exist_ok=True)
    MAPPING=json.loads((FIX/'target_mapping.json').read_text())
    BYID={m['id']:m for m in MAPPING}
    task_rows=json.loads((FIX/'tasks.json').read_text())['tasks']
    ORDER={t['id']:t['estimated_duration_s'] for t in task_rows}
    LOCAL_REQUEST_MEMORY={t['id']:min(4096,t['resources']['memory_mb']) for t in task_rows}
    BENCH=json.loads(configured_path('benchmark').read_text())

def save(path,value):
    temp=path.with_name(path.name+'.'+str(os.getpid())+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,path)

def complexity(key):
    n,z=key['nX'],key['nZ'];q=21952 if key['panel']=='joint' else 0
    # FT's fixed 1000 epochs remain in k's documented reference budget.
    c=z*(n+q)
    return dict(cold=c,warm=10*c,output=z*(q+50+1681+9*n))

def profiles(key,platform,progress=None):
    panel,method=key['panel'],key['optimizer'];c=complexity(key)
    ref=complexity(dict(nX=1000,nZ=1000,panel=panel))
    if panel=='joint' and method=='pattern':
        cold=BENCH['cold_first_start_seconds'];warm=BENCH['warm_following_starts_seconds']
        # Only test50/common64k timing is observed; full prediction work is
        # explicitly extrapolated by kernel node/query workload, not zero-filled.
        output=BENCH['evaluation_seconds']*ref['output']/(1000*(64000+50))
        source='local fixed21952 MC1: cold-first includes initialization+search; test50/common64k evaluation extrapolation'
    else:
        base=(11*{'mlp':.00034,'cnn':.00028,'pattern':.00003}[method]*ref['cold'] if panel=='joint' else {'pattern':34.2,'mlp':3140.8,'cnn':1627.5}[method])
        cold=base/11;warm=base*10/11;output=base*.1
        source='REDUCED_33900_ESTIMATE central model: first/warm split proxy; output 10% reserve; fixed 1000 FT epochs'
    values=dict(cold=cold,warm=warm,output=output)
    rows=[]
    for phase in ('cold','warm','output'):
        rem=c[phase]
        if progress:
            completed=progress.get('completed_starts',0)
            if phase=='cold' and completed>=1:rem=0
            if phase=='warm':rem=c['warm']*max(0,11-max(1,completed))/10
        rows.append(dict(group=f'fixed21952-v2|{platform}|{panel}|{method}|{phase}',complexity=c[phase],remaining_complexity=rem,
                         prior=dict(complexity=ref[phase],seconds=values[phase],source=source+(' ; HPC transfer assumption until same-platform samples' if platform=='hpc' else ''))))
    return rows

def build(raw, combined):
    telemetry=raw['eta_v2'];stamp=telemetry['sampled_at'];epoch=datetime.datetime.fromisoformat(stamp).timestamp()
    policy_path=FIX/'resource_policy.json'
    policy=json.loads(policy_path.read_text()) if policy_path.exists() else dict(worker_budget_cpu=4,worker_memory_mb=16384)
    future_cpu=int(policy['worker_budget_cpu']);future_memory=int(policy['worker_memory_mb'])
    assumptions=[
      'Cold-first includes input preparation, initialization/cache and first search; not separately measured pure initialization.',
      'Fixed T2 complexities: cold=nZ*(nX+Q), warm=10*cold, output=nZ*(Q+50+1681+9*nX); Q=21952 joint,0 binary. FT reference retains1000epochs.',
      'Missing phase samples use explicit benchmark/model priors, one reference workload prior weight; local/HPC groups remain separate.',
      'Fast/slow are model sensitivity scenarios, not empirical confidence bounds. Slow unfinished work uses conditional survivors or an elapsed-time tail assumption.',
      f'Persistent T2 allocations retain their observed CPU/RAM until expiry; future allocations use current QOS and policy {future_cpu}CPU/{future_memory}MiB. Worker/task-to-allocation pairing is approximate within observed worker pool.',
      'Crossing allocation walltime keeps projected task occupancy conditionally; checkpoint restart and queue delay are not simulated.',
      'Legacy adaptive T2 tail has unknown final refinement depth: conditional residual0.15/0.5/1 times elapsed, not a convergence guarantee.',
      'LAL post reuse/import time has no measured full-gate sample; shown separately as unknown, never replaced by4000 repeated evaluations.',
      'Priority uses pool manifest estimated_duration and current task ID tie break; retry aging unavailable is an explicit order approximation.'
    ]
    status={x['id']:x for x in combined['items']};attempts={x['id']:x for x in telemetry['t2_attempts']}
    events=[];tasks=[];cards={};workers=[];reservations=[];unknown_cards=set()
    # Only immutable observed phase events; copied/resumed starts are excluded.
    measured=dict(telemetry.get('t2_measurements',{}))
    for r in attempts.values():
        if r['state']!='complete' or not r['worker'].startswith('local'):continue
        token=r['token']
        if token in measured:continue
        p=Path(r['directory'])
        try:
            if json.loads((p/'resume_provenance.json').read_text()).get('copied'):continue
            a=(p/'fit_round00_start00.json').stat().st_mtime;b=(p/'fit_round00_start10.json').stat().st_mtime
            if r['started']<a<b<r['finished']:measured[token]=dict(id=r['id'],platform='local',cold=a-r['started'],warm=b-a,output=r['finished']-b)
        except (OSError,ValueError):pass
    for token,v in measured.items():
        if 'skip' in v or v['id'] not in BYID:continue
        k=BYID[v['id']]['science_key'];cs=complexity(k)
        for phase in ('cold','warm','output'):
            if v[phase]>0:events.append(dict(id=token+':'+phase,group=f"fixed21952-v2|{v['platform']}|{k['panel']}|{k['optimizer']}|{phase}",complexity=cs[phase],seconds=v[phase]))
    legacy=[];local_active=[];hpc_active=[]
    for m in MAPPING:
        tid=m['id'];s=status.get(tid,dict(state='queued'));k=m['science_key']
        if s['state']=='complete':continue
        card='t2';cards[tid]=card
        if s['state'] in ('failed','quarantined'):assumptions.append('unresolved retry state: '+tid)
        platform='local' if (s.get('worker') or '').startswith('local') else 'hpc'
        elapsed=max(0,epoch-(s.get('started_at') or epoch))
        if m['version']=='adaptive-v1':
            if s['state']=='running':
                # Imported pilot lease timestamps are not scientific start times.
                # Their elapsed horizon remains explicitly conditional.
                ss=dict(group='adaptive-v1|'+platform+'|'+k['panel']+'|'+k['optimizer'],complexity=1,prior=dict(complexity=1,seconds=max(elapsed,60),source='unresolved adaptive tail; elapsed conditional horizon, no completed-sample calibration'))
                t=dict(id=tid,pool='legacy',profiles={platform:[ss]},requests={platform:dict(cpu=4 if platform=='hpc' else 1,memory_mb=16384 if platform=='hpc' else 4096)},state='running',elapsed_seconds=elapsed,priority=0)
                tasks.append(t);legacy.append(t)
            else:
                assumptions.append('legacy nonrunning unresolved: '+tid);unknown_cards.add('t2')
            continue
        prog=telemetry.get('t2_progress',{}).get(tid)
        if platform=='local' and s['state']=='running':
            try:
                folder=Path(attempts[tid]['directory']);prog=json.loads((folder/'status.json').read_text());count=prog.get('completed_starts',0)
                last=(folder/f'fit_round00_start{count-1:02d}.json').stat().st_mtime if count else attempts[tid]['started']
                prog['last_checkpoint']=max(attempts[tid]['started'],last)
            except (KeyError,OSError,ValueError):pass
        t=dict(id=tid,pool='t2',profiles={p:profiles(k,p,prog if s['state']=='running' else None) for p in ('local','hpc')},
               requests=dict(local=dict(cpu=1,memory_mb=LOCAL_REQUEST_MEMORY[tid]),hpc=dict(cpu=future_cpu,memory_mb=future_memory)),state=s['state'],elapsed_seconds=elapsed,
               checkpoint_bound=bool(prog),priority=ORDER.get(tid,0),persistent_worker=True,allocation_walltime_seconds=6*86400)
        # Beyond the last checkpoint's expected duration, include an unfinished
        # tail rather than believing a stale progress marker means near-zero work.
        if prog and s['state']=='running':
            age=max(0,epoch-(prog.get('last_checkpoint') or s.get('started_at') or epoch))
            t['checkpoint_age_seconds']=age
        tasks.append(t)
        if s['state']=='running':(local_active if platform=='local' else hpc_active).append(tid)
    # LAL events preserve receipt-level identity and the original method/version.
    groups=collections.defaultdict(list)
    def lalgroup(stage,panel,n,method):return f'LAL-T1|hpc|{stage}|{panel}|{n}|{method}'
    seen_lal=set()
    for e in telemetry['lal_events']:
        g=lalgroup(e['stage'],e['panel'],e['n'],e['method']);groups[g].append(e['seconds'])
        if g in seen_lal:events.append(dict(id='lal:'+e['id'],group=g,complexity=1,seconds=e['seconds']))
        seen_lal.add(g)
    lalkeys={tuple(x['key']):'lal:'+hashlib.sha256(json.dumps(x['key']).encode()).hexdigest()[:24] for x in telemetry['lal_missing']}
    laljobs={}
    for row in telemetry['lal_missing']:
        stage,mc,panel,n,method=row['key'];tid=lalkeys[tuple(row['key'])];g=lalgroup(stage,panel,n,method)
        values=groups.get(g)
        if not values:
            assumptions.append('unknown LAL stage benchmark: '+g);unknown_cards.add(f'lal:{n}:{panel}');continue
        # One existing receipt is the prior; exclude that same receipt event to
        # avoid treating a single measurement twice. All events remain deduped.
        prior=values[0];deps=[]
        if stage=='evaluate':deps=[lalkeys[k] for k in lalkeys if k==('fit',mc,panel,n,method)]
        if stage=='gather':deps=[v for k,v in lalkeys.items() if k[0]=='evaluate' and k[1:4]==(mc,panel,n)]
        s=dict(group=g,complexity=1,prior=dict(complexity=1,seconds=prior,source='existing same-version LAL receipt benchmark'))
        job=row.get('job');progress=row.get('completed_starts')
        if progress is not None:s['remaining_complexity']=max(0,11-progress)/11
        age=max(0,epoch-row['last_checkpoint']) if row.get('last_checkpoint') else ((job or {}).get('elapsed') or 0)
        t=dict(id=tid,pool='lal',profiles={'hpc':[s]},requests={'hpc':dict(cpu=1,memory_mb=4096)},dependencies=deps,state='running' if job else 'queued',elapsed_seconds=(job or {}).get('elapsed') or 0,checkpoint_bound=progress is not None,checkpoint_age_seconds=age,priority=-10000)
        tasks.append(t);cards[tid]=f'lal:{n}:{panel}'
        if job:laljobs[job['id']]=tid
    # Resource accounting includes every live allocation once.
    queue=[r for r in telemetry['queue'] if r['state'] in ('RUNNING','COMPLETING')]
    newjobs=[r for r in queue if r['role']=='t2_new'];other=[r for r in queue if r['role']!='t2_new']
    draining=telemetry.get('draining_allocations',{})
    byworker={r['worker']:r['id'] for r in telemetry['t2_attempts'] if r['state']=='running'}
    drain_tasks={job:byworker.get(v['worker']) for job,v in draining.items()}
    ordinary=iter(tid for tid in hpc_active if tid not in set(drain_tasks.values()))
    for row in newjobs:
        expires=max(1,min(row['wall_remaining'] or 86400,6*86400-(row.get('elapsed') or 0)))
        isdrain=row['id'] in draining
        tid=drain_tasks.get(row['id']) if isdrain else next(ordinary,None)
        workers.append(dict(id='slurm:'+row['id'],platform='hpc',cpu=row['cpu'],memory_mb=row['memory_mb'],allowed_pools=[] if isdrain else ['t2'],persistent=not isdrain,draining=isdrain,expires_seconds=1 if isdrain and tid is None else expires,task_id=tid))
    if draining:assumptions.append('Exact old allocation drain map: complete current task then release CPU/RAM, no further claims; idle draining allocation release modeled as1second pending Slurm confirmation.')
    remaining_legacy=list(legacy)
    for row in other:
        tid=laljobs.get(row['id']);matched=None
        if not tid and row['role']=='other' and row['name'].startswith('t2') and remaining_legacy:
            matched=next((x for x in remaining_legacy if 'hpc' in x['profiles']),None)
            if matched:tid=matched['id'];remaining_legacy.remove(matched)
        obj=dict(id='slurm:'+row['id'],platform='hpc',cpu=row['cpu'],memory_mb=row['memory_mb'],expires_seconds=row['wall_remaining'] or 86400)
        if tid:workers.append(dict(obj,task_id=tid,persistent=False,allowed_pools=[]))
        else:reservations.append(obj)
    local_task_by_slot={int(x['worker'].split('_')[1]):x['id'] for x in combined['items'] if x.get('state')=='running' and (x.get('worker') or '').startswith('localv2_')}
    for i in range(16):
        workers.append(dict(id='local:'+str(i),platform='local',cpu=1,memory_mb=json.loads((FIX/('local_worker_'+str(i)+'.json')).read_text())['capacity']['memory_mb'],allowed_pools=['t2'],persistent=True,expires_seconds=1e20,task_id=local_task_by_slot.get(i)))
    for t in remaining_legacy:
        if 'local' in t['profiles']:workers.append(dict(id='local-legacy:'+t['id'],platform='local',cpu=1,memory_mb=4096,allowed_pools=[],persistent=False,task_id=t['id']))
    missing_running=(set(hpc_active)-{w.get('task_id') for w in workers})|{t['id'] for t in remaining_legacy if 'hpc' in t['profiles']}
    if missing_running:assumptions.append('running allocation mapping missing: '+str(len(missing_running)))
    present={t['id'] for t in tasks}
    for task in tasks:
        lost=set(task.get('dependencies',[]))-present
        if lost:
            unknown_cards.add(cards[task['id']]);task['dependencies']=[d for d in task['dependencies'] if d in present]
    # Existing local manager is capped at16; actual configured allocation4GiB.
    import ctypes
    class MemoryStatus(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(x,ctypes.c_ulonglong) for x in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]
    mem=MemoryStatus();mem.length=ctypes.sizeof(mem)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):raise OSError('local memory telemetry unavailable')
    local=dict(cpu=min(16,os.cpu_count() or 1),memory_mb=mem.total/1024**2)
    assumptions.append(f'Local manager16 slots; actual configured capacities4GiB/2GiB/14x1GiB (not OS-reserved RAM); task eligibility uses preserved small-task requirements capped4GiB. Actual RAM total{mem.total/1024**3:.2f}GiB, available{mem.available/1024**3:.2f}GiB; existing workers kept, new admission uses total RAM.')
    resources=dict(platforms=dict(hpc=telemetry['qos'],local=local),workers=workers,reservations=reservations)
    completed_cards=[f'lal:{n}:{panel}' for n,v in raw['large'].items() for panel,pv in v.get('panels',{}).items() if pv['complete_mc']==1000]
    if combined['counts']['complete']==33900:completed_cards.append('t2')
    return dict(sampled_at=stamp,tasks=tasks,resources=resources,events=events,assumptions=assumptions,unknown_cards=sorted(unknown_cards),completed_cards=completed_cards),cards

def run_cached(raw=None, combined=None, force=False):
    import msvcrt
    configure()
    entry=time.perf_counter()
    raw=raw or json.loads((LFL/'latest_sample.json').read_text(encoding='utf-8'))
    combined=combined or json.loads(configured_path('combined_status').read_text())
    if 'eta_v2' not in raw:raise ValueError('fresh ETA telemetry not available yet')
    stamp=raw['eta_v2']['sampled_at'];target=STATE/'latest.json'
    if target.exists() and not force:
        cached=json.loads(target.read_text(encoding='utf-8'))
        if cached['updated_at']==stamp:return cached
    lock=(STATE/'publish.lock').open('a+');lock.seek(0);lock.write('1');lock.flush();lock.seek(0)
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        lock.close()
        if target.exists():return json.loads(target.read_text(encoding='utf-8'))
        raise RuntimeError('ETA publisher initializing')
    try:
        document,cards=build(raw,combined);result=estimate(document,STATE/'events.sqlite3')
        summaries={card:dict(fast=0,central=0,slow=0) for card in document['completed_cards']}
        for card in sorted(set(cards.values())):
            ids=[tid for tid,c in cards.items() if c==card]
            vals={case:max((s['finish_by_id'].get(tid,0) for tid in ids),default=0) if not set(ids)&set(s['unresolved']) else None for case,s in result['scenarios'].items()}
            summaries[card]=vals
        for card in document['unknown_cards']:summaries[card]=dict(fast=None,central=None,slow=None)
        result['cards']=summaries;result['resource_evidence']=dict(qos=raw['eta_v2']['qos'],running_allocations=len(document['resources']['workers'])+len(document['resources']['reservations']),hpc_allocated_cpu=sum(w['cpu'] for w in document['resources']['workers']+document['resources']['reservations'] if w['platform']=='hpc'),persistent_hpc_workers=sum(w['platform']=='hpc' and w.get('persistent',False) for w in document['resources']['workers']))
        result['resource_evidence']['future_t2_hpc_request']=next((t['requests']['hpc'] for t in document['tasks'] if t['pool']=='t2'),None)
        result['resource_evidence']['actual_persistent_allocation_classes']=dict(collections.Counter(str(w['cpu'])+'CPU/'+str(w['memory_mb'])+'MiB' for w in document['resources']['workers'] if w['platform']=='hpc' and (w.get('persistent') or w.get('draining'))))
        result['resource_evidence']['draining_hpc_workers']=sum(w.get('draining',False) for w in document['resources']['workers'] if w['platform']=='hpc')
        result['collector_seconds']=raw['eta_v2']['collector_seconds'];result['task_count']=len(document['tasks'])
        coeff={}
        for task in document['tasks']:
            for stages in task['profiles'].values():
                for stage in stages:
                    g=stage['group'];prior=stage['prior'];obs=result['groups'].get(g,dict(complexity=0,seconds=0,samples=0))
                    coeff[g]=dict(prior=prior,observed=obs,k=(prior['seconds']+obs['seconds'])/(prior['complexity']+obs['complexity']))
        result['coefficients']=coeff
        # Keep a real reproducible input once; current compact output each refresh.
        if force or not (STATE/'example_input.json').exists():save(STATE/'example_input.json',document)
        for s in result['scenarios'].values():s.pop('finish_by_id',None)
        result['adapter_total_seconds']=time.perf_counter()-entry
        if force:save(STATE/'example_output.json',result)
        save(target,result);return result
    finally:
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()

def widget_fields(result,card):
    v=result['cards'].get(card,dict(fast=None,central=None,slow=None));central=v['central']
    if central is None:return dict(eta_seconds=None,eta_label='正在估算：存在未解析依赖/资源',eta_updated_at=result['updated_at'])
    days=lambda x:round(x/86400,2)
    return dict(eta_seconds=round(central),eta_lower_seconds=round(v['fast']),eta_upper_seconds=round(v['slow']),eta_preliminary=True,eta_updated_at=result['updated_at'],eta_method='sisuan-eta-v1-stage-workload-virtual-allocations',
                eta_label=f"条件估计{days(central)}天（{days(v['fast'])}–{days(v['slow'])}天）" if central else '已完成',
                eta_detail=f"分阶段计算量+真实allocation；{result['new_events']}条新增计时；QOS {result['resource_evidence']['qos']['cpu']}CPU；自适应尾部/到期续作按条件估计，post导入耗时待样本",
                eta_evidence=dict(module=str(HERE/'eta_engine.py'),samples=sum(g['samples'] for g in result['groups'].values()),compute_seconds=result['elapsed_seconds'],resource=result['resource_evidence']),
                overall_eta_seconds=None,overall_eta_label='旧自适应尾部/最终工件复用尚有条件假设',overall_eta_detail='详见独立ETA模块实际输入和假设；不重复计4000格post拟合/评价')

if __name__=='__main__':
    value=run_cached(force=True);print(json.dumps(dict(cards=value['cards'],elapsed_seconds=value['elapsed_seconds'],new_events=value['new_events'],resources=value['resource_evidence']),ensure_ascii=False,indent=2))
