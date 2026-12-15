"""Explicit live acceptance. Requires authenticated Codex and uses model turns.
Run with python tests/live_install.py NEW_ABSOLUTE_DIRECTORY. Keep evidence private.
"""
import json
from pathlib import Path
import subprocess
import sys
import venv

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def main():
    root = Path(sys.argv[1]).absolute()
    root.mkdir(mode=0o700)
    source = Path(__file__).resolve().parents[1]
    env = venv.EnvBuilder(with_pip=False)
    env.create(root / "env")
    python = env.ensure_directories(root / "env").env_exe
    work = root / "assistant"
    installer = source / "scripts/workflow.py"
    router = work / "jiuding.py"

    def run(label, *args, reject=False, payload=None):
        event = subprocess.run([python, "-I", *args], cwd=source, input=payload, stdout=subprocess.PIPE)
        (root / (label + ".json")).write_bytes(event.stdout)
        require((event.returncode != 0) == reject, label)
        if not reject:
            return json.loads(event.stdout)

    first = run("start", installer, "start", work)
    roles = first["roles"]
    require(len(first["created"]) == len(set(roles.values())) == len(roles) == 18, "creation")
    again = run("restart", installer, "start", work)
    require(not again["created"] and roles == again["roles"], "reuse")
    require(run("live", router, "status")["verified"] == len(roles), "host readback")
    require(run("structure", installer, "doctor", work)["runtime"] == "previously_tested", "registry")
    central, research, engineering = list(roles)[:3]

    def verify(receipt, sender, recipient, expected):
        require(receipt["recipient"] == recipient and receipt["status"] == "returned", "route")
        turns = receipt["turns"]
        require([t["params"]["threadId"] for t in turns] ==
                [roles[sender], roles[recipient], roles[sender]], "thread mismatch")
        require(len({t["turn"] for t in turns}) == 3, "turn mismatch")
        require(all(expected in receipt[k] for k in ("result", "final")), "wrong answer")

    prompt = f"请交给 {research} 模块计算 12、15、24 的算术平均数，只回复阿拉伯数字。"
    answer = run("ask", router, "ask", "-", payload=prompt.encode("utf-8"))
    require(answer["request"]["task"] == prompt, "UTF-8 input")
    verify(answer, central, research, "17")
    args = [router, "dispatch", research, engineering, "请计算 53 乘 17，返回阿拉伯数字结果。", "--id", "sample-01"]
    verify(run("peer", *args), research, engineering, "901")
    require(run("repeat", *args)["cached"], "duplicate dispatch")
    run("conflict", *args[:4], "changed", *args[-2:], reject=True)
    run("unknown", router, "dispatch", central, "missing", "test", reject=True)
    print("PASS", root)

if __name__ == "__main__":
    main()
