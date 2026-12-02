"""Offline smoke checks: no SSH connection and no scientific workload."""
from pathlib import Path
import copy,importlib.util,json,os,sys,time,uuid,hashlib,subprocess,tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));import pool,worker
TEMP=tempfile.TemporaryDirectory(prefix='task-pool-test-');OUT=Path(TEMP.name)
db=OUT/'pool.db';pool.run_pool_action(db,'init',{'result_root':str(OUT/'authority_results')})
child=OUT/'child.py';child.write_text("import pathlib,os,time,sys\np=pathlib.Path(os.environ['TASK_OUTPUT_DIR'])\n(p/'started').write_text(str(os.getpid()))\ntime.sleep(float(sys.argv[1]))\n(p/'result.json').write_text('ok')\nsys.exit(int(sys.argv[2]))\n")
def task(identifier):return dict(id=identifier,resources=dict(cpu=1,memory_mb=64),dependencies=[],estimated_duration_s=1)
def config(identifier,duration='.4',exitcode='0'):
 manifest=OUT/(identifier+'.json');manifest.write_text(json.dumps(dict(tasks={identifier:dict(argv=[sys.executable,str(child),duration,exitcode],success_files=['result.json'])})))
 return dict(worker_id='offline_worker',capacity=dict(cpu=1,memory_mb=128),allocation_confirmed=True,resource_context='local',lease_seconds=2,heartbeat_seconds=.2,execution_manifest=str(manifest),result_root=str(OUT/'worker_results'),transport=dict(kind='local',python=sys.executable,cli=str(ROOT/'pool.py'),db=str(db)))
pool.run_pool_action(db,'import',{'tasks':[task('A')]})
a=worker.run_worker(config('A'));assert a['status']=='complete';assert pool.run_pool_action(db,'status')['counts']['complete']==1
pool.run_pool_action(db,'import',{'tasks':[task('B')]})
b=worker.run_worker(config('B',exitcode='3'));assert b['status']=='failed';assert pool.run_pool_action(db,'status')['counts']['failed']==1
pool.run_pool_action(db,'import',{'tasks':[task('C')]})
cfg=config('C',duration='2');cfg.update(lease_seconds=1,heartbeat_seconds=.15)
real_request=worker.request
def failing_request(transport,action,payload):
 if action=='heartbeat':raise worker.PoolRequestError('injected lease renewal rejection')
 return real_request(transport,action,payload)
worker.request=failing_request
try:c=worker.run_worker(cfg)
finally:worker.request=real_request
assert c['status']=='quarantined';old=OUT/'worker_results'/c['result_key'];assert (old/'QUARANTINED.json').is_file()
time.sleep(1.05);assert not (old/'result.json').exists()
status=pool.run_pool_action(db,'status');assert next(x for x in status['tasks'] if x['id']=='C')['state']=='quarantined'
pool.run_pool_action(db,'recover',dict(id='C',confirm_old_execution_stopped=True,reason='offline child confirmed stopped by worker'))
c2=worker.run_worker(config('C'));assert c2['status']=='complete' and c2['result_key']!=c['result_key']
assert (old/'QUARANTINED.json').is_file() and not (old/'result.json').exists()
argv=worker.build_rpc_argv(dict(kind='ssh',host='test_alias',remote_entrypoint='/opt/pool/entrypoint',port=2222));assert argv==['ssh','-T','-o','BatchMode=yes','-p','2222','--','test_alias','/opt/pool/entrypoint']
for bad in ['/opt/pool/run;touch','/opt/pool/run file','/opt/pool/../run']:
 try:worker.build_rpc_argv(dict(kind='ssh',host='test_alias',remote_entrypoint=bad))
 except ValueError:pass
 else:raise AssertionError('unsafe SSH executable accepted')
pool.run_pool_action(db,'import',{'tasks':[task('D')]})
cfg=config('D');cfg['allocation_confirmed']=False
try:worker.run_worker(cfg)
except ValueError:pass
else:raise AssertionError('unallocated worker claimed')
assert next(x for x in pool.run_pool_action(db,'status')['tasks'] if x['id']=='D')['attempt_number']==0
cfg['allocation_confirmed']=True;cfg['resource_context']='slurm';prior=os.environ.pop('SLURM_JOB_ID',None)
try:
 try:worker.run_worker(cfg)
 except ValueError:pass
 else:raise AssertionError('outside-allocation Slurm worker claimed')
finally:
 if prior is not None:os.environ['SLURM_JOB_ID']=prior
gateway=OUT/'gateway.json';gateway.write_text(json.dumps(dict(db_path=str(db))))
run=subprocess.run([sys.executable,str(ROOT/'gateway.py'),'--config',str(gateway)],input=json.dumps(dict(action='status',payload={})),text=True,capture_output=True);assert run.returncode==0 and json.loads(run.stdout)['ok']
run=subprocess.run([sys.executable,str(ROOT/'gateway.py'),'--config',str(gateway)],input=json.dumps(dict(action='recover',payload={})),text=True,capture_output=True);assert run.returncode==2 and json.loads(run.stdout)['error']['code']=='ACTION_DENIED'
report=dict(status='PASS',production_touched=False,network_connection=False,normal=a['status'],failed=b['status'],lost_lease=c['status'],recovered=c2['status'],attempts_distinct=c['result_key']!=c2['result_key'],ssh_argv_only=argv,unallocated_claim_blocked=True,gateway_local_status=True,source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'worker.py',ROOT/'gateway.py']},fixture=str(OUT))
print(json.dumps(report));TEMP.cleanup()
