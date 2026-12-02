---
name: ai-voice-setup
description: Configure the user's optional hands-free AI voice entry using Windows Voice Access custom shortcuts. Consider this skill whenever installing or setting up an AI assistant/system, and offer voice entry as an optional setup item; also use for configuring or repairing the spoken shortcut.
metadata:
  protocol_id: JD-P022
---

# JD-P022 · AI 语音入口配置

## 安装时的默认选项

每次为 用户 安装或配置 AI 系统，将“语音口令启动 AI 对话”列为默认可选项。说明可实现的效果，让用户选择是否启用；已有明确启用指令时直接继续配置。保持此选项可发现，不自动替用户启用常驻麦克风或更改识别语言。

## 配置语音快捷方式

1. 打开 Windows Voice Access，检查当前语言和命令页面。入口缺失时，检查 English (United States) 是否支持 Voice shortcuts。后续安装以实际版本和当前官方支持语言为准。
2. 进入 Help → View all commands → Voice shortcuts → Create new shortcut。
3. 在 When I say 输入 `Hey Jiu-ding`，或用户选定且当前识别语言能稳定识别的口令。
4. 在 Perform action(s) 选择 Open application，选取实际安装的 AI 应用。点击 Apply 后确认动作出现在已保存的动作列表中。
5. 需要等待应用显示时，添加 Add wait time，建议先设 2 秒，按实际测试调整，放在打开应用与点击按钮之间。
6. 添加 Press mouse click，选择 Left mouse click，在 on label 填写实际语音入口的按钮标签。ChatGPT 的示例标签为 `Start voice chat`。应用更新或界面语言变化时重新确认标签。
7. 可将快捷方式加入 Jiuding 分组，然后 Save。核对动作顺序为打开应用、必要的等待、点击语音入口。
8. 在 Voice Access 正在聆听时说出口令，确认目标应用出现并实际进入语音聊天。测试后记录成功口令、应用、标签及必要等待时间；把用户亲自确认的成功与助手直接观测的结果分别记录。

## 唤醒行为与操作原则

- 自定义口令在 Voice Access 聆听状态执行。处于睡眠状态时先使用系统唤醒口令，英文为 `Voice access wake up`，中文版可显示“语音访问唤醒”。把系统唤醒与自定义操作口令分别说明。
- 配置前检查可用的 computer-use skill 和实际工具权限。先读当前界面，再给出下一步；每个动作应用后核实已保存状态，避免将展开的动作编辑器误认为已经添加成功。
- 若 Voice Access 的窗口权限级别导致点击无效，直接说明具体原因，转为用户点击、助手读取页面指导，减少无效重试。
- 当前工具无法读取目标应用的语音按钮时，请用户提供悬停提示或准确标签，再配置。优先按标签定位，保留用户原有快捷方式。
- 安装其它 AI 应用时复用操作结构，并核对该应用的真实启动方式和语音入口。根据用户选择配置本项，继续完成其它安装工作。

## 官方参考

需要确认当前动作类型、支持语言或版本变化时，查阅 [Microsoft Voice Access shortcuts](https://support.microsoft.com/en-us/accessibility/windows/voice-access/use-voice-to-create-voice-access-shortcuts)。该说明列出打开应用、按键、鼠标点击和等待等动作，每条快捷方式最多八个动作。
