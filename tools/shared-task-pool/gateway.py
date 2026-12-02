"""JSON stdin gateway for one authoritative pool; install behind a fixed wrapper.

The server-side wrapper runs this script with --config /fixed/gateway.json.
That config contains db_path. SSH clients send action/payload JSON only.
"""
import argparse
import json
from pathlib import Path
import sys
from pool import run_pool_action


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config',required=True)
    args=parser.parse_args();action=None
    try:
        config=json.loads(Path(args.config).read_text(encoding='utf-8'))
        if not Path(config['db_path']).is_absolute():raise ValueError('gateway database path must be absolute')
        request=json.load(sys.stdin);action=request['action']
        if action not in {'claim','heartbeat','complete','fail','status'}:
            print(json.dumps(dict(ok=False,action=action,error=dict(code='ACTION_DENIED',message='gateway worker action required'))));return 2
        result=run_pool_action(config['db_path'],action,request.get('payload',{}))
        print(json.dumps(dict(ok=True,action=action,data=result)));return 0
    except Exception as exc:
        print(json.dumps(dict(ok=False,action=action,error=dict(code=getattr(exc,'code',type(exc).__name__),message=str(exc)))));return 2


if __name__=='__main__':sys.exit(main())
