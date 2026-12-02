# 文案审阅

Python 3.10+，仅标准库。运行 `python server.py --open`，浏览器打开本机 127.0.0.1:8766。`--data /path/to/reviews` 指定数据目录，`--port 0` 自动分配本地端口。

选择“打开演示”，或导入 `demo_package.json`。每个修改项选择备选/保留原文/自定义，完成全文确认后锁版；导出包含原稿、终稿和修改回执。状态即时保存，revision 防止旧窗口覆盖。英文审阅包需绑定已锁版中文 SHA，并给出完整逐句 alignment。

输入格式见合成演示：source 是完整文本；items 的 start/end 是 Unicode code point 偏移（末端不含），original 必须匹配源串，每项提供2–3个不同ID的 options。可选 source_path 用于核对本地原稿变化。

验证：`python -m unittest discover -v`，覆盖状态、锁版、原稿冲突和真实本地 HTTP 往返。根目录 `python doctor.py` / `python smoke.py --tool copy-review` 提供统一入口。
