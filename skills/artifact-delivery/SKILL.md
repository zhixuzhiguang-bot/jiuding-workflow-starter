---
name: artifact-delivery
description: Deliver the user's revised LaTeX projects to Overleaf with version preservation and remote verification. Homepage single-file updates route to JD-P025 through this compatible entry.
metadata:
  protocol_id: JD-P002
---

# JD-P002 · 保留原稿的文件交付

以用户最新文件/线上修改为权威。交付前核实来源版本；不能用较早本地稿覆盖用户刚在Overleaf改过的内容。用户只授权语法时，检查适不适合发给别人不构成修改研究内容的许可。

## Overleaf

保留原项目及原稿，按本次目标选择新增主文件、独立项目或明确授权替换。上传自包含TeX及依赖，核对图片、模板、bibliography、编译器与主文件。PDF已编译不等于源码包自包含。

本地必要验证完成后继续上传，不把上传留作“有需要再做”。核验远端文件与云端编译，给项目链接；仅本地编译或上传尝试不能称为完成。若用户在手机上，优先查电脑已有授权会话，避免让用户反复找不可见窗口。认证确实失效或工具不支持时说明具体阻塞与已保存文件，不能绕过认证或编造成功。

按项目拆分中英文稿时保持用户内容与署名，区分独立PDF、合订本和源码包。用户恢复原文要求可用正文比对证明，不再悄悄润色内容。

## 主页 CV 或其他单文件更新
主页CV或其他单文件更新独立执行[JD-P025 主页单文件更新](../homepage-file-update/SKILL.md)。旧JD-P002入口继续路由到该协议。

## 最小交付记录

记录来源版本、旧版保存位置、生成/上传/发布结果、实际核验范围及剩余阻塞。若需要邮件交付，按当前明确授权另执行，并核实服务器记录与附件；该skill本身不授予对外发送权限。

LaTeX交付执行[单一可编辑主文件流程](../LATEX_SINGLE_MAIN_WORKFLOW.md)，正文、表格及slides内联到主.tex；正常依赖按该流程保留。
