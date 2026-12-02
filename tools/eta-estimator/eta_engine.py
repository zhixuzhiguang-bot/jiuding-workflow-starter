"""Offline ETA kernel: opaque tasks, incremental observations, virtual allocations.

No submission, process control, science imports or network access.
"""
import argparse
import collections
import heapq
import json
import math
import sqlite3
import statistics
import time
from pathlib import Path


class Calibration:
    def __init__(self, path):
        self.db = sqlite3.connect(str(path), timeout=30)
        self.db.execute('CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, g TEXT, c REAL, t REAL)')
        self.db.execute('CREATE INDEX IF NOT EXISTS event_group ON events(g)')
        self.stats = {}

    def ingest(self, events):
        count = 0
        with self.db:
            for e in events:
                c, t = float(e['complexity']), float(e['seconds'])
                if not (math.isfinite(c) and math.isfinite(t) and c > 0 and t > 0):
                    raise ValueError('positive finite event complexity/time required')
                old = self.db.execute('SELECT g,c,t FROM events WHERE id=?', (e['id'],)).fetchone()
                record = (e['group'], c, t)
                if old and old != record:
                    raise ValueError('event identity reused with different measurement: '+e['id'])
                if not old:
                    self.db.execute('INSERT INTO events VALUES (?,?,?,?)', (e['id'],)+record)
                    count += 1
        self.stats = {g: (c, t, n) for g,c,t,n in self.db.execute('SELECT g,sum(c),sum(t),count(*) FROM events GROUP BY g')}
        return count

    def coefficient(self, stage):
        prior = stage['prior']
        weight = float(prior['complexity'])
        seconds = float(prior['seconds'])
        if not math.isfinite(weight) or not math.isfinite(seconds) or weight <= 0 or seconds <= 0:
            raise ValueError('missing/invalid benchmark is unknown, not zero')
        c,t,n = self.stats.get(stage['group'], (0.,0.,0))
        return (seconds+t)/(weight+c), n

    def duration(self, task, platform, scenario):
        total = 0.; evidence=[]
        for s in task['profiles'][platform]:
            k,n = self.coefficient(s)
            remaining = s.get('remaining_complexity',s['complexity'])
            if remaining < 0: raise ValueError('negative remaining complexity')
            # A single cold-first stage may include initialization and search;
            # it is charged once, never multiplied by the number of starts.
            scale = s.get('factors',{}).get(scenario, {'fast':.65,'central':1.,'slow':1.8}[scenario])
            value = k*remaining*scale
            total += value
            evidence.append(dict(group=s['group'],samples=n,k=k,source=s['prior']['source']))
        elapsed=max(0.,float(task.get('elapsed_seconds',0)))
        if task.get('state')=='running' and not task.get('checkpoint_bound'):
            # Right-censored running work is not a completed fast sample.
            # Prefer measured conditional survivors in normalized work units.
            survivors=[]
            if len(task['profiles'][platform]) == 1:
                s=task['profiles'][platform][0];c=s['complexity']
                survivors=[t/c0*c-elapsed for c0,t in self.db.execute('SELECT c,t FROM events WHERE g=?',(s['group'],)) if t/c0*c>elapsed]
            total=statistics.mean(survivors)*{'fast':.65,'central':1.,'slow':1.8}[scenario] if survivors else max(total-elapsed,total*.25,elapsed*{'fast':.15,'central':.5,'slow':1.}[scenario],1.)
        if task.get('state')=='running' and task.get('checkpoint_age_seconds'):
            total=max(total,task['checkpoint_age_seconds']*{'fast':.15,'central':.5,'slow':1.}[scenario])
        return max(.01,total), evidence


