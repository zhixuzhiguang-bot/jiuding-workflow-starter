import tempfile,unittest,uuid
from pathlib import Path
from core import Store,ReviewError,digest
def package(source='甲😀 term\r\n原句。\n'):
 a=source.index('原句');return {'source':source,'items':[{'id':'one','start':a,'end':a+2,'original':'原句','options':[{'id':'a','text':'新句'},{'id':'b','text':'备选'}]}]}
class Contracts(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.s=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 def test_unconfirmed_blocked(self):
  r=self.s.create(package())
  with self.assertRaises(ReviewError):self.s.mutate(r['id'],1,'finalize',{'ack_full_text':True})
  self.assertFalse((Path(self.temp.name)/'exports').exists())
 def test_custom_restore_and_exact_bytes(self):
  r=self.s.create(package());id=r['id'];text='自定义 $\\theta$\n第二行'
  r=self.s.mutate(id,1,'draft',{'item_id':'one','text':text});self.s=Store(self.temp.name);self.assertEqual(self.s.load(id)['drafts']['one'],text)
  r=self.s.mutate(id,2,'decide',{'item_id':'one','choice':'custom','text':text})
  with self.assertRaises(ReviewError):self.s.mutate(id,3,'finalize',{'ack_full_text':False})
  r=self.s.mutate(id,3,'finalize',{'ack_full_text':True});self.assertEqual(r['final']['text'],'甲😀 term\r\n'+text+'。\n')
  folder=Path(r['final']['export_directory']);self.assertEqual((folder/'original.md').read_bytes(),package()['source'].encode());self.assertEqual((folder/'final.md').read_bytes(),r['final']['text'].encode())
 def test_source_change_invalidates_and_stale_window(self):
  r=self.s.create(package());id=r['id'];r=self.s.mutate(id,1,'decide',{'item_id':'one','choice':'a'})
  with self.assertRaises(ReviewError):self.s.mutate(id,1,'decide',{'item_id':'one','choice':'b'})
  r=self.s.mutate(id,2,'replace_source',{'package':package('新版本 term\n原句。')});self.assertEqual(r['decisions'],{})
  with self.assertRaises(ReviewError):self.s.mutate(id,3,'finalize',{'ack_full_text':True})
 def test_chinese_english_binding(self):
  cn=self.s.create({'source':'中文 term。\n','items':[]});cn=self.s.mutate(cn['id'],1,'finalize',{'ack_full_text':True})
  en={'source':'Chinese term.\n','items':[],'stage':'literal_english','chinese_binding':{'review_id':cn['id'],'sha256':cn['final']['sha256']},'alignment':[{'chinese':'中文 term。\n','english':'Chinese term.\n'}]}
  e=self.s.create(en);self.s.mutate(cn['id'],2,'replace_source',{'package':{'source':'新中文。','items':[]}})
  with self.assertRaises(Exception):self.s.mutate(e['id'],1,'finalize',{'ack_full_text':True})
 def test_bad_offsets_overlap_hash(self):
  p=package();p['items'][0]['start']+=1
  with self.assertRaises(ReviewError):self.s.create(p)
  p=package();p['source_sha256']='wrong'
  with self.assertRaises(ReviewError):self.s.create(p)
 def test_original_and_new_draft(self):
  r=self.s.create(package());r=self.s.mutate(r['id'],1,'decide',{'item_id':'one','choice':'original'});r=self.s.mutate(r['id'],2,'finalize',{'ack_full_text':True});self.assertEqual(r['final']['text'],package()['source'])
 def test_disk_source_conflict(self):
  file=Path(self.temp.name)/'source.tex';file.write_bytes(package()['source'].encode());p=package();p['source_path']=str(file.resolve());r=self.s.create(p);r=self.s.mutate(r['id'],1,'decide',{'item_id':'one','choice':'a'});file.write_bytes(b'changed')
  with self.assertRaises(ReviewError):self.s.mutate(r['id'],2,'finalize',{'ack_full_text':True})
 def test_literal_alignment_export(self):
  cn=self.s.create({'source':'中文 term。\n','items':[]});cn=self.s.mutate(cn['id'],1,'finalize',{'ack_full_text':True})
  p={'source':'Chinese term.\n','items':[],'stage':'literal_english','chinese_binding':{'review_id':cn['id'],'sha256':cn['final']['sha256']},'alignment':[{'chinese':'中文 term。\n','english':'Chinese term.\n'}]}
  r=self.s.create(p);r=self.s.mutate(r['id'],1,'finalize',{'ack_full_text':True});self.assertEqual(r['final']['alignment'],p['alignment'])
if __name__=='__main__':unittest.main(verbosity=2)
