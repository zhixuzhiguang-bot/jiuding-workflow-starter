# Offline ETA estimator

Python 3.10+; standard library only. The core estimates staged workload time and simulates CPU/memory capacity, dependency ordering, persistent workers and allocation expiration. Timing events are incrementally deduplicated by immutable ID in SQLite.

```sh
python doctor.py
python eta_engine.py example_input.json --state events.sqlite3 --output estimate.json
python test_eta_engine.py
```

`example_input.json` is synthetic. `tasks` contain IDs, platform profiles, resource requests and dependencies; each stage has workload complexity and a positive benchmark prior. Fast/central/slow results are sensitivity scenarios. Each event supplies `id`, `group`, `complexity`, `seconds`. `--state` is the local calibration database; `--output` is generated JSON.

## Optional project adapters

`sisuan_adapter.py` retains the original domain-specific complexity formulas and widget field mapping. Copy `adapter.config.example.json` to `adapter.config.json`, then supply project-owned manifests, benchmark, telemetry and worker capacity files. Relative paths resolve against that config. `ETA_ADAPTER_CONFIG` selects another file. `run_cached()` loads these inputs explicitly and writes to configured `state_dir`. Its local-memory telemetry uses Windows. These project-specific inputs are not generic defaults and are not bundled.

`collect_remote.collect_eta_v2(keys, sampled_at, config)` is the corresponding bounded, read-only Slurm/project collector. Its required path/user fields are shown in `collector.config.example.json`; deploy on an authorized host with `squeue` and `sacctmgr`. It writes only its configured measurement cache. The generic estimator and synthetic test suite run independently of these adapters. Site adapter live integration requires the site's actual data and scheduler.
