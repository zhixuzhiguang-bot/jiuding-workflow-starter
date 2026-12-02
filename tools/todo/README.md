# Todo / 待办清单

Python 3.10+、Tkinter 和 openpyxl。Windows Python 安装时保留 Tcl/Tk 组件。

```powershell
python -m pip install -r requirements.txt
python doctor.py
python init_workbook.py
python app.py
python -m unittest -v test_store
```

自选数据位置：`python init_workbook.py path/to/tasks.xlsx`，然后 `python app.py --data path/to/tasks.xlsx`。
初始化只创建新空表，已有文件会报 FileExistsError。工作簿是任务数据源；窗口偏好和未提交草稿位于工作簿旁，备份位于其 backups 子目录。
支持新增、编辑、删除、状态/类别筛选、自动读取 Excel 修改、稳定行 ID、冲突检测及原生 Excel 日期。
请保持任务页首行字段不变。Excel 新增行可空置 ID，由程序生成并写回。测试仅使用临时合成工作簿。
