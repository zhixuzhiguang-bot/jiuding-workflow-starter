# CSV → LaTeX

Python 3.10+。从本目录执行：

```sh
python -m pip install -r requirements.txt
python csv_to_latex.py input.csv --caption "Table caption" --label tab:results
python csv_to_latex_v2.py --help
python -m unittest discover -v
```

基础版使用 pandas 类型推断、LaTeX 转义和小数位设置；输出默认为输入同名 `.tex`。`original_csv_to_latex.py` 是基础版回归比较入口。v2 保留 CSV 字面值，支持表头、最小值加粗、caption 文件及备注；caption/备注中的 LaTeX 按可信输入处理。使用 `--help` 查看各参数。

测试生成临时 CSV；安装 pdflatex 时另做真实 LaTeX 编译。根目录 `python doctor.py` 检查依赖，`python smoke.py --tool csv-to-latex` 运行测试。
