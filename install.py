"""Codex entry point: run in place, reuse the workspace, verify live roles."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

BASE = Path(__file__).resolve().parent
WORK = BASE / "my-assistant"


def execute(script, *args):
    proc = subprocess.run([sys.executable, "-I", str(script), *args],
                          cwd=BASE, stdout=subprocess.PIPE)
    if proc.returncode:
        sys.stderr.buffer.write(proc.stdout)
        raise SystemExit(proc.returncode)
    return json.loads(proc.stdout)


def main():
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10+ required")
    if not shutil.which("codex"):
        raise SystemExit("Codex CLI missing. Install Codex CLI and sign in.")
    # An inherited parent ID must not select an unrelated chat.
    os.environ.pop("CODEX_THREAD_ID", None)
    start = execute(BASE / "scripts" / "workflow.py", "start", str(WORK))
    live = execute(WORK / "jiuding.py", "status")
    roles = start["roles"]
    if (start["status"] != "ready" or live["verified"] != len(roles)
            or live["roles"] != roles or len(set(roles.values())) != 18):
        raise SystemExit("Live role verification failed")
    proof = (WORK / "local" / ("job-" + start["proof"] + ".json")).resolve()
    if proof.parent != (WORK / "local").resolve():
        raise SystemExit("Bad proof path")
    job = json.loads(proof.read_bytes())
    if (job["request"]["roles"] != roles or job["status"] != "returned"
            or job["request"]["action"] != "test" or job["job"] != start["proof"]
            or not job["result"] or job["final"] != job["result"]
            or [t["params"]["threadId"] for t in job["turns"]] !=
            [roles[k] for k in (job["request"]["sender"], job["recipient"], job["request"]["sender"])]):
        raise SystemExit("Check the saved round trip before continuing")
    print(json.dumps(dict(status="ready", workspace=str(WORK), verified=len(roles),
                          created=len(start["created"]), reused=len(roles)-len(start["created"]),
                          round_trip="verified", proof=start["proof"])))


if __name__ == "__main__":
    main()
