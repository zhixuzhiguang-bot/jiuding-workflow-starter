"""Standalone live HTTP observation and checkpoint diff. Canonical state is read-only."""
import argparse,datetime,hashlib,json,re,urllib.request,urllib.error,os
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlparse,parse_qs

PROFILE_ID=os.environ.get('SCHOLAR_PROFILE_ID','DemoProfile')
PROFILE='https://scholar.google.com/citations?user='+PROFILE_ID
BASELINE=Path(os.environ.get('SCHOLAR_BASELINE',str(Path(__file__).with_name('baseline.json'))))
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def digest(b):return hashlib.sha256(b).hexdigest()
def write(path,data):
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(path)
class Node:
    def __init__(self,tag='',attrs=()):self.tag=tag;self.a=dict(attrs);self.children=[]
    def text(self):return ''.join(x if isinstance(x,str) else x.text() for x in self.children)
    def find(self,tag=None,cls=None,id=None):
        out=[]
        for x in self.children:
            if isinstance(x,str):continue
            if (tag is None or tag==x.tag) and (cls is None or cls in x.a.get('class','').split()) and (id is None or id==x.a.get('id')):out.append(x)
            out.extend(x.find(tag,cls,id))
        return out
class Tree(HTMLParser):
    def __init__(self,text):
        super().__init__(convert_charrefs=True);self.root=Node();self.stack=[self.root];self.feed(text)
    def handle_starttag(self,tag,attrs):
        n=Node(tag,attrs);self.stack[-1].children.append(n)
        if tag not in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'):self.stack.append(n)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i].tag==tag:self.stack=self.stack[:i];break
    def handle_data(self,data):self.stack[-1].children.append(data)
def number(s):
    s=s.strip().replace(',','')
    if not s:return 0
    if not s.isdigit():raise ValueError('invalid citation integer: '+repr(s))
    return int(s)
def parse_profile(text):
    t=Tree(text).root
    if t.find(id='gs_captcha_ccl') or 'unusual traffic' in text.lower():raise ValueError('CAPTCHA/traffic block')
    canonical=t.find(tag='link')
    if not any(parse_qs(urlparse(x.a.get('href','')).query).get('user')==[PROFILE_ID] and x.a.get('rel')=='canonical' for x in canonical):raise ValueError('profile identity missing')
    stats=t.find(id='gsc_rsb_st');rows=t.find(cls='gsc_a_tr')
    if len(stats)!=1 or not rows:raise ValueError('profile statistics/rows missing')
    totals=stats[0].find(cls='gsc_rsb_std')
    if not totals:raise ValueError('total missing')
    papers={}
    for row in rows:
        titles=row.find(cls='gsc_a_at');counts=row.find(cls='gsc_a_ac')
        if len(titles)!=1 or len(counts)!=1:raise ValueError('incomplete article row')
        q=parse_qs(urlparse(titles[0].a.get('href','')).query);pid=q.get('citation_for_view',[None])[0]
        if not pid or not pid.startswith(PROFILE_ID+':') or pid in papers:raise ValueError('invalid/duplicate paper ID')
        href=counts[0].a.get('href','')
        papers[pid]={'title':titles[0].text(),'count':number(counts[0].text()),'cites_url':urljoin(PROFILE,href) if href else None}
    more=t.find(id='gsc_bpf_more')
    if not more:raise ValueError('pagination completeness control missing')
    return {'citation_total':number(totals[0].text()),'papers':papers,'has_more':'disabled' not in more[0].a}
def compare(before,after):
    old=before['paper_level_counts'];new={k:v['count'] for k,v in after['papers'].items()}
    missing=sorted(set(old)-set(new))
    if missing:raise ValueError('baseline papers missing; review required: '+','.join(missing))
    delta={k:new[k]-old.get(k,0) for k in new if new[k]!=old.get(k,0)}
    return {'total_delta':after['citation_total']-before['citation_total'],'paper_deltas':delta,'increases':{k:v for k,v in delta.items() if v>0},'decreases':{k:v for k,v in delta.items() if v<0},'new_profile_papers':sorted(set(new)-set(old))}
