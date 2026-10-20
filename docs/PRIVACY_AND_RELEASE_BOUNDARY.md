# Privacy and Release Boundary

## Public allowlist

Only publish identity-free reusable material: generic roles and routing rules, blank schemas, synthetic examples, permission and verification principles, from-scratch generic skills, and local deployment code tested with synthetic fixtures.

## Never publish

- names, institutions, contact details, calendars, relationships, signatures, or personal writing preferences;
- real email bodies, attachments, recipients, subjects, or sent-state records;
- student identities, grades, submissions, accommodations, or rosters;
- unpublished research text, data, results, reviewer material, project parameters, or collaboration records;
- credentials, tokens, cookies, browser profiles, connector grants, recovery codes, or security settings;
- absolute user paths, device identifiers, task/thread IDs, checkpoints, alert fingerprints, or raw logs;
- canonical preference files, durable memory, chat transcripts, archive manifests, or private repository history.

## Classification

- `public`: intentionally releasable reusable material.
- `internal`: local operational context unsuitable for public release.
- `restricted`: identity, student, confidential, security, unpublished, or other sensitive material.

When uncertain, keep the item local. Redaction is insufficient when filenames, dates, hashes, metadata, or structure can identify a person or project.

## Release review

1. Build from the allowlist, not by copying a private tree and deleting files.
2. Scan filenames, contents, generated archives, and Git history for identities, organizations, email addresses, absolute paths, task IDs, secrets, and project names.
3. Confirm examples are synthetic and permission text describes boundaries, not standing authorization.
4. Publish within the user's explicit authorized scope after verification. Ask only if the target, content, visibility, or scope is unclear or has materially changed.

Private source files must never be staged in the public repository, even temporarily.
