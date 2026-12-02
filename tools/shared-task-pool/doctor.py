"""Local dependency check; no network or production state access."""
import importlib.util,json,sys
required=['sqlite3','json','argparse']
if sys.platform=='win32':required.append('psutil')
missing=[name for name in required if importlib.util.find_spec(name) is None]
ok=sys.version_info>=(3,10) and not missing
print(json.dumps(dict(ok=ok,python=sys.version.split()[0],minimum_python='3.10',missing_modules=missing)))
raise SystemExit(0 if ok else 1)
