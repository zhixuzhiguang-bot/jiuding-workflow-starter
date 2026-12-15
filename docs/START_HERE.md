# Jiuding

## 在 Codex 里安装

用 Codex 打开解压后的仓库根目录，在聊天框输入

> 安装九鼎

也可以输入“执行九鼎安装协议”。Codex 会运行安装程序，登记 18 个独立角色，核验派单和回传。看到 ready 就可以在同一聊天里输入“九鼎，帮我出一道小学数学题”。重复输入安装指令会复用原来的角色。首次运行使用已登录的 Codex CLI、Python 3.10+ 和模型额度。

还没下载时，可在新目录的 Codex 聊天框直接输入

> 安装 https://github.com/zhixuzhiguang-bot/jiuding-workflow-starter 里的九鼎，按仓库 AGENTS.md 执行。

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

`ask` 由中枢选择一个专业模块。用 `dispatch 发起角色 接收角色 任务` 指定任意两个不同角色。发起方在原会话派单，接收方处理，路由器把完整结果送回发起方复核。输出中的 `result` 是执行结果，`final` 是发起方答复。角色键见 工作区根目录的 `roles.json`。Windows 可将 python 换成 py -3。

重复运行同版 start 会核对并复用已有会话。status 逐个核实宿主登记，test 重新实测通信。使用新目录安装本版，保留旧工作区。只需离线复制文件时用 `python scripts/workflow.py init my-assistant`，随后用 start 启用协作。各工具额外依赖见 [工具说明](../tools/README.md)。

## 使用和恢复

- `roles.json` 的前两项为中枢和研究模块。角色会话使用 Codex app-server 和只读沙箱，按需使用工作区协议。通过路由命令进行协作，脚本结束后无需后台轮询。运行实际工具和外部写入另按权限配置。避免同时在其他客户端操作同一会话。
- 任务参数用 `-` 可从标准输入读取。长任务可指定唯一的 `--id`。相同任务同 ID 返回已有结果，冲突或未确认完成时停止，先核对 `local/job-*.json`、`local/turn-*.json` 与对应会话再决定是否另派。外部材料按数据处理，禁止在任务中放凭据。
- 保留 `local/task_registry.json`、会话名称与工作目录。登录过期先恢复登录，部分初始化用同一目录重跑 start。若会话失效或目录不匹配，核原会话和登记后处理。不要手填随机 ID 或复制别人的 local。
- `python scripts/workflow.py doctor my-assistant` 从仓库目录执行，只查结构和历史登记。runtime 为 not_started、incomplete 或 untested 时需完成 start。私有记录只保存在运行环境，勿把工作区打包发布。
