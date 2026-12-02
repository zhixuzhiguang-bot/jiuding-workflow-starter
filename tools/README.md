# 本地工具源码包

9 项工具及 1 个 Slurm 健康读取模板。每个子目录包含源码、配置样例、使用说明和基本功能测试。发行目录可以整体搬到自己的工作目录；运行数据由各工具在指定位置创建。

## 安装与检查

安装 Python 3.11+（桌面待办需要 tkinter；Windows Python 官方安装含该组件）。从本目录执行：

```sh
python install.py --venv .venv
```

Windows：

```powershell
.venv/Scripts/python doctor.py
.venv/Scripts/python smoke.py --receipt ../tools-smoke.json
```

Linux/macOS 使用 `.venv/bin/python`。`doctor.py` 检查安装依赖并列出外部配置；`smoke.py` 在临时干净源码副本中测试，离线生成合成数据，结束清理副本。司算使用 Windows .NET Framework 的 C# 编译器。各工具可按自己的 requirements 单独安装。

## 工具与入口

|目录|基本功能|启动/使用入口（在该目录执行）|
|---|---|---|
|todo|Excel 待办、筛选、编辑、冲突保护|`python init_workbook.py` 后 `python app.py`，详见参数帮助|
|sisuan|计算进度桌面浮窗、进度JSON适配|`powershell -File Launch-ProgressWidget.ps1 -RegistryPath examples/jobs.example.json`|
|csv-to-latex|CSV 转 LaTeX，基础版及科研格式扩展|`python csv_to_latex.py input.csv`|
|eta-estimator|进度事件缓存与剩余时间估计|`python eta_engine.py --help`|
|shared-task-pool|SQLite任务池、依赖、租约及worker|`python demo.py --work NEW_DIRECTORY`|
|hpc-result-archive|本地归档索引、SHA核验及精确恢复|`python archive.py --help` / `python restore.py --help`|
|mail-monitor|Graph增量采集、持久outbox、分类ACK和定时摘要|先按README配置认证，再 `python graph_collect.py --config graph_config.json`|
|scholar-monitor|逐篇引用增量、观测证据、幂等outbox|配置profile和既有baseline，再 `python monitor.py --baseline BASELINE --state STATE`|
|copy-review|本地文案选择、锁版及中英对齐|`python server.py --open`|
|advanced-health|OpenSSH只读Slurm健康快照|`python slurm_health.py --help`|

运行 `python smoke.py --tool TOOL` 可单测一项。子目录 README 是完整参数和配置入口。

## 外部配置

邮件需要自己的 Microsoft 账号授权：可选自有公共客户端 MSAL，或官方 Microsoft Graph PowerShell SDK 2.42.0。后台只使用 silent-only 认证和 GET 请求。事件投递需要自行安装支持 `queue` 的 Codex CLI、设置消费 chat，并验证实际 ACK；包内保留消费者分类/ACK命令。Scholar 需要自己的 profile 和已有基线，首次使用按其README准备观测数据。定时采集本身由本地 Python 循环完成。

ETA 的通用核心使用输入JSON；其生产适配入口另需站点遥测和science映射。归档发行版提供本地打包/恢复，生产远端监督、删除策略仍由部署方配置。健康模板用标准 OpenSSH alias；特定批次恢复依赖科学输入、checkpoint和资源合同，见 advanced-health 说明。

测试数据均为合成数据。运行时依赖通过安装命令取得；本源码包的验证回执由发布方另存。第三方 Codex CLI、Python、PowerShell、Graph SDK、TeX 和编译器按各自发行渠道安装。
