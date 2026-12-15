# 九鼎安装入口

当用户明确说“安装九鼎”“执行九鼎安装协议”“启动九鼎”或 “Install Jiuding” 时，在当前仓库根目录直接运行安装程序。只询问用法时只作说明。

1. 选择 Python 3.10+。Windows 优先使用已有的 Codex Python `$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe`，否则尝试 py -3 或 python。macOS/Linux 使用 python3。
2. 以所选解释器执行 `-I install.py`。默认目录为本仓库内的 my-assistant。命令会调用真实 Codex 模型，需要当前账户已登录，首次创建 18 个独立持久角色并验证派单和回传。使用足够长的超时并等待同一进程结束。无需用户复制命令或手动登记角色。
3. 仅在退出码 0 且返回 ready 后，告知已安装或复用的角色数、派单验证结果及工作目录。缺少 CLI 或登录时，说明实际缺失项。遇到权限限制如实说明，保留已有进度。重复安装始终使用同一目录。不得另建测试集、替换现有角色、清空本地状态或启动外部服务。
4. 用户说“九鼎，…”并给出具体任务时，将任务原文通过 UTF-8 标准输入送入 `python -I my-assistant/jiuding.py ask -`，使用上述解释器。以实际回传的 final 回答。安装验证、宿主内部的角色启动消息和内部派单均不触发递归安装或二次转派。
