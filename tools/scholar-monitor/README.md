# Scholar monitor

Python 3.11+, `pip install -r requirements.txt`, and sibling `mail-monitor/event_runtime.py`. `python doctor.py --test` runs synthetic offline parser, transactional outbox and checkpoint tests.

Set `SCHOLAR_PROFILE_ID` to your profile user ID. Supply your existing checkpoint via `SCHOLAR_BASELINE` or `--baseline PATH`; schema requires `observation_baseline.citation_total` and `paper_level_counts` keyed by `PROFILE:publication`. Preserve your historical pending/reported/aliases when migrating. `fixtures/` contains synthetic test data, not a live starting baseline.

```powershell
$env:SCHOLAR_PROFILE_ID='YOUR_PROFILE_ID'
$env:SCHOLAR_BASELINE='C:/your-data/scholar-baseline.json'
python scholar_read.py --baseline $env:SCHOLAR_BASELINE --output observation
python monitor.py --baseline $env:SCHOLAR_BASELINE --state state
python monitor.py --status --state state
```

For an entirely offline smoke: `python scholar_read.py --baseline fixtures/baseline.json --fixture fixtures/profile.html --output demo-observation` with SCHOLAR_PROFILE_ID unset. The fixture has two fictional papers and ten citations.

`monitor.py --loop` checks daily after 09:00 America/Chicago. Add `--dispatch --cli CODEX` and set `CODEX_EVENT_THREAD` for an authorized consuming chat. The shared mail-monitor launcher supports hidden start/status/stop for both loops. State and logs remain local; STOP marker exits the loop within 30 seconds.

Total and each paper count are compared, so increases/decreases that offset in total still produce a count-change event. New citing-paper identity remains a consumer research task. Decreases are local correction reviews; prior pending work remains separate from newly generated pending_events. `--analysis FILE` records an event_id plus analysis object. `--reconcile-baseline` explicitly adopts an externally changed canonical observation while retaining pending_events. The canonical source file is read-only during collection, and concurrent changes block dispatch/commit.

HTTP errors/CAPTCHA produce a stable fault episode and leave checkpoints intact. Repeated identical failures do not create repeated events. Raw observation evidence is saved locally. Actual site access, profile-specific parsing, CLI queue and consumer ACK require configuration-time verification; release tests are offline.
