"""Research-table style v2: literal CSV cells, trusted TeX captions, fitted width."""
import argparse,csv,re
from pathlib import Path
def escape_latex(text):
    replacements={"\\":r"\textbackslash{}","&":r"\&","%":r"\%","$":r"\$","#":r"\#","_":r"\_","{":r"\{","}":r"\}","~":r"\textasciitilde{}","^":r"\textasciicircum{}"}
    return ''.join(replacements.get(c,c) for c in text)

def convert(csv_file,output_file,caption='',label='',note='',first_text_columns=1,bold_min=False):
    src,dst=Path(csv_file),Path(output_file)
    if src.resolve()==dst.resolve():raise ValueError('input/output must differ')
    if label and not re.fullmatch(r'[A-Za-z0-9:._-]+',label):raise ValueError('invalid label')
    with src.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.reader(f))
    if not rows or any(len(row)!=len(rows[0]) for row in rows):raise ValueError('ragged or empty CSV')
    n=len(rows[0]);lines=[r'\begin{table}[!htbp]',r'\centering',r'\small',r'\caption{'+caption+'}',r'\label{'+label+'}',r'\setlength{\tabcolsep}{4pt}',r'\renewcommand{\arraystretch}{1.15}',r'\resizebox{\textwidth}{!}{%',r'\begin{tabular}{'+'l'*first_text_columns+'r'*(n-first_text_columns)+'}',r'\toprule',' & '.join(escape_latex(x) for x in rows[0])+r' \\',r'\midrule']
    for row in rows[1:]:
        means={i:float(m.group()) for i,x in enumerate(row) if i>=first_text_columns and (m:=re.match(r'^-?\d+(?:\.\d+)?',x))}
        minimum=min(means.values()) if means else None
        cells=[]
        for i,x in enumerate(row):
            text=escape_latex(x)
            if bold_min and i in means and means[i]==minimum:text=r'\textbf{'+text+'}'
            cells.append(text)
        lines.append(' & '.join(cells)+r' \\')
    lines += [r'\bottomrule',r'\end{tabular}%',r'}']
    if note:lines += [r'\par\vspace{3pt}{\footnotesize '+note+'}']
    lines += [r'\end{table}'];dst.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return dst

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('csv');p.add_argument('-o','--output',required=True);p.add_argument('--caption-file',type=Path);p.add_argument('--label',default='');p.add_argument('--note-file',type=Path);p.add_argument('--first-text-columns',type=int,default=1);p.add_argument('--bold-min',action='store_true');a=p.parse_args()
    print(convert(a.csv,a.output,a.caption_file.read_text() if a.caption_file else '',a.label,a.note_file.read_text() if a.note_file else '',a.first_text_columns,a.bold_min))
