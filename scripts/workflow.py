#!/usr/bin/env python3
"""Codex workflow starter. Python 3.10+, standard library only."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import subprocess

sys.dont_write_bytecode = True
MAX_BYTES = 2 * 1024 * 1024
IGNORES = '/local/\n__pycache__/\n*.py[cod]\n'

class SafetyError(ValueError):
    pass


def checked_path(value):
    p = Path(value).expanduser()
    if '..' in p.parts:
        raise SafetyError('Parent traversal is not allowed')
    p = Path(os.path.abspath(p))
    for part in [*reversed(p.parents), p]:
        try:
            s = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 0x400:
            raise SafetyError('Links/reparse points are not allowed')
    return p


def safe_relative(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or '\\' in name or ':' in name or '..' in p.parts:
        raise SafetyError('Unsafe relative destination')
    reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{x}{i}' for x in ('COM', 'LPT') for i in range(1, 10)}
    if any(s.endswith((' ', '.')) or s.split('.')[0].upper() in reserved for s in p.parts):
        raise SafetyError('Nonportable destination filename')
    return p


def files(root):
    root = checked_path(root)
    if not root.is_dir():
        raise SafetyError('Required source directory missing')
    def walk(folder):
        for p in sorted(folder.iterdir()):
            checked_path(p)
            mode = p.lstat().st_mode
            if stat.S_ISDIR(mode):
                yield from walk(p)
            elif stat.S_ISREG(mode):
                yield p
            else:
                raise SafetyError('Special files are not allowed')
    yield from walk(root)


def read_bytes(p):
    checked_path(p)
    if not stat.S_ISREG(p.lstat().st_mode) or p.stat().st_size > MAX_BYTES:
        raise SafetyError('Unsupported or oversized file')
    return p.read_bytes()


def plan(source):
    source = checked_path(source)
    output = {}
    folded = set()
    sources = [('templates/workspace', ''), ('docs', 'docs/'), ('skills', '.agents/skills/')]
    if (source / 'tools').is_dir():
        sources.append(('tools', 'tools/'))
    for base, prefix in sources:
        root = source / base
        for p in files(root):
            name = prefix + p.relative_to(root).as_posix()
            safe_relative(name)
            if any(part.casefold() == '.git' for part in PurePosixPath(name).parts):
                raise SafetyError('Git metadata must not be installed')
            if name.casefold() in folded:
                raise SafetyError('Duplicate/case-colliding destination')
            if base == 'templates/workspace' and name.startswith('.agents/'):
                raise SafetyError('Template may not override installed skills')
            folded.add(name.casefold())
            output[name] = read_bytes(p)
    if 'AGENTS.md' not in output or not any(n.endswith('/SKILL.md') for n in output):
        raise SafetyError('AGENTS.md and at least one SKILL.md are required')
    defaults = {'local/config.json': '{"version":1,"runtime":"host-managed"}\n',
                'local/task_registry.json': '{"version":1,"roles":{}}\n',
                'local/memory.md': '# Local memory\n\nKeep private working context here.\n'}
    for name, content in defaults.items():
        if name not in output:
            if name.casefold() in folded:
                raise SafetyError('Case-colliding local state')
            output[name] = content.encode()
    if '.GITIGNORE'.casefold() in folded and '.gitignore' not in output:
        raise SafetyError('Case-colliding ignore file')
    original = output.get('.gitignore', b'').decode('utf-8-sig')
    output['.gitignore'] = (original.rstrip() + '\n' + IGNORES).encode()
    # Files must never also be directory prefixes.
    lower = {n.casefold() for n in output}
    for name in output:
        if any(str(p).casefold() in lower for p in PurePosixPath(name).parents if str(p) != '.'):
            raise SafetyError('File/directory destination collision')
    return output


def initialize(source, target, dry_run=False):
    target = checked_path(target)
    if target.exists() or not target.parent.is_dir():
        raise SafetyError('Target must be new and its parent must already exist')
    data = plan(source)
    report = {'command': 'init', 'dry_run': dry_run, 'files': sorted(data), 'status': 'planned'}
    if dry_run:
        return report
    # Exclusive creation prevents replacing an existing workspace. No automatic cleanup:
    # partial output stays visible after I/O errors, and retry cannot overwrite it.
    checked_path(target.parent)
    target.mkdir(mode=0o700)
    for name, payload in sorted(data.items()):
        dest = target.joinpath(*safe_relative(name).parts)
        checked_path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        checked_path(dest)
        with dest.open('xb') as f:
            f.write(payload)
    report['status'] = 'initialized'
    return report


def doctor(workspace):
    root = checked_path(workspace)
    errors, warnings = [], []
    if not root.is_dir():
        raise SafetyError('Workspace directory missing')
    # Inspect path types everywhere, but never print private file contents.
    list(files(root))
    for name in ['AGENTS.md', '.gitignore', 'local/config.json', 'local/task_registry.json', 'local/memory.md']:
        if not (root / name).is_file():
            errors.append('Missing ' + name)
    ignore = (root / '.gitignore').read_text(encoding='utf-8-sig') if (root / '.gitignore').is_file() else ''
    # Conservative: exact rule and no later negations; does not claim Git history safety.
    if '/local/' not in ignore.splitlines() or any(s.strip().startswith('!') for s in ignore.splitlines()):
        errors.append('Require /local/ ignore rule without negations')
    for name in ['config', 'task_registry']:
        try:
            obj = json.loads(read_bytes(root / 'local' / (name + '.json')).decode('utf-8-sig'))
            if not isinstance(obj, dict) or obj.get('version') != 1:
                raise ValueError()
            if name == 'task_registry':
                if not isinstance(obj.get('roles'), dict):
                    raise ValueError()
                if not obj['roles']:
                    warnings.append('Offline only. Run workflow.py start WORKSPACE for automatic registration.')
        except (OSError, ValueError, UnicodeError):
            errors.append('Invalid ' + name + '.json schema')
    runtime = "offline"
    if (root / "roles.json").is_file():
        roster = json.loads(read_bytes(root / "roles.json").decode("utf-8-sig"))
        if not (root / "jiuding.py").is_file() or not isinstance(roster, dict) or len(roster) < 2:
            errors.append("Missing router or invalid roles")
        elif not errors:
            roles = obj["roles"]
            if not roles:
                runtime = "not_started"
            elif set(roles) != set(roster) or not all(isinstance(x, str) and x for x in roles.values()) or len(set(roles.values())) != len(roles):
                runtime = "incomplete"
            elif obj.get("tested") == roles and obj.get("proof"):
                runtime = "previously_tested"
            else:
                runtime = "untested"
    agents = (root / 'AGENTS.md').read_text(encoding='utf-8-sig') if (root / 'AGENTS.md').is_file() else ''
    links = re.findall(r'\]\((docs/[^)#]+)(?:#[^)]*)?\)', agents)
    if not links:
        errors.append('AGENTS.md must link to local docs')
    for name in links:
        safe_relative(name)
        if not (root / name).is_file():
            errors.append('Broken documentation link')
    skills = root / '.agents/skills'
    count = 0
    if skills.is_dir():
        for p in skills.iterdir():
            if p.is_file() and p.suffix.lower() in {'.md', '.json'}:
                continue
            if not p.is_dir() or not (p / 'SKILL.md').is_file():
                errors.append('Each skill directory needs SKILL.md')
            else:
                count += 1
                text = read_bytes(p / 'SKILL.md').decode('utf-8-sig')
                front = text.split('---', 2)
                if len(front) < 3 or front[0].strip() or not all(re.search(r'^'+k+r':\s*\S+', front[1], re.M) for k in ['name', 'description']):
                    errors.append('Skill missing name/description front matter')
    if not count:
        errors.append('No skills installed')
    warnings.append('Host availability, authentication, permissions, task IDs, and Git tracking are not verified')
    return {'command':'doctor','status':'ok' if not errors else 'error','errors':errors,'warnings':warnings,'skills':count,'runtime':runtime}


PATTERNS = {
    'private-key': re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
    'credential-like': re.compile(r'\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16})\b'),
    'email': re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'),
    'machine-home-path': re.compile(r'(?:[A-Za-z]:[\\/]Users[\\/][^\s\\/]+|/(?:Users|home)/[^\s/]+)'),
    'uuid-or-thread-id': re.compile(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b', re.I),
    'secret-assignment': re.compile(r'''(?im)^\s*["']?(?:api_key|access_token|password|secret)["']?\s*[:=]\s*["']?[A-Za-z0-9_+/=-]{12,}'''),
}


def scan(root):
    root = checked_path(root)
    if not root.is_dir():
        raise SafetyError('Scan root must be a directory')
    findings, skipped = [], []
    count = 0
    def finding(path, rule, line=None):
        # Never emit matching snippets or credential values.
        findings.append({'path':path, 'rule':rule, 'line':line})
    def walk(folder):
        nonlocal count
        for p in sorted(folder.iterdir()):
            rel = p.relative_to(root).as_posix()
            try:
                checked_path(p)
                mode = p.lstat().st_mode
                if p.name == '.git' and folder == root:
                    skipped.append('.git (history/index not audited)')
                    continue
                if stat.S_ISDIR(mode):
                    # Public template local/ is intentionally generic. Runtime local/ is private.
                    if p.name == 'local' and rel != 'templates/workspace/local':
                        finding(rel, 'private-local-directory')
                    walk(p)
                    continue
                if not stat.S_ISREG(mode):
                    finding(rel, 'special-file'); continue
                count += 1
                if p.name == '.env' or p.suffix.lower() in {'.pem','.key','.p12','.pfx'}:
                    finding(rel, 'sensitive-filename')
                if p.stat().st_size > MAX_BYTES:
                    finding(rel, 'oversized-unscanned'); continue
                raw = p.read_bytes()
                try:
                    text = raw.decode('utf-8-sig')
                    if '\x00' in text:
                        raise UnicodeError()
                except UnicodeError:
                    finding(rel, 'binary-or-non-utf8-unscanned'); continue
                for number, line in enumerate(text.splitlines(), 1):
                    for name, pattern in PATTERNS.items():
                        if pattern.search(line):
                            finding(rel, name, number)
            except (OSError, SafetyError):
                finding(rel, 'unreadable-or-unsafe-path')
    walk(root)
    return {'command':'scan','status':'review_required' if findings else 'no_findings','files_checked':count,'findings':findings,'excluded':skipped,'limitation':'Heuristic working-tree scan only; not a privacy certificate. Review files and Git history manually before release.'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init', help='Copy public templates into a NEW workspace')
    init.add_argument('target', type=Path)
    init.add_argument('--source', type=Path, default=Path(__file__).absolute().parent.parent)
    init.add_argument('--dry-run', action='store_true')
    sub.add_parser('doctor', help='Check local structure; no host calls').add_argument('workspace', type=Path)
    sub.add_parser('scan', help='Read-only pre-release privacy heuristic; includes untracked files').add_argument('root', type=Path)
    sub.add_parser("start", help="Install if absent, register roles and verify a round trip").add_argument("workspace", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            source = Path(__file__).absolute().parent.parent
            root = checked_path(args.workspace)
            if not root.exists():
                initialize(source, root)
            if doctor(root)["errors"]:
                raise SafetyError("Fix workspace structure before startup")
            for name in ("jiuding.py", "roles.json"):
                if not (root/name).exists() or read_bytes(root/name) != read_bytes(source/"templates/workspace"/name):
                    print(json.dumps({"status":"error","message":"Use a new directory or matching release."}))
                    return 2
            return subprocess.run([sys.executable, "-I", str(root/"jiuding.py"), "start"], cwd=root).returncode
        if args.command == 'init':
            result = initialize(args.source, args.target, args.dry_run)
        elif args.command == 'doctor':
            result = doctor(args.workspace)
        else:
            result = scan(args.root)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 1 if result['status'] in {'error','review_required'} else 0
    except (OSError, ValueError, UnicodeError):
        # Detailed exceptions can contain private paths or malformed file contents.
        print(json.dumps({'status':'error','message':'Invalid input, unsafe path, malformed template, or I/O failure; no overwrite permitted.'}))
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
