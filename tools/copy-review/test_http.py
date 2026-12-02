"""Synthetic DEMO-only HTTP acceptance, not user confirmation."""
import tempfile,json,re,subprocess,sys,time,urllib.request,urllib.error,unittest,uuid
from pathlib import Path
class HTTPContract(unittest.TestCase):
 def test_demo_http_roundtrip(self):
  temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
  path=Path(temporary.name)
  proc=subprocess.Popen([sys.executable,'server.py','--port','0','--data',str(path)],stdout=subprocess.PIPE,text=True)
  try:
   info=json.loads(proc.stdout.readline());url=info['url'];html=urllib.request.urlopen(url).read().decode();token=re.search("const token='([^']+)'",html)[1]
   def post(action,payload,auth=token):
    req=urllib.request.Request(url+'api/'+action,json.dumps(payload).encode(),{'Content-Type':'application/json','X-Review-Token':auth});return json.load(urllib.request.urlopen(req))
   p=json.loads(Path('demo_package.json').read_text(encoding='utf-8'));s=post('import',{'package':p});id=s['id']
   with self.assertRaises(urllib.error.HTTPError) as e:post('finalize',{'id':id,'revision':1,'ack_full_text':True})
   self.assertEqual(e.exception.code,409)
   with self.assertRaises(urllib.error.HTTPError) as e:post('decide',{'id':id,'revision':1,'item_id':'wording','choice':'a'},'invalid')
   self.assertEqual(e.exception.code,403)
   s=post('draft',{'id':id,'revision':1,'item_id':'wording','text':'自定义 DEMO'})
   restored=json.load(urllib.request.urlopen(url+'api/review/'+id));self.assertEqual(restored['drafts']['wording'],'自定义 DEMO')
   s=post('decide',{'id':id,'revision':2,'item_id':'wording','choice':'custom','text':'自定义 DEMO'})
   with self.assertRaises(urllib.error.HTTPError):post('decide',{'id':id,'revision':2,'item_id':'wording','choice':'b'})
   s=post('finalize',{'id':id,'revision':3,'ack_full_text':True});self.assertIn('自定义 DEMO',s['final']['text'])
   self.assertEqual(Path(s['final']['export_directory'],'final.md').read_bytes(),s['final']['text'].encode())
  finally:proc.terminate();proc.wait(timeout=5);proc.stdout.close()
if __name__=='__main__':unittest.main(verbosity=2)
