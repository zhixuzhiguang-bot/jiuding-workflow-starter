# Start Here

This starter creates a private local workspace from an identity-free public template.

## Create a workspace

From the repository root:

```text
python scripts/workflow.py init PATH
python scripts/workflow.py doctor PATH
```

The target must not already exist. The CLI copies the workspace template, installs bundled generic skills into `.agents/skills/`, and creates missing runtime files:

- `local/config.json`
- `local/memory.md`
- `local/task_registry.json`

All real user values belong only under `local/`, which the CLI excludes from Git. Do not put identities, preferences, machine paths, task IDs, credentials, messages, or project data in the public template, `docs/`, or skills.

## Configure locally

`local/config.json` begins with:

```json
{"version": 1, "runtime": "host-managed"}
```

`local/task_registry.json` begins with:

```json
{"version": 1, "roles": {}}
```

Add only the roles and local references needed for your installation. Names do not grant permissions. Keep secrets in the operating system or approved secret manager, never in these files.

Use `local/memory.md` for minimal sourced memory. Separate stable rules and preferences from project state and one-time events.

## Validate and scan

Run `doctor` after local setup. Before sharing or publishing any repository copy, run the provided scan command and review [Privacy and Release Boundary](PRIVACY_AND_RELEASE_BOUNDARY.md). The public repository is not a backup destination for a live workspace.
