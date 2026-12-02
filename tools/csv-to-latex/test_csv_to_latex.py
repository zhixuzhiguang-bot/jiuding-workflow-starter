import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from csv_to_latex import csv_to_latex, escape_latex


class ConversionTests(unittest.TestCase):
    def test_conversion_and_guards(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'sample.csv'
            source.write_text('name,int,float,id\na_b,2,1.23456,001\nA&B,3,,002\n', encoding='utf-8')
            original = source.read_bytes()
            caption = 'A&B 50% x_y $ # { } ~ ^ \\'
            latex = csv_to_latex(source, caption=caption, label='tab:mix_1', decimals=2)
            self.assertIn(r'\begin{tabular}{lrrr}', latex)
            for text in [r'a\_b', r'A\&B', '1.23', '--', r'\caption{' + escape_latex(caption) + '}']:
                self.assertIn(text, latex)
            self.assertNotIn('001', latex)  # Preserve original pandas inference.
            self.assertIn('1.2346', csv_to_latex(source))
            self.assertIn(r'\begin{tabular}{llrrr}', csv_to_latex(source, index=True, decimals=0))
            for value in [-1, 1.5, True, '2']:
                with self.assertRaises(ValueError):
                    csv_to_latex(source, decimals=value)
            for label in ['bad label', 'tab:{x}', r'\bad', 'bad%']:
                with self.assertRaises(ValueError):
                    csv_to_latex(source, label=label)
            with self.assertRaises(ValueError):
                csv_to_latex(source, source)
            self.assertEqual(source.read_bytes(), original)
            spec = importlib.util.spec_from_file_location('original', Path(__file__).with_name('original_csv_to_latex.py'))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self.assertEqual(csv_to_latex(source, caption='Plain', label='tab:plain'),
                             module.csv_to_latex(source, root/'original.tex', caption='Plain', label='tab:plain'))

    def test_cli_and_latex(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        source = root / 'mixed.csv'
        source.write_text('name,int,float,id\na_b,2,1.23456,001\nA&B,3,,002\n', encoding='utf-8')
        subprocess.run([sys.executable, '-X', 'utf8', str(Path(__file__).with_name('csv_to_latex.py')),
            str(source), '--caption', 'A&B 50% x_y $ # { } ~ ^ \\', '--label', 'tab:mix_1', '--decimals', '2'], check=True)
        (root/'compile.tex').write_text('\\documentclass{article}\n\\usepackage{booktabs}\n\\begin{document}\n\\input{mixed.tex}\n\\end{document}\n')
        engine = shutil.which('pdflatex')
        if not engine:
            self.skipTest('Optional pdflatex compilation: install TeX Live or MiKTeX')
        run = subprocess.run([engine, '-interaction=nonstopmode', '-halt-on-error', '-no-shell-escape', 'compile.tex'], cwd=root, capture_output=True, text=True)
        (root/'compile_stdout.txt').write_text(run.stdout + run.stderr, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stdout[-2500:])
        self.assertTrue((root/'compile.pdf').is_file())


if __name__ == '__main__':
    unittest.main()