def fetch(url,out,label):
    if urlparse(url).hostname!='scholar.google.com':raise ValueError('unexpected HTTP host')
    r={'url':url,'started_at':now()}
    write(out/(label+'.json'),dict(r,status='started'))
    try:
        request=urllib.request.Request(url,headers={'User-Agent':'Python-urllib Scholar-monitor read-only','Cache-Control':'no-cache'})
        with urllib.request.urlopen(request,timeout=25) as response:
            body=response.read();r.update(status=response.status,final_url=response.url,charset=response.headers.get_content_charset() or 'utf-8')
    except urllib.error.HTTPError as e:
        body=e.read();r.update(status=e.code,error=str(e))
    except Exception as e:
        body=b'';r.update(error=type(e).__name__+': '+str(e))
    path=out/(label+'.html');path.write_bytes(body)
    r.update(finished_at=now(),sha256=digest(body),body_path=str(path),bytes=len(body));write(out/(label+'.json'),r)
    if r.get('status')!=200:raise RuntimeError(json.dumps(r))
    return body.decode(r['charset'],errors='strict'),r
def run(out,baseline=BASELINE,fixture=None):
    out.mkdir(parents=True,exist_ok=True)
    original=baseline.read_bytes();state=json.loads(original.decode('utf-8-sig'))
    write(out/'checkpoint.snapshot.json',state)
    receipt={'source_type':'scholar','source_id':PROFILE_ID,'started_at':now(),'checkpoint_before_hash':digest(original),'canonical_checkpoint_written':False,'model_calls':0,'notification_attempted':False}
    write(out/'OBSERVATION.json',dict(receipt,status='started'))
    try:
        if fixture:
            text=fixture.read_bytes().decode('iso-8859-1');evidence=[{'fixture':str(fixture),'live_this_run':False}]
        else:
            if PROFILE_ID=='DemoProfile':raise ValueError('Set SCHOLAR_PROFILE_ID before live collection')
            text,ev=fetch(PROFILE+'&hl=en&pagesize=100',out,'profile_0');evidence=[ev]
        obs=parse_profile(text);offset=100
        while obs['has_more']:
            if fixture:raise ValueError('fixture requires pagination')
            text,ev=fetch(PROFILE+f'&hl=en&pagesize=100&cstart={offset}',out,f'profile_{offset}');evidence.append(ev)
            page=parse_profile(text)
            if page['citation_total']!=obs['citation_total'] or set(page['papers']) & set(obs['papers']):raise ValueError('pagination unstable')
            obs['papers'].update(page['papers']);obs['has_more']=page['has_more'];offset+=100
        diff=compare(state['observation_baseline'],obs)
        receipt.update(status='success',observed_at=now(),before=state['observation_baseline'],after=obs,diff=diff,evidence=evidence,legacy_pending_increase=state.get('pending_report_delta',{}).get('increase'),legacy_candidate_count=len(state.get('pending_report_delta',{}).get('candidate_citing_paper_ids',[])))
        # Count events are not citing-paper identities. Preserve investigation as pending.
        if diff['increases'] or diff['total_delta']>0:
            event_key=json.dumps({'checkpoint':digest(original),'after':obs},sort_keys=True).encode()
            receipt['event_id']=digest(event_key)
            receipt['event_type']='citation_count_increase_needs_identification'
            receipt['candidate_list_urls']={k:obs['papers'][k]['cites_url'] for k in diff['increases']}
            receipt['new_candidates']=[];receipt['investigation_status']='pending_citing_list_read'
        elif diff['decreases'] or diff['total_delta']<0:receipt['event_type']='decrease_review_local'
        else:receipt['event_type']='unchanged'
    except Exception as e:receipt.update(status='blocked',error=type(e).__name__+': '+str(e))
    receipt['checkpoint_after_hash']=digest(baseline.read_bytes())
    if receipt['checkpoint_after_hash']!=receipt['checkpoint_before_hash']:
        receipt.update(concurrent_baseline_change=True,status='blocked',error='concurrent_baseline_change')
    write(out/'OBSERVATION.json',receipt);return receipt
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--baseline',type=Path,default=BASELINE);p.add_argument('--fixture',type=Path)
    a=p.parse_args();r=run(a.output,a.baseline,a.fixture)
    print(json.dumps(r,ensure_ascii=False));raise SystemExit(0 if r['status']=='success' else 2)
