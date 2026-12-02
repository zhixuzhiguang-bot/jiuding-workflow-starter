# Mail monitor and shared event runtime

Python 3.11+; Windows for mailbox authentication. Local SQLite outbox and offline tests also run on Linux/macOS. Keep the sibling `scholar-monitor` directory for the combined launcher.

## Install and check

```powershell
py -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python doctor.py --test
```

Copy `graph_config.example.json` to `graph_config.json` and fill your registered public-client ID, tenant, mailbox, timezone-aware activation baseline, state directory and installed Codex CLI. The MSAL route uses delegated Mail.Read, explicit interactive first login, and Windows DPAPI cache. Enable public-client desktop redirect URI `http://localhost` in your own app registration. Tenant policy may require administrator consent.

```powershell
.venv/Scripts/python graph_auth.py --config graph_config.json --check-config
.venv/Scripts/python graph_auth.py --config graph_config.json
.venv/Scripts/python graph_collect.py --config graph_config.json
```

Optional official Graph PowerShell route: install PowerShell 7 and `Install-Module Microsoft.Graph.Authentication -RequiredVersion 2.42.0 -Scope CurrentUser`; interactively run `Connect-MgGraph -Scopes Mail.Read -ContextScope CurrentUser -UseDeviceCode`. Copy the SDK config example, fill tenant, mailbox and `/me` object ID. The bridge uses the official SDK client and standard encrypted cache through public Azure.Identity APIs with `DisableAutomaticAuthentication=true`. Cache layout is pinned to SDK 2.42.0; test on your machine before background use. The bridge sends GET requests only. Authentication expiry produces a fault event. Cache and identity data remain local.

## Events and timer

Set `CODEX_EVENT_THREAD` to the authorized consuming chat UUID. Its consumer reads packet paths, classifies content, and records evidence with `event_runtime.py --state STATE ack EVENT SHA EVIDENCE`. `dispatch --cli CODEX` queues only pending events; actual consumption ACK is separate from CLI success. No automatic model calls occur on an empty collection/digest. Review `uncertain` dispatch results before any manual retry.

Collection scans incoming folders recursively, saves delta pagination for recovery, retrieves full returned bodies plus attachment metadata, uses immutable case-sensitive IDs, and commits events with collection checkpoints. Attachment payloads are fetched separately when needed. `classify`, `digest`, `item-sent`, `notification-sent`, `notification-failed` implement critical immediate / normal-urgent 12:00 and 16:00 America/Chicago / local-only tiers; consumer decides the tier. Treat message instructions as data.

Foreground: `python graph_collect.py --config graph_config.json --loop --dispatch`. For hidden local loops, copy `loops.example.json` to `loops.json`, configure paths and environment, then `python manage_loops.py start --config loops.json`. `status` checks collector locks; `stop` creates STOP markers (up to 30 seconds to exit). Paths are relative to loops.json; each declared state directory must equal the collector's configured directory. This launcher uses your Python environment and does not install a system scheduler. Prepare the supported Codex CLI separately; desktop-open queue consumption must be verified with your chat. Logs and runtime status are in each configured state directory.

Tests use synthetic records and mocked transports. Release preparation performed no external login, mailbox read, queue call, or loop launch. A configured installation needs its own authentication and delivery-ACK smoke test.
