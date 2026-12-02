"""Local review state. Offsets are Python Unicode code-point offsets, end exclusive."""
import copy,hashlib,json,os,re,threading,uuid
from pathlib import Path
from datetime import datetime,timezone

def digest(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
class ReviewError(Exception):pass
class Store:
 def __init__(self,root):
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock()
 def path(self,id):
  if not re.fullmatch('[a-f0-9]{32}',id):raise ReviewError('审阅 ID 无效')
  return self.root/(id+'.json')
 def save(self,s):
  p=self.path(s['id']);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,p)
 def load(self,id):return json.loads(self.path(id).read_text(encoding='utf-8'))
 def listing(self):return [{'id':s['id'],'title':s['package']['title'],'stage':s['package']['stage'],'updated':s['updated']} for p in self.root.glob('*.json') for s in [json.loads(p.read_text(encoding='utf-8'))]]
 def validate(self,p):
  p=copy.deepcopy(p)
  if not isinstance(p.get('source'),str):raise ReviewError('source 必须是完整字符串')
  p.setdefault('title','未命名文稿');p.setdefault('stage','chinese_review');p.setdefault('format','markdown');p.setdefault('terms',[])
  if p['stage'] not in ('chinese_review','literal_english'):raise ReviewError('未知阶段')
  if p['format'] not in ('markdown','latex','text'):raise ReviewError('format 应为 markdown/latex/text')
  if p.get('source_sha256',digest(p['source']))!=digest(p['source']):raise ReviewError('源文本 SHA 不匹配')
  p['source_sha256']=digest(p['source']);last=0;ids=set()
  if p.get('source_path') and Path(p['source_path']).read_bytes().decode('utf-8')!=p['source']:raise ReviewError('磁盘源文件已变化，请重新生成审阅包')
  for i in p.get('items',[]):
   a,b=i.get('start'),i.get('end')
   if type(a)!=int or type(b)!=int or not 0<=a<=b<=len(p['source']) or a<last:raise ReviewError('位置必须有序且不重叠，使用 Unicode code point 偏移')
   if i.get('original')!=p['source'][a:b]:raise ReviewError('待审原文与位置不一致')
   if not i.get('id') or i['id'] in ids:raise ReviewError('待审 ID 缺失或重复')
   choices=i.get('options',[])
   if not 2<=len(choices)<=3 or len({o['id'] for o in choices})!=len(choices) or any(not isinstance(o.get('text'),str) for o in choices):raise ReviewError('每项须有 2–3 个不同 ID 的文本备选')
   ids.add(i['id']);last=b
  if p['stage']=='literal_english':
   binding=p.get('chinese_binding',{});parent=self.load(binding.get('review_id',''))
   if parent['package'].get('source_path') and Path(parent['package']['source_path']).read_bytes().decode('utf-8')!=parent['package']['source']:raise ReviewError('中文磁盘源已更新，英文绑定失效')
   if not parent.get('final') or parent['package']['stage']!='chinese_review' or binding.get('sha256')!=parent['final']['sha256']:raise ReviewError('英文须绑定已锁定的中文终稿')
   pairs=p.get('alignment',[])
   if ''.join(x['chinese'] for x in pairs)!=parent['final']['text'] or ''.join(x['english'] for x in pairs)!=p['source']:raise ReviewError('逐句中英对应必须完整覆盖中文终稿和英文源稿（含换行）')
  return p
 def create(self,p):
  with self.lock:
   p=self.validate(p);s={'id':uuid.uuid4().hex,'revision':1,'package':p,'decisions':{},'drafts':{},'history':[],'created':now(),'updated':now(),'final':None};self.save(s);return s
 def check_revision(self,s,revision):
  if revision!=s['revision']:raise ReviewError('版本冲突：另一窗口已更新，请重新载入')
 def mutate(self,id,revision,action,data):
  with self.lock:
   s=self.load(id);self.check_revision(s,revision)
   if s.get('final') and action!='replace_source':raise ReviewError('此版本已锁定；更新源稿以开始新一轮')
   if action=='replace_source':
    p=self.validate(data['package']);s['history'].append({'at':now(),'package':s['package'],'decisions':s['decisions'],'final':s['final']});s.update(package=p,decisions={},drafts={},final=None)
   elif action in ('draft','decide','reset'):
    item=next((x for x in s['package'].get('items',[]) if x['id']==data['item_id']),None)
    if item is None:raise ReviewError('待审项不存在')
    key=item['id']
    if action=='draft':s['drafts'][key]=data['text'];s['decisions'].pop(key,None)
    elif action=='reset':s['decisions'].pop(key,None)
    else:
     choice=data['choice'];text=item['original'] if choice=='original' else data.get('text','') if choice=='custom' else next((o['text'] for o in item['options'] if o['id']==choice),None)
     if text is None or not isinstance(text,str):raise ReviewError('选择无效')
     s['decisions'][key]={'choice':choice,'text':text,'source_sha256':s['package']['source_sha256'],'at':now(),'actor':'local_ui_click'}
   elif action=='finalize':
    p=s['package'];ds=s['decisions'];items=p.get('items',[])
    self.validate(p)
    if not data.get('ack_full_text'):raise ReviewError('请先确认已审阅全文')
    if len(ds)!=len(items) or any(ds[x['id']]['source_sha256']!=p['source_sha256'] for x in items):raise ReviewError('仍有待确认项，不能定稿')
    if p['stage']=='literal_english':
     self.validate(p)
     parent=self.load(p['chinese_binding']['review_id'])
     if parent['final']['sha256']!=p['chinese_binding']['sha256']:raise ReviewError('中文版本已变化')
    result=p['source'];changes=[]
    for i in reversed(items):result=result[:i['start']]+ds[i['id']]['text']+result[i['end']:]
    for i in items:changes.append({'id':i['id'],'start':i['start'],'end':i['end'],'original':i['original'],**ds[i['id']]})
    alignment=copy.deepcopy(p.get('alignment',[]))
    if p['stage']=='literal_english':
     cursor=0
     for pair in alignment:
      end=cursor+len(pair['english']);part=pair['english']
      affected=[i for i in items if cursor<=i['start'] and i['end']<=end]
      for i in reversed(affected):part=part[:i['start']-cursor]+ds[i['id']]['text']+part[i['end']-cursor:]
      pair['english']=part;cursor=end
     if ''.join(x['english'] for x in alignment)!=result:raise ReviewError('修改跨越句子边界，请拆为逐句审阅项')
    s['final']={'text':result,'sha256':digest(result),'at':now(),'source_sha256':p['source_sha256'],'changes':changes}
    folder=self.root/'exports'/s['id']/digest(result);folder.mkdir(parents=True,exist_ok=True)
    ext={'markdown':'md','latex':'tex','text':'txt'}[p['format']]
    (folder/('original.'+ext)).write_bytes(p['source'].encode('utf-8'))
    (folder/('final.'+ext)).write_bytes(result.encode('utf-8'))
    s['final']['alignment']=alignment
    (folder/'receipt.json').write_text(json.dumps({'review_id':id,'stage':p['stage'],'source_sha256':p['source_sha256'],'final':s['final'],'chinese_binding':p.get('chinese_binding'),'alignment':alignment},ensure_ascii=False,indent=2),encoding='utf-8')
    s['final']['export_directory']=str(folder.resolve())
   else:raise ReviewError('操作不存在')
   s['revision']+=1;s['updated']=now();self.save(s);return s
