# Jiuding Workflow Starter

## 在 Codex 里安装

用 Codex 打开解压后的仓库根目录，在聊天框输入

> 安装九鼎

也可以输入“执行九鼎安装协议”。Codex 会运行安装程序，登记 18 个独立角色，核验派单和回传。看到 ready 就可以在同一聊天里输入“九鼎，帮我出一道小学数学题”。重复输入安装指令会复用原来的角色。首次运行使用已登录的 Codex CLI、Python 3.10+ 和模型额度。

还没下载时，可在新目录的 Codex 聊天框直接输入

> 安装 https://github.com/zhixuzhiguang-bot/jiuding-workflow-starter 里的九鼎，按仓库 AGENTS.md 执行。

一个可在本地部署的 AI 工作流启动包。把协调、领域工作、持久记忆和独立核验分开，用少量文件与成熟流程保持工作连续性。

This is a local workflow starter for Codex, with portable roles, skills, private-memory templates, and an offline initializer. It is **not** a standalone AI model, hosted service, or autonomous multi-agent server. You supply the host application, model access, and any service connections.

版本 0.3.1，含 33 项协议和 18 个协作角色。

**[下载当前版 ZIP](https://github.com/zhixuzhiguang-bot/jiuding-workflow-starter/archive/refs/heads/main.zip)** · [历史版本 0.2.0](https://github.com/zhixuzhiguang-bot/jiuding-workflow-starter/releases/tag/v0.2.0)

## 可选的命令行用法

准备 Python 3.10+ 和已登录的 [Codex CLI](https://developers.openai.com/codex/cli/)，确认 `codex login status` 成功。在解压后的仓库根目录运行

```sh
python scripts/workflow.py start my-assistant
```

首次启动自动安装协议和工具源码，为 18 个角色逐个创建持久 Codex 会话，保存 ID，并实际跑一轮中枢派单、研究模块计算、中枢收回的随机测试。联网调用模型并消耗额度。看到 `"status": "ready"` 后进入工作区

```sh
cd my-assistant
python jiuding.py ask "请研究模块算出 12、15、24 的平均数，并说明方法"
python jiuding.py dispatch research engineering "请计算 53 乘 17 并给出算式" --id sample-01
python jiuding.py status
python jiuding.py test
```

`ask` 由中枢选择一个专业模块。用 `dispatch 发起角色 接收角色 任务` 指定任意两个不同角色。发起方在原会话派单，接收方处理，路由器把完整结果送回发起方复核。输出中的 `result` 是执行结果，`final` 是发起方答复。角色键见 [roles.json](templates/workspace/roles.json)。Windows 可将 python 换成 py -3。

重复运行同版 start 会核对并复用已有会话。status 逐个核实宿主登记，test 重新实测通信。使用新目录安装本版，保留旧工作区。只需离线复制文件时用 `python scripts/workflow.py init my-assistant`，随后用 start 启用协作。各工具额外依赖见 [工具说明](tools/README.md)。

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

[33项协议入口](skills/PROTOCOL_INDEX.md)和[本地输入绑定](skills/LOCAL_INPUTS.md)随初始化安装。若发行目录含tools/，初始化器会把源码和配置样例一并复制到工作区tools/。工具实际安装、基础功能测试和认证步骤由各工具README说明。新设备按需配置外部连接；脚本采集/空轮与模型语义处理分开。

## 安装验收

从仓库根目录执行 `python tests/live_install.py NEW_DIRECTORY` 可在全新目录和独立 Python 环境中复核创建、重启、派单、回传和重复任务拦截。会创建另一套测试会话并使用模型额度，建议仅在发行验收时运行。
