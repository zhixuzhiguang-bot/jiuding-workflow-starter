"""Run offline basic-function checks on a clean disposable source copy."""
import argparse,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
TOOLS=['todo','sisuan','csv-to-latex','eta-estimator','shared-task-pool','hpc-result-archive','mail-monitor','scholar-monitor','copy-review','advanced-health']
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tool',choices=TOOLS);p.add_argument('--receipt',type=Path);a=p.parse_args();results={}
 with tempfile.TemporaryDirectory(prefix='tools-release-smoke-') as tmp:
  clean=Path(tmp)/'tools';shutil.copytree(ROOT,clean,ignore=shutil.ignore_patterns('.venv','__pycache__','state','local-state','*.sqlite*','*.exe','*.dll'))
  env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
  for name in ([a.tool] if a.tool else TOOLS):
   if name=='sisuan':
    shell=shutil.which('powershell') or shutil.which('pwsh')
    if os.name!='nt' or not shell:results[name]={'status':'requires_windows'};continue
    cmd=[shell,'-NoProfile','-File','doctor.ps1']
   elif name=='shared-task-pool':cmd=[sys.executable,'-B','tests/check_worker.py']
   else:cmd=[sys.executable,'-B','-m','unittest','discover','-v','-p','test_*.py']
   try:
    r=subprocess.run(cmd,cwd=clean/name,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
    results[name]={'status':'PASS' if r.returncode==0 else 'FAIL','exit_code':r.returncode,'output':r.stdout+r.stderr}
   except Exception as e:results[name]={'status':'FAIL','error':str(e)}
 result={'status':'PASS' if all(x['status'] in ('PASS','requires_windows') for x in results.values()) else 'FAIL','offline':True,'clean_temporary_copy':True,'tools':results}
 if a.receipt:a.receipt.parent.mkdir(parents=True,exist_ok=True);a.receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
