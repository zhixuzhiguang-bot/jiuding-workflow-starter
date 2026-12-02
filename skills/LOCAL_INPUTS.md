# 当前设备输入绑定

恢复或交接时由本地索引定位实际文件，并记录版本、读取范围和缺口。下列名称说明所需输入类型，部署者按实际位置绑定。

|输入|用途|维护方|
|---|---|---|
|当前路由、任务索引、交接登记|现任身份、唯一候选、到期与迁移状态|九鼎、洛书|
|canonical、durable及明确授权记录|最新偏好、来源、适用范围、取代关系|洛书|
|角色记录及工作手册|职责与稳定工作方式|对应模块、洛书|
|项目合同、成果索引和检查点|科学口径、运行状态、恢复与下一步|项目所属模块|
|表格转换工具及README|实际脚本版本、运行参数与输出映射|公输|
|已确认文稿、批注与成功范例|写作任务的实际来源|九章及领域模块|
|资助三份资产、权威名单和历史|资格匹配、单写合并与轮次去重|洛书、白泽|
|现行数据维护清单及回执|必要保留集、活依赖、暂停与下轮维护|无相|
|服务连接与凭据管理入口|实际账号、工具和操作能力|当前宿主与获授权责任方|

空缺输入按当前任务所需补齐。真实输入保存在本地或用户指定的受保护位置；仓库提供流程和输入合同。

## 稳定绑定键

在当前设备本地来源索引中维护以下键，每项绑定实际path、version/hash和owner。新设备保留这些逻辑键，路径按实际环境填写。

|键|对应输入|
|---|---|
|canonical_preferences|canonical偏好正文|
|durable_memory|durable长期记忆|
|current_routing|CURRENT_ROUTING.json|
|current_task_index|CURRENT_TASK_INDEX.json|
|handoff_register|MODULE_HANDOFF_REGISTER.json|
|student_ack_authorization|学生收悉授权及适用范围|
|table_converter|csv-to-latex/csv_to_latex.py及选定版本|
|table_converter_readme|该转换工具的README|
|retention_checklist|现行数据维护执行清单|
|funding_watch_root|资助工作簿、三份资产、历史与检查点目录|
|module_history_sources|工作手册与命名纠正的历史来源索引|
|tools_location_index|司算等当前小工具的入口、版本和维护方|

恢复时逐项绑定任务真正需要的键；缺少键时报告键名与所需对象，沿当前责任链准备输入。

## 记录字段

- 来源记录：subject、value、source、observed_at、confidence、sensitivity、owner、supersedes。
- 任务记录：stable_id、name、owner、status、evidence、next_action、deadline/timezone、pending_external_action。
- 阅读记录：path、sha256、actual_ranges、reader、read_at/timezone、applicability、gaps。
- 能力记录：observed_at、approval、sandbox、cwd、work_roots、network、tools、probe_result、unknowns。
- 档案manifest：thread_id、title、path、encoding、bytes、sha256、coverage_status、last_message_time。
- 单写变更：source_version、writer、before/after、authorization_source、result、readback、remaining_steps。

这些字段用于使记录可追溯；已存在等价记录时继续沿用，避免为同一事实另建平行台账。

在 local/config.json 的 bindings 对象保存上述逻辑键到实际路径的映射。日程使用 schedule 与 timezone；账号/profile/接收人由用户配置，凭据由安全认证管理。
