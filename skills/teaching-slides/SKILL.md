---
name: teaching-slides
description: Create or extend the user's mathematics lecture slides using his completed lectures as the teaching-flow reference, with concise prompts and mathematically meaningful visuals. Also covers content-based LaTeX-to-PowerPoint completion.
metadata:
  protocol_id: JD-P015
---

# JD-P015 · 数学课堂 slides

九尾负责讲授组织和初稿，九鼎审内容、数学准确性与推进逻辑。已有01—06讲属于用户完成的示范稿，不能误当成待补内容。先读用户指定参考，学习整套跨讲次的节奏，保留原主题与模板。

## 讲授 flow

从学生能理解的问题、现象或图像进入，逐步形成数学表达；计算之后回到含义。条件变化、反例和比较承担教学任务。按内容安排几页展开同一个问题，给课堂提问和板书留下空间。

用条头式短句、关键词和必要公式；不要把每页写成讲稿或论文段落。信息太多时拆页，参考公式独立成附录。不是机械执行“每页三条”或固定页数。

## 可视化

图要解释数学关系：误差带展示“从某项起全部落入”、左右切线解释不可导、正负面积区分净积累与总量、同分布的密度与CDF互相对应。曲线、割线、切线和坐标按真实函数计算，不用形似但错误的示意。

公式表按用户课程范围完整覆盖，标清适用条件和常数；“完整”不意味着无限扩张到未教课程。练习可以先停顿再揭示答案，避免提前把全部解题话术写出。

## 审核与最终载体

按用户要求主要审内容，不在本地小排版上反复耗时。仍需检查编译成功、缺图、错误公式、严重重叠及可读性。用户最后还会审细节时，不因细微视觉修饰延迟交付。最终要求 Overleaf 则上传并核实云端主文件与编译，只有本地完成不能声称已上传。

补 PowerPoint 时按页内容匹配 LaTeX frame，不能按页数差直接追加。先备份原稿，保留更完整的已有实证结果；复用真正的占位页，给出缺页和插入位置。复杂矩阵优先可编辑数学，必要时高清公式图并说明；不能以纯文本下划线或摘要代替原式。修正版本明确命名，避免用户审到旧稿。

LaTeX交付执行[单一可编辑主文件流程](../LATEX_SINGLE_MAIN_WORKFLOW.md)，正文、表格及slides内联到主.tex；正常依赖按该流程保留。
