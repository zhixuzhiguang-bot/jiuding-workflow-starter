"""Piggyback on LAL's existing SSH refresh. Read-only science; bounded status reads."""
def collect_eta_v2(keys, sampled_at, config):
    import pathlib,json,sqlite3,subprocess,time,re,collections
    tick=time.monotonic();P=pathlib.Path
    root=P(config['large_root'])
    fixed=P(config['fixed_root'])
    cachepath=P(config['cache_path'])
    try:cache=json.loads(cachepath.read_text())
    except (OSError,ValueError):cache={'progress':{},'cursor':0}
    def elapsed(s):
        days=0
        if '-' in s:d,s=s.split('-',1);days=int(d)
        try:return days*86400+sum(int(x)*60**i for i,x in enumerate(reversed(s.split(':'))))
        except ValueError:return None
    def memory(s,cpu=1):
        m=re.fullmatch(r'([0-9.]+)([KMGTP]?)([cn]?)',s)
        if not m:return None
        return float(m[1])*{'':1,'K':1/1024,'M':1,'G':1024,'T':1024**2,'P':1024**3}[m[2]]*(cpu if m[3]=='c' else 1)
    names=set()
    for p in (fixed/'controller/intents').glob('*.json'):
        try:names.add(json.loads(p.read_text())['name'])
        except (OSError,ValueError,KeyError):pass
    queue=[]
    for line in subprocess.check_output(['squeue','-r','-h','-u',config['slurm_user'],'-o','%i|%j|%T|%C|%m|%L|%M|%R'],text=True,timeout=15).splitlines():
        jid,name,state,cpu,mem,left,age,reason=line.strip().split('|')
        queue.append(dict(id=jid,name=name,state=state,cpu=int(cpu),memory_mb=memory(mem,int(cpu)),wall_remaining=elapsed(left),elapsed=elapsed(age),reason=reason,role='t2_new' if name in names else 'lal' if name.startswith('lfllarg_') else 'other'))
    raw=subprocess.check_output(['sacctmgr','-n','-P','show','qos','normal','format=Name,MaxTRESPU'],text=True,timeout=10)
    tres=next(x.split('|')[1] for x in raw.splitlines() if x.startswith('normal|'))
    qos=dict(cpu=int(re.search(r'(?:^|,)cpu=(\d+)',tres)[1]),memory_mb=memory(re.search(r'(?:^|,)mem=([^,]+)',tres)[1]))
    # Existing cached receipt measurements, not another artifact scan.
    old=json.loads((P(config['prior_measurements'])).read_text())
    lal_events=[]
    for path,seconds in old.get('samples',{}).items():
        stage,mc,panel,n,method=P(path).stem.split('_',4)
        lal_events.append(dict(id=path,stage=stage,panel=panel,n=int(n),method=method,seconds=seconds))
    missing=[];methods=('simple_arithmetic_T','arithmetic_T_mlp','arithmetic_T_cnn','direct_mlp','direct_cnn')
    running={}
    for row in queue:
        if row['state']!='RUNNING' or not row['name'].startswith('lfllarg_') or '_' not in row['id']:continue
        token=row['name'][8:]
        try:
            req=json.loads((root/'controller_immediate/intents'/f'{token}.json').read_text())['request']
            key=dict(zip(map(str,req['indices']),req['keys']))[row['id'].split('_')[1]]
            running[tuple(key)]=row
        except (OSError,KeyError,ValueError):continue
    for n in (1000,5000):
        for panel in ('joint','binary'):
            for mc in range(1,1001):
                wanted=[('fit',mc,panel,n,m) for m in methods]+[('evaluate',mc,panel,n,m) for m in methods+('core_KDE',)]+[('gather',mc,panel,n,'')]
                for k in wanted:
                    if k in keys:continue
                    item=dict(key=k,job=running.get(k))
                    if k[0]=='fit':
                        folder=root/f'output/fits/mc_{mc:05d}_{panel}_{n}'/k[4]/'checkpoints'
                        # Only the handful of unfinished LAL cells.
                        files=list(folder.glob('start_*.json'));item['completed_starts']=len(files)
                        item['last_checkpoint']=max((f.stat().st_mtime for f in files),default=None)
                    missing.append(item)
    # Current attempts only; attempt token is the immutable observation ID.
    with sqlite3.connect(P(config['pool_database']).resolve().as_uri()+'?mode=ro',uri=True) as db:
        rows=[dict(zip(('id','token','worker','started','finished','directory','state'),r)) for r in db.execute('SELECT t.id,a.token,a.worker_id,a.started_at,a.finished_at,a.result_dir,t.state FROM tasks t JOIN attempts a ON t.current_token=a.token WHERE t.state IN (\'running\',\'complete\')')]
    active=[r for r in rows if r['state']=='running'];progress=cache['progress'];cursor=cache.get('cursor',0)
    chosen=[active[(cursor+i)%len(active)] for i in range(min(24,len(active)))] if active else []
    for r in chosen:
        try:
            p=P(r['directory'])/'status.json';s=json.loads(p.read_text())
            count=s.get('completed_starts',0);checkpoint=(p.parent/f'fit_round00_start{count-1:02d}.json') if count else None
            last=max(r['started'],checkpoint.stat().st_mtime) if checkpoint and checkpoint.exists() else r['started']
            progress[r['id']]=dict(token=r['token'],sampled=time.time(),completed_starts=count,start_count=s.get('start_count',11),state=s.get('state'),updated=s.get('updated_unix'),last_checkpoint=last)
        except (OSError,ValueError):pass
    measured=cache.setdefault('measurements',{});reads=0
    for r in rows:
        if r['state']!='complete' or r['token'] in measured or not r['worker'].startswith('hpc'):continue
        p=P(r['directory'])
        try:
            resume=json.loads((p/'resume_provenance.json').read_text())
            if resume.get('copied'):
                measured[r['token']]={'skip':'resumed checkpoints'};continue
            a=(p/'fit_round00_start00.json').stat().st_mtime
            b=(p/'fit_round00_start10.json').stat().st_mtime
            if not r['started']<a<=b<r['finished']:continue
            measured[r['token']]=dict(id=r['id'],platform='hpc',cold=a-r['started'],warm=b-a,output=r['finished']-b)
        except (OSError,ValueError):pass
        reads+=1
        if reads>=24:break
    live={r['id']:r['token'] for r in active};cache['progress']={k:v for k,v in progress.items() if live.get(k)==v['token']};cache['cursor']=cursor+len(chosen)
    cachepath.parent.mkdir(parents=True,exist_ok=True);temp=cachepath.with_suffix('.tmp');temp.write_text(json.dumps(cache));temp.replace(cachepath)
    draining={}
    dp=P(config['drain_workers'])
    if dp.exists():
        dr=json.loads(dp.read_text());draining={v['job']:dict(worker=k,activated_at=dr.get('activated_at')) for k,v in dr['workers'].items()}
    return dict(draining_allocations=draining,sampled_at=sampled_at,qos=qos,queue=queue,lal_events=lal_events,lal_missing=missing,
                t2_attempts=rows,t2_progress=cache['progress'],t2_measurements=measured,status_reads=len(chosen),measurement_reads=reads,collector_seconds=time.monotonic()-tick)
