---
name: verification-design
description: Design or simplify the user's verification workflows around specific errors, minimum evidence, incremental checks and measured overhead, alongside authorized execution.
metadata:
  protocol_id: JD-P029
---

# JD-P029 · 核验流程设计与简化

设计核验流程或发现核验拖慢执行时使用。输入为已批准任务、真实依赖、已有证据及变更范围；输出为最小核验安排和核验状态。

1. 核验与执行分别设计。每项检查明确要发现的具体错误、最小证据、触发点、成本和失败处理；简单任务一句话即可，沿现有授权执行。
2. 启动只检查必要输入、真实直接依赖、任务身份、防重复和资源边界。大量 HPC 计算按 [JD-P028](../hpc-execution/SKILL.md) 先部署完整计算链，额外审计与科学评估放在结果齐备后；合同内预测和必要指标计算随生产流程自动完成。其他任务的非阻塞核验可并行安排，异常只停止、修复及重验受影响任务。
3. 调度使用轻量原子完成回执与增量索引，绑定任务、输入和代码版本。复用已验结果，具体变化使受影响缓存失效。
4. 全量SHA、stat和递归历史扫描移出调度热路径。只有具体疑点或交付所需证据才定向检查；后台审计同样按具体问题限定范围。
5. 用实际wall time、CPU、I/O和补位延迟判断核验开销，优先去掉冗余检查；取舍依据任务成本和错误影响。
6. 科学结果核验聚焦代码对批准算法、直接输出对报告数字、适用写作规范，采用可追溯证据。最终核验执行 [JD-P008](../independent-verification/SKILL.md)；正式模块化开发按 [JD-P023](../modular-coding/SKILL.md)，HPC运行按 [JD-P028](../hpc-execution/SKILL.md)。
7. 分别报告执行状态和核验状态。回执明确已检查的范围、证据与剩余项，区分已提交、轻量完成检查和科学结果验证。
