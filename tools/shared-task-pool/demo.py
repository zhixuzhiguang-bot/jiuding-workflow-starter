"""Run synthetic tasks in a new local working directory."""
import argparse,json,sys
from pathlib import Path
from pool import run_pool_action
from worker import run_worker

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--work',required=True);a=p.parse_args()
work=Path(a.work).resolve();work.mkdir(parents=True,exist_ok=False)
here=Path(__file__).resolve().parent;db=work/'pool.sqlite'
run_pool_action(db,'init',dict(result_root=str(work/'results')))
run_pool_action(db,'import',json.loads((here/'examples/tasks.json').read_text(encoding='utf-8')))
manifest=json.loads((here/'examples/execution_manifest.json').read_text(encoding='utf-8'))
for spec in manifest['tasks'].values():spec['argv'][0]=sys.executable
(work/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
config=dict(worker_id='demo',capacity=dict(cpu=1,memory_mb=256),allocation_confirmed=True,resource_context='local',execution_manifest=str(work/'manifest.json'),result_root=str(work/'results'),transport=dict(kind='local',python=sys.executable,cli=str(here/'pool.py'),db=str(db)))
(work/'worker_config.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
for _ in manifest['tasks']:print(json.dumps(run_worker(config)))
status=run_pool_action(db,'status');print(json.dumps(status));assert status['counts']['complete']==3
