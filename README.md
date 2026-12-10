# Jiuding Workflow Starter

一个可在本地部署的 AI 工作流启动包。把协调、领域工作、持久记忆和独立核验分开，用少量文件与成熟流程保持工作连续性。

This is a local workflow starter for Codex, with portable roles, skills, private-memory templates, and an offline initializer. It is **not** a standalone AI model, hosted service, or autonomous multi-agent server. You supply the host application, model access, and any service connections.

版本：`0.2.0`。包含JD-P001—033全部33项可迁移协议，保留原12技能目录；新增工具连接、事件分流与完整角色流程；详见 [操作指南](docs/OPERATIONS.md)。


## 下载第二版

**[直接下载 v0.2.0 安装包 ZIP](https://github.com/zhixuzhiguang-bot/jiuding-workflow-starter/releases/download/v0.2.0/jiuding-workflow-starter-0.2.0.zip)** · [版本页面与校验值](https://github.com/zhixuzhiguang-bot/jiuding-workflow-starter/releases/tag/v0.2.0)

这是公开下载入口，无需 GitHub 账号。解压后按下方快速开始操作。分享时使用本公开仓库；内部系统库 codex-task-playbooks 为私有库。

## 快速开始

需要 Python 3.10 或更高版本。初始化工具只使用标准库；各小工具的运行依赖按其README安装。

下载本仓库 ZIP 并解压，或使用 Git 克隆。进入仓库目录后运行：

```sh
python scripts/workflow.py init my-assistant --dry-run
python scripts/workflow.py init my-assistant
python scripts/workflow.py doctor my-assistant
```

Windows 也可以将 `python` 换成 `py -3`。目标目录必须不存在，且其父目录必须已经存在。工具拒绝覆盖已有工作区。也可使用仓库外的绝对路径；不要使用含 `..` 的路径。上面的 `my-assistant/` 已列入本仓库 Git 忽略规则，仍然是私人工作区，不能打包分享。

随后在 Codex 中打开 `my-assistant` 目录，阅读其中的 `AGENTS.md` 与 `docs/START_HERE.md`。根据需要建立独立的协调、执行、记忆和核验 Tasks，并在本地登记它们。工具不会替你创建账号、Task 或自动化。

## 包含什么

- 可调整的角色分工与交接规则。
- 已有文稿增量修改、批注处理、计算与结果核验等通用 skills。
- 空白的本地配置、记忆和 Task 登记模板。
- 初始化、结构检查和发布前隐私扫描命令。

初始化后，skills 位于工作区 `.agents/skills/`。支持该目录的宿主可发现它们；其他宿主需要按其文档配置。文件能够被初始化，不等于宿主已登录或获得服务权限。

## 私人信息放在哪里

个人身份、联系方式、工作记录和 Task ID 仅填写到生成工作区的 `local/`，该目录默认被 Git 忽略。凭据使用宿主的安全登录或密钥管理，不写入模板或记忆文件。数据集、邮件、学生记录和聊天存档不属于本发行包。

公开仓库使用独立的新历史，不复制任何私人系统仓库的 Git 历史。把自定义工作区重新分享前，应检查所有文件及 Git 历史；`.gitignore` 不能移除已经提交的内容。

```sh
python scripts/workflow.py scan .
python -B -m unittest discover -s tests -v
```

扫描是启发式检查，只报告位置与规则，不回显匹配内容；没有发现不等于已经证明无隐私信息。业务操作仍须遵循用户当前授权，安装 skills 不赋予发信、发布或其他外部写入权限。

## 进一步阅读

- [使用入口](docs/START_HERE.md)
- [部署工具说明](CLI_TECHNICAL.md)
- [OpenAI 官方 skills 文档](https://developers.openai.com/codex/skills)

## License

本仓库原创代码、模板和流程说明采用 [MIT License](LICENSE)。不包含 Codex、模型权重、第三方插件或第三方文章的授权副本；这些产品与材料遵循各自条款。

## 完整协议与工具

[33项协议入口](skills/PROTOCOL_INDEX.md)和[本地输入绑定](skills/LOCAL_INPUTS.md)随初始化安装。若发行目录含tools/，初始化器会把源码和配置样例一并复制到工作区tools/。工具实际安装、基础功能测试和认证步骤由各工具README说明。新设备填写本地账号与角色配置后再启用外部连接；脚本采集/空轮与模型语义处理分开。
