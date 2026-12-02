# 司算 / Sisuan progress widget

Windows 桌面浮窗，用本地 JSON checkpoint 显示计算进度、已分配量、用时及 ETA。依赖 Windows PowerShell 和 .NET Framework 4.x；源码现场编译。

```powershell
powershell -NoProfile -File ./doctor.ps1
powershell -NoProfile -File ./build.ps1
powershell -NoProfile -File ./Launch-ProgressWidget.ps1 -RegistryPath ./examples/jobs.example.json
```

示例是暂停状态的合成任务。生产使用时建立自己的 jobs.json，以每个 job 的 `id`、`name`、`progress_path` 指向 checkpoint，路径相对于注册表目录。`archived_jobs` 可保存历史任务。

登记实际任务：
```powershell
./Register-ProgressJob.ps1 -Id my-job -Name 'My calculation' -ProgressPath ./progress.json -RegistryPath ./jobs.json -NoLaunch
./Launch-ProgressWidget.ps1 -RegistryPath ./jobs.json
```

checkpoint 必填：`status`（running/paused/queued/completed/failed）、非负 `completed`/`total`、ISO8601 `updated_at`。可选：`allocated`、`elapsed_seconds`、`eta_seconds`、`eta_updated_at`、`pid`、`stale_after_seconds`、`detail`。用临时文件+原子替换发布 checkpoint。
保留 shared_pool 的 pool_status.json 计数核对，以及 institution100k/institution1000/split_x/settlement_* 旧格式适配器；适配器通过 job 的 adapter/source_path 显式选用。默认入口读取标准 checkpoint。计算端采集和远端认证由使用者配置。
刷新间隔、字号、颜色、别名和窗口位置在 UI 设置，偏好保存在可执行文件旁。已完成任务通过右键“显示历史项目”查看。
doctor 在临时目录编译并执行内置自测和合成 checkpoint 快照，结束清理临时产物。