def simulate(tasks, resources, calibration, scenario='central'):
    """Discrete-event schedule. Persistent allocations can keep claiming until expiry.

    resources: platforms {cpu,memory_mb}; workers carry their actual allocation,
    pool eligibility, remaining walltime, persistent flag, optional running task.
    reservations are other allocations, released only at their stated horizon.
    """
    original_count=len(tasks);tasks={t['id']:t for t in tasks}
    if len(tasks)!=original_count:raise ValueError('duplicate task ID')
    pending=set(tasks);done={};events=[];seq=0;now=0.;workers={};used=collections.defaultdict(lambda:[0,0]);busy=set()
    limits=resources['platforms'];durations={};evidence={};unknown=[];available=collections.defaultdict(set)
    pool_remaining=collections.Counter(t['pool'] for t in tasks.values())
    for tid,t in tasks.items():
        for dep in t.get('dependencies',[]):
            if dep not in tasks:raise ValueError('unknown dependency '+dep)
        for p in t['profiles']:
            durations[tid,p],evidence[tid,p]=calibration.duration(t,p,scenario)
    def push(when,kind,key):
        nonlocal seq
        seq+=1;heapq.heappush(events,(float(when),seq,kind,key))
    def reserve(w):
        workers[w['id']]=dict(w);used[w['platform']][0]+=w['cpu'];used[w['platform']][1]+=w['memory_mb']
        for pool in w.get('allowed_pools',[]):available[pool,w['platform']].add(w['id'])
        push(w.get('expires_seconds',1e20),'expire',w['id'])
    def start(tid,wid):
        t=tasks[tid];w=workers[wid];busy.add(wid);pending.remove(tid)
        for pool in w.get('allowed_pools',[]):available[pool,w['platform']].discard(wid)
        duration=durations[tid,w['platform']]
        # Checkpoint restart/queue effects beyond allocation walltime are unknown.
        # Keep current task's projected runtime; no new claims after expiry.
        if now+duration>w.get('expires_seconds',1e20):unknown.append('task crosses allocation walltime: '+tid)
        push(now+duration,'finish',(tid,wid))
    for w in resources.get('workers',[]):reserve(w)
    for r in resources.get('reservations',[]):
        reserve(dict(r,id='external:'+r['id'],allowed_pools=[],persistent=False))
    for wid,w in list(workers.items()):
        if w.get('task_id') in tasks:
            start(w['task_id'],wid)
    # Heap ordering implements explicit pool priority, then estimated long-first.
    children=collections.defaultdict(list);indegree={}
    for tid in pending:
        indegree[tid]=sum(d not in done for d in tasks[tid].get('dependencies',[]))
        for d in tasks[tid].get('dependencies',[]):children[d].append(tid)
    ready=collections.defaultdict(list)
    def enqueue(tid):
        t=tasks[tid];signature=json.dumps([t['pool'],t['requests'],sorted(t['profiles'])],sort_keys=True)
        heapq.heappush(ready[signature],(-t.get('priority',0),-max(durations[tid,p] for p in t['profiles']),tid))
    for tid,n in indegree.items():
        if n==0:enqueue(tid)
    def eligible(t,w):
        req=t['requests'].get(w['platform'])
        return req and req['cpu']<=w['cpu'] and req['memory_mb']<=w['memory_mb'] and w['platform'] in t['profiles'] and t['pool'] in w.get('allowed_pools',[]) and w['id'] not in busy and not w.get('expired')
    while pending or busy:
        blocked=set()
        while any(h for g,h in ready.items() if g not in blocked):
            signature=min((g for g,h in ready.items() if h and g not in blocked),key=lambda g:ready[g][0])
            record=ready[signature][0];tid=record[2];t=tasks[tid]
            candidates=set().union(*(available[t['pool'],p] for p in t['profiles']))
            options=[workers[wid] for wid in candidates if eligible(t,workers[wid])]
            if options:
                heapq.heappop(ready[signature]);w=min(options,key=lambda w:durations[tid,w['platform']]);start(tid,w['id']);continue
            # New allocations obey current QOS. Existing persistent workers above
            # QOS remain usable; external allocations are accounted independently.
            options=[]
            for p,req in t['requests'].items():
                if p not in limits or p not in t['profiles']:continue
                limit=limits[p]
                if used[p][0]+req['cpu']<=limit['cpu'] and used[p][1]+req['memory_mb']<=limit['memory_mb']:
                    options.append(p)
            if options:
                heapq.heappop(ready[signature])
                p=min(options,key=lambda p:durations[tid,p]);req=t['requests'][p]
                wid='virtual:'+str(seq)+':'+tid
                reserve(dict(id=wid,platform=p,cpu=req['cpu'],memory_mb=req['memory_mb'],allowed_pools=[t['pool']],persistent=t.get('persistent_worker',False),expires_seconds=now+t.get('allocation_walltime_seconds',1e20)))
                start(tid,wid)
            else:blocked.add(signature)
        if not events:break
        now,_,kind,key=heapq.heappop(events)
        if now>=1e20:break
        if kind=='expire':
            if key not in workers:continue
            w=workers[key];w['expired']=True
            for pool in w.get('allowed_pools',[]):available[pool,w['platform']].discard(key)
            if key in busy:continue
            used[w['platform']][0]-=w['cpu'];used[w['platform']][1]-=w['memory_mb'];del workers[key]
        else:
            tid,wid=key;done[tid]=now;busy.remove(wid);w=workers[wid]
            pool_remaining[tasks[tid]['pool']]-=1
            if not w.get('persistent') or w.get('expired'):
                used[w['platform']][0]-=w['cpu'];used[w['platform']][1]-=w['memory_mb'];del workers[wid]
            else:
                for pool in w.get('allowed_pools',[]):available[pool,w['platform']].add(wid)
            # The deployed continuous worker exits once its authoritative pool is
            # complete; it does not hold an idle allocation until walltime.
            if pool_remaining[tasks[tid]['pool']]==0:
                for idle,worker in list(workers.items()):
                    pools=worker.get('allowed_pools',[])
                    if worker.get('persistent') and idle not in busy and pools and all(pool_remaining[p]==0 for p in pools):
                        for p in pools:available[p,worker['platform']].discard(idle)
                        used[worker['platform']][0]-=worker['cpu'];used[worker['platform']][1]-=worker['memory_mb'];del workers[idle]
            for child in children[tid]:
                indegree[child]-=1
                if indegree[child]==0:enqueue(child)
    return dict(seconds=max(done.values(),default=0) if len(done)==len(tasks) else None,
                finish_by_id=done,unresolved=sorted(pending),walltime_crossings=len(set(unknown)),
                samples=sum(n for _,_,n in calibration.stats.values()))


def estimate(document, state_path):
    started=time.perf_counter();cal=Calibration(state_path)
    try:
        added=cal.ingest(document.get('events',[]))
        results={case:simulate(document['tasks'],document['resources'],cal,case) for case in ('fast','central','slow')}
        return dict(version='eta-v1',updated_at=document['sampled_at'],scenarios=results,new_events=added,
                    groups={g:dict(complexity=c,seconds=t,samples=n) for g,(c,t,n) in cal.stats.items()},
                    assumptions=document.get('assumptions',[]),elapsed_seconds=time.perf_counter()-started)
    finally:cal.db.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--state',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    result=estimate(json.loads(Path(a.input).read_text(encoding='utf-8')),a.state)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
