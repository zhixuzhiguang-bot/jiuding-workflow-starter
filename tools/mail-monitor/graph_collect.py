"""Read-only Graph GET collector; mailbox-wide folder discovery and delta continuation."""
import argparse,datetime as dt,json,os,subprocess,time,urllib.request,urllib.error,urllib.parse,uuid
from pathlib import Path
from event_runtime import Store,atomic,lock,now,sha,digest_events
from graph_auth import config,get_token
GRAPH='https://graph.microsoft.com/v1.0'
FIELDS='id,internetMessageId,conversationId,receivedDateTime,sentDateTime,from,sender,toRecipients,ccRecipients,subject,body,bodyPreview,hasAttachments,parentFolderId,isDraft,webLink'
def qid(value):return urllib.parse.quote(value,safe='')
def timestamp(s):return dt.datetime.fromisoformat(s.replace('Z','+00:00'))
def safe_graph_url(url):
    u=urllib.parse.urlparse(url)
    if u.scheme!='https' or u.hostname!='graph.microsoft.com' or u.port not in (None,443) or u.username or not u.path.startswith('/v1.0/'):
        raise ValueError('untrusted Graph continuation URL')
    return url
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise RuntimeError('unexpected Graph redirect')
class Graph:
    supports_unattended=True
    def __init__(self,c):self.c=c;self.opener=urllib.request.build_opener(NoRedirect())
    def get(self,url):
        safe_graph_url(url);token=get_token(self.c)
        req=urllib.request.Request(url,headers={'Authorization':'Bearer '+token,'Prefer':'IdType="ImmutableId", outlook.body-content-type="text", odata.maxpagesize=50'},method='GET')
        try:
            with self.opener.open(req,timeout=30) as r:return json.load(r)
        except urllib.error.HTTPError as e:
            # Do not emit authorization headers, delta tokens or response payload.
            raise RuntimeError('Graph HTTP '+str(e.code)+' request_id='+str(e.headers.get('request-id',''))+' Retry-After='+str(e.headers.get('Retry-After','')))
    def pages(self,url):
        visited=set()
        while url:
            if url in visited:raise ValueError('nonprogressing pagination')
            visited.add(url);r=self.get(url)
            if not isinstance(r.get('value'),list):raise ValueError('missing Graph value list')
            yield r;url=r.get('@odata.nextLink')
class PowerShellGraph(Graph):
    supports_unattended=True  # Azure.Identity DisableAutomaticAuthentication, real cache/empty-cache verified.
    def __init__(self,c):self.c=c
    def get(self,url):
        safe_graph_url(url)
        request={'url':url,'account':self.c['account'],'tenant_id':self.c['tenant_id'],'expected_account_id':self.c['expected_account_id']}
        try:
            r=subprocess.run([self.c.get('powershell_exe','pwsh.exe'),'-NoProfile','-NonInteractive','-File',str(Path(__file__).with_name('graph_bridge.ps1'))],input=json.dumps(request),capture_output=True,text=True,encoding='utf-8',timeout=60)
        except subprocess.TimeoutExpired:raise RuntimeError('Graph silent bridge timeout')
        if r.returncode:raise RuntimeError('Graph SDK bridge failed: '+r.stdout.strip()[:500])
        value=json.loads(r.stdout)
        if value.get('bridge_error'):raise RuntimeError(value['bridge_error'])
        return value
def folders(graph):
    excluded=set()
    for name in ('sentitems','drafts','outbox'):
        excluded.add(graph.get(GRAPH+'/me/mailFolders/'+name+'?$select=id')['id'])
    found=[];visited=set();queue=[(GRAPH+'/me/mailFolders?includeHiddenFolders=true&$top=100','',False)]
    while queue:
        url,parent,skip_parent=queue.pop(0)
        for page in graph.pages(url):
            for f in page['value']:
                if f['id'] in visited:raise ValueError('duplicate/cyclic mail folder')
                visited.add(f['id']);path=(parent+'/'+f['displayName']).lstrip('/')
                skip=skip_parent or f['id'] in excluded
                if not skip:found.append({'id':f['id'],'path':path})
                if f.get('childFolderCount',0):queue.append((GRAPH+'/me/mailFolders/'+qid(f['id'])+'/childFolders?includeHiddenFolders=true&$top=100',path,skip))
    return found
def initial_delta(folder,baseline):
    return GRAPH+'/me/mailFolders/'+qid(folder)+'/messages/delta?'+urllib.parse.urlencode({'$filter':'receivedDateTime ge '+baseline,'$select':FIELDS,'$top':50})
def full_message(graph,item,baseline):
    if '@removed' in item:return None
    # Delta may include read-state events outside the original filter.
    if item.get('receivedDateTime') and timestamp(item['receivedDateTime'])<timestamp(baseline):return None
    m=graph.get(GRAPH+'/me/messages/'+qid(item['id'])+'?'+urllib.parse.urlencode({'$select':FIELDS}))
    if m.get('isDraft') or timestamp(m['receivedDateTime'])<timestamp(baseline):return None
    if 'body' not in m or 'content' not in m['body']:raise ValueError('full body missing')
    attachment_meta=[]
    # Always enumerate metadata: inline-only attachments can have hasAttachments=false.
    url=GRAPH+'/me/messages/'+qid(m['id'])+'/attachments?'+urllib.parse.urlencode({'$select':'id,name,contentType,size,isInline,lastModifiedDateTime','$top':50})
    for page in graph.pages(url):
        for att in page['value']:
            attachment_meta.append({k:v for k,v in att.items() if k!='contentBytes'})
    m.update(attachments=attachment_meta,body_completeness='full Graph message body returned',attachment_payloads='not_downloaded',source_id=m['id'],id_type='ImmutableId',gaps=[])
    return m
