# 公共任务池（离线实现）

三个文件层各自负责一件事：`tasks.json` 只有 opaque ID、CPU/内存、依赖 ID 和预计时长；`execution_manifest.json` 把 ID 映射到 argv、可选 input_path 和成功文件；`science_map.json` 保留场景与重复编号等科学解释。池核心只导入第一层，执行器按第二层运行。

权威 SQLite 数据库放在**唯一权威机的本地磁盘**。所有读写经过该机的 `pool.py` 或 `gateway.py`；跨机器使用 SSH 调用固定入口，工作机不直接打开共享盘上的数据库。发行包包含本地合成联调；远端使用站点配置的 SSH 固定入口。

快速检查和完整本地示例（目录须不存在）：

```sh
python -m pip install -r requirements.txt
python doctor.py
python demo.py --work ./demo-output
python tests/check_worker.py
```

需要 Python 3.10+，核心仅用标准库。Windows 执行器另需 `psutil`，用于丢失租约时停止并确认子进程树退出。初始化与导入示例：

```powershell
python pool.py --db C:/task-pool/pool.sqlite init
python pool.py --db C:/task-pool/pool.sqlite import --payload-file examples/tasks.json
python pool.py --db C:/task-pool/pool.sqlite status
```

普通动作从 stdin 读取 JSON，也可用 `--payload-file`。`rpc` 模式输入为 `{"action":"claim","payload":{...}}`。成功 stdout 为 `{"ok":true,"action":"...","data":{...}}`；拒绝返回 `{"ok":false,"action":"...","error":{"code":"...","message":"..."}}`，退出码 2。

| 动作 | payload |
|---|---|
| init | 可选 `result_root`，默认 DB 同目录的 results |
| import | `{"tasks":[{"id":"t0001","resources":{"cpu":1,"memory_mb":64},"dependencies":[],"estimated_duration_s":30}]}` |
| claim | `{"worker_id":"local01","capacity":{"cpu":4,"memory_mb":4096},"lease_seconds":300}` |
| heartbeat | `{"id":"t0001","attempt_token":"领取返回的token","lease_seconds":300}` |
| complete | `{"id":"t0001","attempt_token":"...","result":{"path":"执行机的结果目录"}}` |
| fail | `{"id":"t0001","attempt_token":"...","error":"实际错误"}` |
| status | `{}`，或 `{"id":"t0001"}` |
| recover | `{"id":"t0001","confirm_old_execution_stopped":true,"reason":"已核实旧执行停止的依据"}` |

`claim.data.task` 为任务或 `null`。任务包含 `id`、`attempt_token`、`attempt_number`、Unix 秒形式的 `lease_expires_at`、`resources`、`estimated_duration_s`、`result_key=ID/token` 和权威机的 `result_dir`。执行机可使用自己的 `result_root/result_key`，完成回执记录实际工件路径与摘要。

每次操作使用 `BEGIN IMMEDIATE` 事务。依赖全部完成且资源适合的任务才可领取；优先分数为“预计秒数＋排队秒数”，同分按等待时间和 ID 排序。`capacity` 是该 worker 的**总资源配额**，池会扣除同一 worker 正在运行及隔离中的占用。实际资源配额由执行侧确认；HPC worker 应在获配资源内领取。

租约到期进入 `quarantined`，保留资源占用，不能直接重投。确认旧执行停止后，显式 `recover` 才重新排队。每次领取生成新 token 和独立结果目录；旧 token 的心跳、完成或失败回执均被拒绝。失败任务也由显式 recover 处理。相同任务定义可重复导入；冲突定义、未知依赖、依赖环和路径穿越 ID 会被拒绝。

`worker.py` 的配置格式在其文件头部：`worker_id`、`capacity`、`allocation_confirmed=true`、`resource_context`、`execution_manifest`、执行机 `result_root` 和 `transport`。本地 transport 指向 Python、pool CLI 和 DB；SSH transport 只指定 host 与固定、安全的绝对 `remote_entrypoint`。该入口由站点安装的包装脚本执行：

```sh
exec /absolute/python /absolute/gateway.py --config /absolute/gateway.json
```

服务器配置仅需 `{"db_path":"/authority/local-disk/pool.sqlite"}`。动态请求走 stdin JSON；gateway 只开放 claim、heartbeat、complete、fail、status。初始化、导入和恢复由权威机 CLI 执行。示例 execution manifest 的 `python` 可替换为实际解释器绝对路径；argv 由 subprocess 参数列表执行。

保存执行器配置后运行 `python worker.py worker_config.json`。一次调用领取并完成一个任务；外层执行循环可在资源仍获配时再次调用。返回 `idle` 表示当前没有适配且依赖已就绪的任务。最小本地配置如下，路径替换为实际绝对路径：

```json
{"worker_id":"local01","capacity":{"cpu":1,"memory_mb":256},"allocation_confirmed":true,"resource_context":"local","execution_manifest":"C:/task-pool/execution_manifest.json","result_root":"C:/task-pool/attempts","transport":{"kind":"local","python":"C:/Python/python.exe","cli":"C:/task-pool/pool.py","db":"C:/task-pool/pool.sqlite"}}
```

HPC 配置用 `resource_context: "slurm"`，worker 在已有 `SLURM_JOB_ID` 的资源分配内启动；transport 改为固定 SSH gateway。凭据由现有 SSH 配置提供。
