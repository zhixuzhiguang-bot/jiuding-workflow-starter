"""Convert a CSV to a booktabs LaTeX table using pandas' default CSV inference."""
import argparse
from pathlib import Path
import re

import pandas as pd


def escape_latex(text):
    replacements = {
        "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%",
        "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{",
        "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in text)


def csv_to_latex(csv_file, output_file=None, caption="", label="", decimals=4, index=False):
    if type(decimals) is not int or decimals < 0:
        raise ValueError("decimals must be a non-negative integer")
    if not isinstance(label, str) or (label and re.fullmatch(r"[A-Za-z0-9:._-]+", label) is None):
        raise ValueError("label may contain only ASCII letters, digits, colon, dot, underscore and hyphen")
    if not isinstance(caption, str):
        raise ValueError("caption must be text")
    csv_file = Path(csv_file)
    output_file = Path(output_file) if output_file is not None else csv_file.with_suffix(".tex")
    if csv_file.resolve() == output_file.resolve() or (
        output_file.exists() and csv_file.samefile(output_file)
    ):
        raise ValueError("input and output must be different files")
    df = pd.read_csv(csv_file)
    column_format = ("l" if index else "") + "".join(
        "r" if pd.api.types.is_numeric_dtype(df[col]) else "l"
        for col in df.columns
    )
    latex = df.to_latex(index=index, escape=True,
        float_format=lambda x: f"{x:.{decimals}f}",
        column_format=column_format, na_rep="--")
    header = [r"\begin{table}[htbp]", r"\centering", r"\small"]
    if caption:
        header.append(r"\caption{" + escape_latex(caption) + "}")
    if label:
        header.append(r"\label{" + label + "}")
    header.extend([r"\setlength{\tabcolsep}{5pt}", r"\renewcommand{\arraystretch}{1.18}"])
    latex = "\n".join(header) + "\n" + latex
    latex += r"\end{table}" + "\n"
    output_file.write_text(latex, encoding="utf-8")
    print(f"Saved to: {output_file}")
    return latex


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file")
    parser.add_argument("-o", "--output", default=None)
    parser.add_argument("--caption", default="")
    parser.add_argument("--label", default="")
    parser.add_argument("--decimals", type=int, default=4)
    parser.add_argument("--index", action="store_true")
    args = parser.parse_args()
    csv_to_latex(csv_file=args.csv_file, output_file=args.output,
                 caption=args.caption, label=args.label,
                 decimals=args.decimals, index=args.index)
