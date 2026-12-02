"""Offline dependency/config doctor; never authenticates or reads network."""
import argparse,importlib.util,json,os,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--config',type=Path);p.add_argument('--test',action='store_true');a=p.parse_args()
checks={};here=Path(__file__).resolve().parent
try:
 from zoneinfo import ZoneInfo
 ZoneInfo('America/Chicago');checks['timezone']='ok'
except Exception as e:checks['timezone']='install tzdata: '+str(e)
if here.name=='mail-monitor':
 checks['configuration']='needs_user_configuration'
 if a.config:
  try:
   from graph_auth import config
   config(a.config);checks['configuration']='valid (authentication not tested)'
  except Exception as e:checks['configuration']=str(e)
 checks['optional_msal_installed']=bool(importlib.util.find_spec('msal'))
 checks['event_thread_configured']=bool(os.environ.get('CODEX_EVENT_THREAD'))
else:
 checks['profile_configured']=bool(os.environ.get('SCHOLAR_PROFILE_ID'))
 checks['baseline_exists']=Path(os.environ.get('SCHOLAR_BASELINE',str(here/'baseline.json'))).is_file()
checks['network']='not_requested'
if a.test:
 r=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(here),'-p','test_*.py'],cwd=here,capture_output=True,text=True)
 checks['tests']={'exit_code':r.returncode,'output':r.stdout+r.stderr}
print(json.dumps(checks,ensure_ascii=False,indent=2))
raise SystemExit(checks.get('tests',{}).get('exit_code',0))
