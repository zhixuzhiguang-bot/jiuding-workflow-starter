import pandas as pd
import argparse
from pathlib import Path

def csv_to_latex(csv_file, output_file=None, caption="", label="", decimals=4, index=False):
    csv_file = Path(csv_file)
    df = pd.read_csv(csv_file)
    if output_file is None:
        output_file = csv_file.with_suffix(".tex")
    column_format = ("l" if index else "") + "".join(
        "r" if pd.api.types.is_numeric_dtype(df[col]) else "l"
        for col in df.columns
    )
    latex = df.to_latex(index=index, escape=True,
        float_format=lambda x: f"{x:.{decimals}f}",
        column_format=column_format, na_rep="--")
    header = [r"\begin{table}[htbp]", r"\centering", r"\small"]
    if caption:
        header.append(r"\caption{" + caption + "}")
    if label:
        header.append(r"\label{" + label + "}")
    header.extend([r"\setlength{\tabcolsep}{5pt}", r"\renewcommand{\arraystretch}{1.18}"])
    latex = "\n".join(header) + "\n" + latex
    latex += r"\end{table}" + "\n"
    Path(output_file).write_text(latex, encoding="utf-8")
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
