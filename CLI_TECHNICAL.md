# Offline deployment CLI

This is a Codex workflow starter, not an independent model or unattended agent runtime. Python 3.10+ and the standard library are sufficient. No commands install software, invoke a model, log in, create host tasks, send messages, schedule jobs, or push Git changes.

## Commands

Run from the extracted or cloned release directory:

```sh
python scripts/workflow.py init my-assistant --dry-run
python scripts/workflow.py init my-assistant
python scripts/workflow.py doctor my-assistant
python scripts/workflow.py scan .
python -B -m unittest discover -s tests -v
```

The destination must not exist, and its parent must exist. The example uses a child directory, which the release repository ignores; an absolute destination outside the checkout is also supported. Relative sibling paths containing `..` are intentionally refused. `--source PATH` is an optional alternate release root for init. Paths containing parent traversal components are rejected. Dry-run validates and lists the exact file plan without writing any files. Initialization uses exclusive file creation; a failed write can leave an incomplete new directory for manual inspection, and retry will refuse to overwrite it.

The default source is this script's repository parent, independent of the current working directory. Input mapping:

| Public input | New workspace |
|---|---|
| `templates/workspace/**` | `**` |
| `docs/**` | `docs/**` |
| `skills/<name>/**` | `.agents/skills/<name>/**` |

Each skill needs `SKILL.md` with `name` and `description` front matter. Repository-local `.agents/skills` follows the [official skills documentation](https://developers.openai.com/codex/skills/). AGENTS.md should link to `docs/START_HERE.md`. This script copies instructions only; host discovery and access depend on the installed host.

When absent from the template, init supplies `local/config.json` (`version: 1`, `runtime: host-managed`), `local/task_registry.json` (`version: 1`, `roles: {}`), and `local/memory.md`. It appends the `/local/` Git ignore rule after template ignore rules. Never put credentials in any of these files. Create the role tasks yourself in your host, then register the roles locally; this tool does not resolve or validate remote task IDs.

## Safety and checks

All copy inputs are limited to the three public directories above. The initializer does not read home configuration or personal datasets. Source and destination ancestor links, Windows reparse points/junctions, special files, destination collisions, nonportable reserved names, and files larger than 2 MiB are rejected. Files are copied as bytes without executing their contents. Do not run the tool while another process is modifying the source or target tree: portable standard-library checks are not a hostile-concurrency filesystem sandbox.

Doctor reads the workspace, checks required files, basic JSON schemas, skill front matter, relative documentation links, and a conservative ignore rule. It rejects ignore negations rather than attempting to implement Git's full matching semantics. It does not contact the host, verify login, check model access, prove that role IDs exist, or determine whether local files are already tracked by Git. Empty roles produce a warning, not an error.

Scan inspects regular UTF-8 working-tree files, including untracked files. It flags recognizable credentials, private keys, email addresses, machine home paths, UUID-like IDs, sensitive filenames, and runtime local directories. Large files, binary/non-UTF-8 files, links and unreadable files are findings, never silent passes. A public `templates/workspace/local` directory is allowed but its contents are still scanned. Root `.git` metadata is explicitly excluded; Git history and index are not inspected. Findings contain relative paths, rule names, and line numbers without matching snippets. Filenames themselves can be sensitive: keep the scan report private until reviewed.

This is a conservative heuristic, not proof of privacy. False positives and undetected private prose are possible. Review every release file and Git history manually; do not publish initialized workspaces or use a no-findings result as automatic permission to publish. Scan does not build archives or upload anything. A separate release process must package only the reviewed public tree.

All commands print JSON. Exit codes: `0` planned/initialized/doctor-ok/no-findings; `1` doctor errors or scan findings; `2` invalid input, path refusal, or I/O failure. Safety errors avoid dumping file contents or secret values.

## Tests

Tests use temporary synthetic bundles and require no network or third-party packages. They cover dry-run, byte preservation, no overwrite, traversal/collision rejection, malformed registry and docs, scanner redaction, unscanned binaries, CLI exit codes, and junction rejection on Windows. Symlink tests are skipped when the operating system does not permit creating symlinks; the test report makes that limitation explicit.
