import datetime as dt,json,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import event_runtime as e
e.TARGET='00000000-0000-4000-8000-000000000001'
import graph_collect as g
import graph_auth as auth
class FakeGraph:
    def __init__(self):self.fail=False;self.calls=[];self.id='AbC'
    def get(self,url):
        self.calls.append(url)
        if '/messages/delta?' in url:
            return {'value':[{'id':self.id,'receivedDateTime':'2026-12-02T19:00:00Z'}],'@odata.nextLink':g.GRAPH+'/page2'}
        if url.endswith('/page2'):
            if self.fail:raise RuntimeError('injected HTTP503')
            return {'value':[],'@odata.deltaLink':g.GRAPH+'/delta2'}
        if url.endswith('/delta2'):return {'value':[],'@odata.deltaLink':g.GRAPH+'/delta2'}
        if '/me/messages/' in url:
            return {'id':self.id,'receivedDateTime':'2026-12-02T19:00:00Z','isDraft':False,'body':{'contentType':'text','content':'full body'},'hasAttachments':False,'subject':'new','internetMessageId':'<CaseID>'}
        raise AssertionError(url)
    def pages(self,url):yield {'value':[{'id':'AttachA','name':'inline.png','size':12,'isInline':True}]}
class RuntimeTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.s=e.Store(self.tmp.name)
    def tearDown(self):self.s.db.close();self.tmp.cleanup()
    def test_lock_single_instance(self):
        with e.lock(Path(self.tmp.name)/'l'):
            with self.assertRaises(RuntimeError):
                with e.lock(Path(self.tmp.name)/'l'):pass
    def test_event_replay_and_ack(self):
        with self.s.db:a=self.s.enqueue({'source_type':'test','n':1});b=self.s.enqueue({'source_type':'test','n':1})
        self.assertEqual(a,b);p,checksum=self.s.export(a);self.assertEqual(e.hashlib.sha256(p.read_bytes()).hexdigest(),checksum)
        ev=Path(self.tmp.name)/'ack';ev.write_text('done')
        self.assertEqual(self.s.ack(a,checksum,ev),self.s.ack(a,checksum,ev))
    def test_queue_warning_not_ack_no_duplicate(self):
        with self.s.db:self.s.enqueue({'n':1})
        calls=[]
        def fake(*args,**kw):calls.append(args);return subprocess.CompletedProcess(args,0,'Queued message XYZ','could not resume')
        r=self.s.dispatch('fake',fake);self.assertEqual(r[0]['status'],'queued')
        self.assertEqual(self.s.dispatch('fake',fake),[]);self.assertEqual(len(calls),1)
    def test_empty_dispatch_zero_process(self):
        self.assertEqual(self.s.dispatch('fake',lambda *a,**k:self.fail('empty wake')),[])
    def test_timeout_uncertain(self):
        with self.s.db:self.s.enqueue({'n':2})
        def fail(*a,**k):raise subprocess.TimeoutExpired('fake',45)
        self.assertEqual(self.s.dispatch('fake',fail)[0]['status'],'uncertain')
        self.assertEqual(self.s.dispatch('fake',fail),[])
    def test_dst_schedule_and_catchup(self):
        winter=dt.datetime(2026,12,2,17,0,tzinfo=dt.timezone.utc)
        summer=dt.datetime(2026,7,2,16,0,tzinfo=dt.timezone.utc)
        self.assertEqual(e.next_digest(winter),'2026-12-02T18:00:00+00:00')
        self.assertEqual(e.next_digest(summer),'2026-07-02T17:00:00+00:00')
        self.assertTrue(e.due_daily(winter,None));self.assertFalse(e.due_daily(winter,'2026-12-02'))
    def test_tiers_separate_sent_from_ack(self):
        e.classify(self.s,[{'item_id':'x','event_version':'1','tier':'critical'},{'item_id':'y','event_version':'1','tier':'non_urgent'}])
        ids=e.digest_events(self.s,dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=2));self.assertEqual(len(ids),1)
        self.assertEqual(e.digest_events(self.s),[])
        p,checksum=self.s.export(ids[0]);ev=Path(self.tmp.name)/'proof';ev.write_text('proof')
        self.s.ack(ids[0],checksum,ev)
        self.assertEqual(self.s.db.execute("SELECT status FROM classifications WHERE id='x'").fetchone()[0],'inflight')
        e.notification_sent(self.s,ids[0],ev)
        self.assertEqual(self.s.db.execute("SELECT status FROM classifications WHERE id='x'").fetchone()[0],'sent')
    def test_delta_failure_resume_and_atomic_commit(self):
        c={'client_id':'test','tenant_id':'test','account':'reader@example.org','baseline_utc':'2026-12-02T18:00:00Z'}
        fake=FakeGraph();fake.fail=True
        with patch.object(g,'folders',return_value=[{'id':'FolderA','path':'Inbox'}]):r=g.collect(self.s,c,fake)
        self.assertEqual(r['status'],'blocked');self.assertIsNone(self.s.get('delta_links'))
        self.assertEqual(self.s.get('mail_stage')['progress']['FolderA']['next'],g.GRAPH+'/page2')
        fake.fail=False;fake.calls=[]
        with patch.object(g,'folders',side_effect=AssertionError('must resume stage')):r=g.collect(self.s,c,fake)
        self.assertEqual(r['new_or_changed'],1);self.assertEqual(fake.calls,[g.GRAPH+'/page2'])
        self.assertEqual(self.s.get('delta_links')['FolderA'],g.GRAPH+'/delta2')
        with patch.object(g,'folders',return_value=[{'id':'FolderA','path':'Inbox'}]):r=g.collect(self.s,c,fake)
        self.assertIsNone(r['event_id']);self.assertEqual(r['new_or_changed'],0)
    def test_graph_host_guard(self):
        for url in ('https://evil.test/x','http://graph.microsoft.com/v1.0/x','https://graph.microsoft.com.evil/v1.0/x'):
            with self.assertRaises(ValueError):g.safe_graph_url(url)
    def test_config_missing_no_login(self):
        with self.assertRaisesRegex(ValueError,'client_id'):auth.config(Path(__file__).with_name('graph_config.example.json'))
    def test_transaction_rollback_no_orphan_event(self):
        try:
            with self.s.db:
                self.s.enqueue({'n':3});self.s.put('cursor',1);raise RuntimeError('crash')
        except RuntimeError:pass
        self.assertEqual(self.s.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],0);self.assertIsNone(self.s.get('cursor'))
    def test_failure_first_changed_recovered_only(self):
        with self.s.db:
            first=self.s.failure('mail','Graph HTTP 403 request_id=A')
            repeat=self.s.failure('mail','Graph HTTP 403 request_id=B')
            changed=self.s.failure('mail','Graph HTTP 401 request_id=C')
            self.s.recovered('mail');again=self.s.failure('mail','Graph HTTP 401 request_id=D')
        self.assertTrue(first);self.assertIsNone(repeat);self.assertTrue(changed);self.assertNotEqual(changed,again)
    def test_dispatch_cannot_overwrite_concurrent_ack(self):
        with self.s.db:eid=self.s.enqueue({'n':7})
        def fake(*a,**kw):
            other=e.Store(self.tmp.name);_,check=other.export(eid);proof=Path(self.tmp.name)/'receipt';proof.write_text('received');other.ack(eid,check,proof);other.db.close()
            return subprocess.CompletedProcess(a,0,'Queued message XYZ','')
        self.s.dispatch('fake',fake)
        self.assertEqual(self.s.db.execute('SELECT status FROM events WHERE id=?',(eid,)).fetchone()[0],'acknowledged')
    def test_wrapped_timeout_dns_dynamic_evidence_dedup(self):
        for cause in ('TimeoutError: timed out','URLError: <urlopen error [Errno 11001] getaddrinfo failed>'):
            with self.s.db:
                self.s.recovered('scholar')
                first=self.s.failure('scholar','RuntimeError: '+json.dumps({'started_at':'A','body_path':'runA/profile.html','error':cause}))
                repeat=self.s.failure('scholar','RuntimeError: '+json.dumps({'started_at':'B','body_path':'runB/profile.html','error':cause}))
            self.assertTrue(first);self.assertIsNone(repeat)
    def test_confirmed_notification_failure_retries_same_id(self):
        e.classify(self.s,[{'item_id':'x','event_version':'1','tier':'critical'}])
        eid=e.digest_events(self.s,dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=2))[0]
        _,check=self.s.export(eid);proof=Path(self.tmp.name)/'proof';proof.write_text('classified')
        self.s.ack(eid,check,proof)
        e.notification_failed(self.s,eid,'confirmed send failed')
        calls=[]
        def fake(*args,**kw):calls.append(args);return subprocess.CompletedProcess(args,0,'Queued message retry','')
        result=self.s.dispatch('fake',fake)
        self.assertEqual(result[0]['event_id'],eid);self.assertEqual(len(calls),1)
        self.assertEqual(self.s.db.execute('SELECT generation FROM events').fetchone()[0],1)
        self.assertEqual(e.digest_events(self.s),[])
        self.s.ack(eid,check,proof);e.notification_sent(self.s,eid,proof)
        self.assertEqual(self.s.db.execute('SELECT status FROM classifications').fetchone()[0],'sent')
        self.assertEqual(len(self.s.get('ack_history:'+eid)),1)
    def test_critical_current_turn_sent_no_extra_wake(self):
        e.classify(self.s,[{'item_id':'critical','event_version':'v1','tier':'critical','delivery_in_current_turn':True}])
        self.assertEqual(e.digest_events(self.s),[])
        proof=Path(self.tmp.name)/'sent';proof.write_text('real delivery evidence')
        e.item_sent(self.s,'critical','v1',proof)
        self.assertEqual(e.digest_events(self.s,dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=3)),[])
if __name__=='__main__':unittest.main()
