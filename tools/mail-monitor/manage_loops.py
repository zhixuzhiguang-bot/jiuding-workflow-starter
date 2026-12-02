"""Configured hidden launcher; each collector owns its single-instance lock."""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
from event_runtime import lock,atomic,now
HERE=Path(__file__).resolve().parent
def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['start','stop','status']);p.add_argument('--config',type=Path,required=True);a=p.parse_args()
 c=json.loads(a.config.read_text(encoding='utf-8-sig'));base=a.config.resolve().parent;result={}
 for name,spec in c['loops'].items():
  root=Path(spec['state_dir']);root=root if root.is_absolute() else base/root
  root.mkdir(parents=True,exist_ok=True)
  with lock(root/'launch.lock'):
   active=False
   try:
    with lock(root/'timer.lock'):pass
   except RuntimeError:active=True
   if a.action=='stop':atomic(root/'STOP',{'at':now()})
   elif a.action=='start' and not active:
    (root/'STOP').unlink(missing_ok=True)
    argv=[sys.executable,'-X','utf8']+spec['args'];env=dict(os.environ,**c.get('environment',{}))
    for k in ('SCHOLAR_BASELINE','SCHOLAR_STATE'):
     if k in env and not Path(env[k]).is_absolute():env[k]=str(base/env[k])
    with (root/'stdout.log').open('ab') as out,(root/'stderr.log').open('ab') as err:
     child=subprocess.Popen(argv,cwd=base,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    atomic(root/'process.json',{'pid':child.pid,'argv':argv,'started_at':now()})
    # Hold launch lock until the collector owns timer.lock or exits.
    for _ in range(100):
     if child.poll() is not None:raise RuntimeError(name+' exited; inspect stderr.log')
     try:
      with lock(root/'timer.lock'):pass
     except RuntimeError:active=True;break
     time.sleep(.1)
    if not active:raise RuntimeError(name+' startup not confirmed; inspect logs before retry')
   result[name]={'running_lock':active,'state_dir':str(root),'stop_requested':a.action=='stop'}
 print(json.dumps(result))
if __name__=='__main__':main()
