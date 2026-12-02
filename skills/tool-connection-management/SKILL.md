---
name: tool-connection-management
description: Manage the user's local tools and Codex connectors through Qintian, including installation, configuration, versions, entrypoints, authentication and runtime fault coordination. Source-code changes route to Jiqiao.
metadata:
  protocol_id: JD-P032
---

# JD-P032 · 钦天工具与连接管理

收到工具安装配置、连接认证、版本入口、自启动或运行故障任务时，先从工具索引（由本地输入绑定定位）和现行路由（由本地输入绑定定位）确认权威入口、业务owner、授权与运行登记。具体路径、版本、启动方式、状态和验收回执维护在运行登记，协议只维护工作流程。

1. 核现有安装、版本、配置和真实入口，复用唯一实例与配置。变更前保留可恢复副本；完成后读回入口、版本和相关功能，分别说明静态检查、实际运行与持续运行证据。
2. 连接器安装和权限核查使用当前plugin-management技能；Codex功能配置或故障问答读取openai-docs。认证使用已授权的官方接口及受保护凭据定位。后台运行采用静默认证；缓存缺失、过期或权限不足时记录具体错误并交九鼎处理必要交互，不让无人值守循环弹出登录。令牌和密钥不进入普通日志、任务包或ACK。
3. 自启动与恢复沿登记的唯一运行入口实施，核重复实例、进程退出、检查点和恢复结果。启动成功与端到端业务成功分别验证；脚本排队收到不等于消费者已执行。故障按最小可复现步骤交接，复用既有有效结果。
4. 源码开发修改交机巧，科学与计算实现合同及计算/HPC运行恢复沿公输责任链；数据归档与清理沿无相。todo数据与工具维护直接由机巧承接，保留用户值与已完成事项。钦天负责连接、安装配置和运行故障协调，按[JD-P014](../task-continuity/SKILL.md)回传实际证据及剩余问题。
5. 监测链由独立脚本负责定时采集、去重与空轮；只有新批或待报告内容才触发对应模型任务。更换旧调度先取得新链端到端及持续运行验收，调度切换由九鼎执行并读回。当前是否上线以运行登记为准。

交付更新后的入口/版本/配置定位、变更与恢复证据、已测能力及未测项。检验按[JD-P029](../verification-design/SKILL.md)选择具体错误与最小证据；维护技能时用[JD-P018](../skill-maintenance/SKILL.md)，模块轮换时用[JD-P020](../module-handoff/SKILL.md)。
