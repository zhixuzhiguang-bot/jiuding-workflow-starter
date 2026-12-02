"""Execute one leased opaque task from an independently supplied argv manifest.

Config keys: worker_id, capacity={cpu,memory_mb}, allocation_confirmed=true,
resource_context=local|slurm, execution_manifest, result_root, transport.
Local transport: {kind:local, python, cli, db}. SSH transport: {kind:ssh,
host, remote_entrypoint, ssh?:ssh, port?:22}. The remote entrypoint is a fixed
executable wrapper for gateway.py; JSON RPC requests travel only on stdin.
Manifest: {tasks:{opaque_id:{argv:[...],input_path?:...,success_files?:[...]}}}.
Only {attempt_dir}, {input_path}, {task_id} are expanded in individual argv tokens.
Children must keep descendants attached and write outputs under TASK_OUTPUT_DIR.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import threading
import time


class PoolRequestError(RuntimeError):
    pass


def build_rpc_argv(transport):
    """Build shell-free local argv, or SSH to a fixed remote executable."""
    if transport['kind'] == 'local':
        return [str(transport['python']), str(transport['cli']), '--db', str(transport['db']), 'rpc']
    if transport['kind'] != 'ssh':
        raise ValueError('transport.kind must be local or ssh')
    host, entry = transport['host'], transport['remote_entrypoint']
    if not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@:-]*', host):
        raise ValueError('SSH host must be a configured host/alias')
    # OpenSSH sends its remote command through the remote shell. Restrict that
    # single fixed executable token to an absolute path with no shell syntax.
    if not isinstance(entry, str) or not re.fullmatch(r'/[A-Za-z0-9_./-]+', entry) or '..' in entry.split('/'):
        raise ValueError('remote_entrypoint must be a fixed safe absolute executable path')
    argv = [str(transport.get('ssh', 'ssh')), '-T', '-o', 'BatchMode=yes']
    if 'port' in transport:
        port = transport['port']
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('invalid SSH port')
        argv += ['-p', str(port)]
    return argv + ['--', host, entry]


def request(transport, action, payload):
    reply = subprocess.run(build_rpc_argv(transport),
        input=json.dumps({'action': action, 'payload': payload}, allow_nan=False),
        text=True, encoding='utf-8', capture_output=True,
        timeout=float(transport.get('timeout_seconds', 15)), check=False, shell=False,
        creationflags=(subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0))
    try:
        envelope = json.loads(reply.stdout)
    except (ValueError, TypeError) as exc:
        raise PoolRequestError('pool returned invalid JSON, exit=%s' % reply.returncode) from exc
    if reply.returncode != 0 or envelope.get('ok') is not True:
        error = envelope.get('error', {})
        raise PoolRequestError('%s: %s' % (error.get('code', 'RPC_FAILED'), error.get('message', 'request failed')))
    if envelope.get('action') != action:
        raise PoolRequestError('pool response action mismatch')
    return envelope['data']


def _save(path, value):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding='utf-8')
    temporary.replace(path)


def _stop_process(process):
    if process is None or process.poll() is not None:
        return
    if os.name == 'nt':
        import psutil
        try:
            parent = psutil.Process(process.pid)
            descendants = parent.children(recursive=True)
        except psutil.NoSuchProcess:
            return
        # Direct process handles avoid depending on taskkill availability. Stop
        # descendants first so a Python venv launcher cannot leave its child alive.
        for child in reversed(descendants):
            try:child.kill()
            except psutil.NoSuchProcess:pass
        process.kill()
        _, alive = psutil.wait_procs(descendants, timeout=3)
        if alive:
            raise RuntimeError('child process termination could not be confirmed')
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    process.wait(timeout=10)


def run_worker(config):
    """Claim and execute at most one task, fencing every state update by token."""
    if config.get('allocation_confirmed') is not True:
        raise ValueError('explicit allocated-resource confirmation required before claim')
    capacity = config['capacity']
    if any(type(capacity.get(k)) is not int or capacity[k] <= 0 for k in ('cpu', 'memory_mb')):
        raise ValueError('capacity must specify positive integer cpu and memory_mb')
    context = config.get('resource_context', 'local')
    if context not in ('local', 'slurm'):
        raise ValueError('unknown resource_context')
    if context == 'slurm':
        if not os.environ.get('SLURM_JOB_ID'):
            raise ValueError('Slurm worker must run inside an allocated job before claim')
        if os.environ.get('SLURM_CPUS_PER_TASK') and capacity['cpu'] > int(os.environ['SLURM_CPUS_PER_TASK']):
            raise ValueError('worker CPU capacity exceeds Slurm allocation')
        memory = os.environ.get('SLURM_MEM_PER_NODE')
        if memory and memory.isdigit() and capacity['memory_mb'] > int(memory):
            raise ValueError('worker memory capacity exceeds Slurm allocation')
    if os.name == 'nt':
        import psutil  # Required before claiming: Windows process-tree termination.
    manifest = json.loads(Path(config['execution_manifest']).read_text(encoding='utf-8'))['tasks']
    if not isinstance(manifest, dict):
        raise ValueError('execution manifest tasks must map opaque IDs to execution specs')
    transport = config['transport'];build_rpc_argv(transport)
    lease_seconds = float(config.get('lease_seconds', 300))
    interval = float(config.get('heartbeat_seconds', min(30, lease_seconds / 3)))
    if not 0 < interval < lease_seconds / 2:
        raise ValueError('heartbeat interval must be positive and less than half the lease')
    claim = request(transport, 'claim', dict(worker_id=config['worker_id'], capacity=capacity, lease_seconds=lease_seconds))
    task = claim.get('task')
    if task is None:
        return dict(status='idle', reason=claim.get('reason', 'no_ready_task'))
    fence = dict(id=task['id'], attempt_token=task['attempt_token'])
    parts = task['result_key'].split('/')
    if len(parts) != 2 or parts != [task['id'], task['attempt_token']] or any(not re.fullmatch(r'[A-Za-z0-9_.-]+', p) or p in ('.', '..') for p in parts):
        raise ValueError('invalid authoritative result_key')
    root = Path(config['result_root']).resolve()
    attempt = root.joinpath(*parts)
    if not attempt.resolve().is_relative_to(root):
        raise ValueError('attempt result path escapes configured root')
    attempt.mkdir(parents=True, exist_ok=False)
    stop = threading.Event();lost = threading.Event();loss_reason=[]
    deadline = [float(task['lease_expires_at'])]
    process = None
    def heartbeat():
        while not stop.wait(interval):
            try:
                data = request(transport, 'heartbeat', dict(fence, lease_seconds=lease_seconds))
                expiry = data.get('lease_expires_at', data.get('task', {}).get('lease_expires_at'))
                if expiry is None:
                    raise PoolRequestError('heartbeat response missing lease expiry')
                deadline[0] = float(expiry)
            except Exception as exc:
                loss_reason.append(str(exc));lost.set();return
    thread = threading.Thread(target=heartbeat, name='lease-heartbeat', daemon=True)
    thread.start()
    summary = dict(task_id=task['id'], attempt_number=task['attempt_number'],
                   result_key=task['result_key'], worker_id=config['worker_id'],
                   allocation=capacity, started=time.time(), status='claimed')
    _save(attempt/'attempt.json', summary)
    try:
        spec = manifest[task['id']]
        tokens = spec['argv']
        if not isinstance(tokens, list) or not tokens or any(not isinstance(x, str) or not x for x in tokens):
            raise ValueError('execution argv must be a nonempty list of nonempty strings')
        replacements = {'{attempt_dir}': str(attempt), '{input_path}': str(spec.get('input_path', '')), '{task_id}': task['id']}
        argv = []
        for token in tokens:
            for key, value in replacements.items():token = token.replace(key, value)
            argv.append(token)
        environment = dict(os.environ, TASK_OUTPUT_DIR=str(attempt), TASK_INPUT_PATH=str(spec.get('input_path', '')), TASK_ID=task['id'])
        with (attempt/'stdout.log').open('wb') as stdout, (attempt/'stderr.log').open('wb') as stderr:
            if lost.is_set() or time.time() >= deadline[0]:
                lost.set();raise PoolRequestError('lease expired before process launch')
            process = subprocess.Popen(argv, cwd=attempt, env=environment, stdin=subprocess.DEVNULL,
                stdout=stdout, stderr=stderr, shell=False,
                start_new_session=(os.name != 'nt'),
                creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0))
            summary.update(status='running', pid=process.pid);_save(attempt/'attempt.json', summary)
            while process.poll() is None:
                if lost.wait(.1) or time.time() >= deadline[0]:
                    loss_reason.append('lease no longer confirmed');lost.set();break
            if lost.is_set():
                _stop_process(process)
                raise PoolRequestError('lease lost: ' + '; '.join(loss_reason))
        stop.set();thread.join()
        if lost.is_set() or time.time() >= deadline[0]:
            lost.set();raise PoolRequestError('lease expired before result publication')
        if process.returncode != 0:
            raise RuntimeError('child exit code %s' % process.returncode)
        artifacts = {}
        for relative in spec.get('success_files', []):
            path = (attempt/relative).resolve()
            if not path.is_relative_to(attempt.resolve()) or not path.is_file():
                raise ValueError('required result must be a regular file inside attempt directory')
            artifacts[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        result = dict(result_key=task['result_key'], attempt_dir=str(attempt), exit_code=0, artifact_sha256=artifacts)
        try:
            request(transport, 'complete', dict(fence, result=result))
        except Exception:
            lost.set();raise
        summary.update(status='complete', finished=time.time(), result=result);_save(attempt/'attempt.json', summary)
        return summary
    except BaseException as exc:
        termination_error = None
        try:_stop_process(process)
        except Exception as stop_error:
            termination_error = str(stop_error);lost.set()
        stop.set();thread.join()
        summary.update(status='quarantined' if lost.is_set() else 'failed', finished=time.time(), error=str(exc))
        if termination_error is not None:
            summary['termination_error'] = termination_error
        if lost.is_set():
            _save(attempt/'QUARANTINED.json', dict(reason=str(exc), task_id=task['id'], result_key=task['result_key'], termination_confirmed=termination_error is None, termination_error=termination_error))
        else:
            try:request(transport, 'fail', dict(fence, error=str(exc)))
            except Exception as report_error:
                summary.update(status='quarantined', report_error=str(report_error));_save(attempt/'QUARANTINED.json', summary)
        _save(attempt/'attempt.json', summary)
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        return summary
    finally:
        stop.set();thread.join()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('config')
    args = parser.parse_args();print(json.dumps(run_worker(json.loads(Path(args.config).read_text(encoding='utf-8'))), ensure_ascii=False))
