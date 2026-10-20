# Local Operations Guide

## Initialize

1. Choose a new private target path that does not yet exist; its parent directory must already exist.
2. Run `python scripts/workflow.py init TARGET`. The CLI creates the workspace and any missing `local/config.json`, `local/memory.md`, and `local/task_registry.json`; do not manually copy the template first.
3. Put all real identities, preferences, paths, task references, memory, logs, and runtime state under `local/`. The CLI gitignores that directory.
4. Start connectors read-only and run non-destructive health checks.
5. Enable write/action capabilities only after defining an approval boundary and authoritative verification method.

## Continuing work

Use a persistent task or workspace for a continuing identity, fixed responsibility, or material state. Keep one authoritative registry entry per active role or project. Route by stable ID, not display title.

Completion requires an inspected deliverable. A return includes evidence, version, risks, unresolved items, and external-action status.

## Memory

Store only durable, sourced net changes in `local/memory.md` or another configured location under `local/`. Each record includes subject, value, source, observed time, confidence, sensitivity, owner, retention, and supersession. Never store a whole message merely to preserve style.

Separate system rules, stable preferences, durable context, project state, and one-time events. Project state remains in its project record; one-time events remain operational or expire.

## Recovery

A recovery packet identifies the normative system file, current registry, sanitized durable memory, active project indexes, unresolved external actions, and local-only state references. Recovery does not replay actions, revive permissions, or promote history to current authority.
