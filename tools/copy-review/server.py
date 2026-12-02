import argparse,json,secrets,threading,webbrowser
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from core import Store,ReviewError
BASE=Path(__file__).resolve().parent
def serve(port,data,open_browser):
 store=Store(data);token=secrets.token_urlsafe(32)
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*a):pass
  def respond(self,status,obj):
   raw=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
  def do_GET(self):
   if self.path=='/':
    raw=(BASE/'index.html').read_text(encoding='utf-8').replace('__TOKEN__',token).encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
   elif self.path=='/api/reviews':self.respond(200,store.listing())
   elif self.path.startswith('/api/review/'):
    try:self.respond(200,store.load(self.path.rsplit('/',1)[1]))
    except Exception as e:self.respond(400,{'error':str(e)})
   else:self.respond(404,{'error':'不存在'})
  def do_POST(self):
   if self.headers.get('X-Review-Token')!=token:return self.respond(403,{'error':'本地会话校验失败，请刷新页面'})
   try:
    n=int(self.headers.get('Content-Length',0))
    if n>20000000:raise ReviewError('审阅包超过20MB')
    d=json.loads(self.rfile.read(n));action=self.path.rsplit('/',1)[1]
    s=store.create(d['package']) if action=='import' else store.mutate(d['id'],d['revision'],action,d)
    self.respond(200,s)
   except Exception as e:self.respond(409,{'error':str(e)})
 server=ThreadingHTTPServer(('127.0.0.1',port),Handler);url=f'http://127.0.0.1:{server.server_port}/'
 print(json.dumps({'url':url,'data_directory':str(Path(data).resolve())}),flush=True)
 if open_browser:threading.Timer(.5,lambda:webbrowser.open(url)).start()
 server.serve_forever()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8766);p.add_argument('--data',default=str(BASE/'state'));p.add_argument('--open',action='store_true');a=p.parse_args();serve(a.port,a.data,a.open)
