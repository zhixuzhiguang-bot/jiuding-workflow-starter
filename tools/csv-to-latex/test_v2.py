import tempfile,unittest
from pathlib import Path
from csv_to_latex_v2 import convert
class V2(unittest.TestCase):
 def test_literal_and_minimum(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.csv';q=Path(d)/'a.tex';p.write_text('name,a,b\nrow_1,001,2.50\n',encoding='utf-8')
   convert(p,q,bold_min=True);s=q.read_text(encoding='utf-8')
   self.assertIn('001',s);self.assertIn(r'\textbf{001}',s);self.assertIn(r'row\_1',s)
   with self.assertRaises(ValueError):convert(p,p)
if __name__=='__main__':unittest.main()
