---
name: homework-grading
description: Download, reconcile and grade the user's Canvas homework through the established teaching Task, producing traceable per-question scores and CSVs under the assignment's confirmed rubric. Do not use this as authorization to publish grades.
metadata:
  protocol_id: JD-P007
---

# JD-P007 · 作业下载、批改与 CSV

九尾负责评分，九鼎负责恢复用户当前口径、取得可核验输入和最终验收。新作业先查用户所说“上一次”具体指哪次最终批改；旧模型或旧迟交口径不可凭印象套用。

## 核对输入

确认课程/section、assignment ID、截止时间和时区、合班范围、题目版本、总分及逐题规则。Canvas批量包保留原始ZIP；按学生ID合并多文件，比较平台提交人数、文件数与名册。名单虚拟滚动未加载全不等于学生减少。

优先以正确版本的Cengage/教材核题号。用户允许从解答反推时，记录推断与疑点，多份答案交叉检查；不能把未经核实的题意当作扣分依据。不得因多数学生给同一答案就认定答案正确。

## 批改与记录

沿用获准的从宽标准，逐题保留原始分和简短具体扣分理由，同类错误一致处理。数学错误、表达简略和不确定题意区分。AI或抄袭疑点单列供教师判断，不依据文风自动惩罚。

输出可追溯记录：学生ID、姓名、提交状态、来源文件、逐题分、raw total、late flag、penalty rule、final total、复核标记。尚未评分/未提交保持与当前标准一致的空值，不能默认为0。确认完整评分后再生成所需的Canvas导入格式，列名、assignment ID、总分/百分比必须匹配原始成绩簿。

迟交规则是本次作业配置。若明确要求七折，执行 `final = raw × 0.70`，不是封顶70、每日扣30或在已扣迟交分上再次乘0.7。舍入按确认的课程规则；未规定时保留精度。

## 验收与权限

抽查代表性满分、扣分、多文件和迟交案例，确认加总、身份匹配及规则应用。保持进度与检查点；权限不可写时如实区分“下载/CSV框架已完成”与“批改未完成”，通过主控解决，不能虚构已评分。生成CSV与上传/发布成绩是不同动作，只执行该轮明确授权。