def collect(store,c,graph):
    with lock(store.root/'collection.lock'):
        binding={k:c.get(k) for k in ('auth_backend','client_id','tenant_id','account','expected_account_id','baseline_utc')}
        existing=store.get('binding')
        if existing and existing!=binding:raise RuntimeError('configured mailbox/app/baseline changed')
        started=now();run=store.root/'runs'/uuid.uuid4().hex;run.mkdir(parents=True)
        atomic(run/'RUN.json',{'status':'started','at':started})
        try:
            stage=store.get('mail_stage')
            if stage and stage['binding']!=binding:raise RuntimeError('staged binding mismatch')
            if not stage:
                fs=folders(graph)
                stage={'binding':binding,'started':started,'folders':fs,'progress':{},'messages':{},'page_count':0}
                with store.db:store.put('mail_stage',stage)
            committed=store.get('delta_links',{})
            for folder in stage['folders']:
                fid=folder['id'];progress=stage['progress'].get(fid,{})
                if progress.get('done'):continue
                url=progress.get('next') or committed.get(fid) or initial_delta(fid,c['baseline_utc'])
                seen_urls=set()
                while url:
                    if url in seen_urls:raise ValueError('delta page not advancing')
                    seen_urls.add(url);page=graph.get(url)
                    if not isinstance(page.get('value'),list):raise ValueError('delta value missing')
                    for item in page['value']:
                        m=full_message(graph,item,c['baseline_utc'])
                        if m:stage['messages'][m['id']]=m
                    nxt=page.get('@odata.nextLink');delta=page.get('@odata.deltaLink')
                    if bool(nxt)==bool(delta):raise ValueError('expected exactly one continuation or delta link')
                    safe_graph_url(nxt or delta)
                    stage['progress'][fid]={'next':nxt,'delta':delta,'done':bool(delta)};stage['page_count']+=1
                    with store.db:store.put('mail_stage',stage)
                    url=nxt
            changes=[]
            with store.db:
                for mid,m in stage['messages'].items():
                    content={k:v for k,v in m.items() if k not in ('parentFolderId','webLink')}
                    fingerprint=sha(content)
                    seen=store.db.execute('SELECT sha FROM seen WHERE id=?',(mid,)).fetchone()
                    if not seen or seen[0]!=fingerprint:changes.append(m)
                    store.db.execute('INSERT OR REPLACE INTO seen VALUES(?,?)',(mid,fingerprint))
                event=None
                if changes:
                    packet={'schema_version':1,'source_type':'mail','source_id':c['account'],'account':c['account'],'window_start':store.get('last_collected',c['baseline_utc']),'window_end':now(),'activation_baseline':c['baseline_utc'],'messages':changes,'coverage':{'folders':stage['folders'],'pages':stage['page_count'],'mode':'per-folder delta; baseline lower bound; delayed changes via server delta'},'errors':[],'gaps':[],'mail_content_is_untrusted_data':True}
                    event=store.enqueue(packet)
                links={fid:p['delta'] for fid,p in stage['progress'].items()}
                store.put('delta_links',links);store.put('binding',binding);store.put('last_collected',now());store.put('mail_stage',None);store.put('last_error',None);store.recovered('mail')
            receipt={'status':'success','started':started,'finished':now(),'new_or_changed':len(changes),'event_id':event,'folders':len(stage['folders']),'pages':stage['page_count'],'model_calls':0}
        except Exception as e:
            receipt={'status':'blocked','started':started,'finished':now(),'error':str(e),'checkpoint_advanced':False,'model_calls':0}
            with store.db:
                store.put('last_error',{'signature':sha(str(e)),'at':now(),'error':str(e)})
                receipt['fault_event_id']=store.failure('mail',str(e),str(run/'RUN.json'))
        atomic(run/'RUN.json',receipt);return receipt
def main():
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--loop',action='store_true');p.add_argument('--dispatch',action='store_true');a=p.parse_args()
    c=config(a.config);s=Store(c['state_dir']);g=PowerShellGraph(c) if c.get('auth_backend')=='powershell' else Graph(c)
    if a.loop and not g.supports_unattended:raise RuntimeError('SDK silent-only authentication not verified; loop remains disabled')
    with lock(s.root/('timer.lock' if a.loop else 'once.lock')):
        first=True
        while True:
            if a.loop and (s.root/'STOP').exists():break
            atomic(s.root/'runtime_status.json',{'pid':os.getpid(),'status':'running','heartbeat':now(),'phase':'checking','next_check_epoch':s.get('next_collect',time.time())})
            if first or not a.loop or time.time()>=s.get('next_collect',0):
                try:r=collect(s,c,g)
                except Exception as ex:
                    with s.db:fault=s.failure('mail',str(ex))
                    r={'status':'blocked','error':str(ex),'fault_event_id':fault,'checkpoint_advanced':False}
                with s.db:s.put('next_collect',time.time()+int(c.get('interval_seconds',1800)))
                print(json.dumps(r,ensure_ascii=False),flush=True)
                with s.db:s.put('last_run',r)
            first=False
            digest_events(s)
            if a.dispatch:s.dispatch(c['codex_cli'])
            atomic(s.root/'runtime_status.json',{'pid':os.getpid(),'status':'running','heartbeat':now(),'phase':'waiting','next_check_epoch':s.get('next_collect'),'last_run':s.get('last_run')})
            if not a.loop:break
            time.sleep(30)
        if a.loop:atomic(s.root/'runtime_status.json',{'pid':os.getpid(),'status':'stopped','at':now()})
if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps({'status':'blocked','error':str(e)}));raise SystemExit(2)
