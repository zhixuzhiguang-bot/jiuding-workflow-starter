---
name: skill-maintenance
description: Maintain user-owned skills as concise single-purpose protocols with stable unique IDs and explicit conditional cross-references. Use when creating, splitting, renaming or consolidating personal skills; do not modify vendor skills.
metadata:
  protocol_id: JD-P018
---

# JD-P018 · 个人技能维护

1. 每项 skill 只写当前工作流程，包括触发条件、输入、执行步骤、权限边界和验收方式。直接改入对应步骤。技能正文和配套说明均不写修改记录或历史版本。
2. 先查[协议索引](../PROTOCOL_INDEX.md)。每个独立职责使用稳定的 JD-PNNN 编号，写入 frontmatter 和标题。拆分时为新职责分配新编号，合并时保留主编号和仍有调用方的入口。
3. 跨技能协作写明触发条件并链接到负责该步骤的协议。操作所需的参考材料按需引用，避免重复维护同一规则。
4. 核对现行工作流程是否覆盖已确认的要求和权限范围。检查编号唯一、相对链接有效、frontmatter 可解析，运行 skill-creator 的 quick_validate.py。
5. 新增、合并或调整职责时同步[协议索引](../PROTOCOL_INDEX.md)、[功能矩阵](../PROTOCOL_FUNCTION_MATRIX.md)和[权威偏好入口](../PREFERENCE_SOURCE_INDEX.md)。模块交接的阅读清单按[JD-P020](../module-handoff/SKILL.md)生成。
