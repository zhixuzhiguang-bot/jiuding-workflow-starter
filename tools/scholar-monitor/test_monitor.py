import copy,json,tempfile,unittest
from pathlib import Path
import monitor as m
class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.s=m.Store(self.root/'state')
        self.legacy={'observation_baseline':{'citation_total':10,'paper_level_counts':{'A':5,'B':5}},'pending_report_delta':{'increase':7,'aliases':['KeepCase']},'already_reported_citing_paper_ids':['OLD']}
        self.base=self.root/'base.json';self.base.write_text(json.dumps(self.legacy))
    def tearDown(self):self.s.db.close();self.tmp.cleanup()
    def reader(self,out,base):
        before=json.loads(base.read_text())['observation_baseline']
        after={'citation_total':10,'papers':{'A':{'count':6},'B':{'count':4}},'has_more':False}
        return {'status':'success','observed_at':m.now(),'before':before,'after':after,'diff':m.reader.compare(before,after)}
    def test_equal_total_event_no_repeat_preserves_legacy(self):
        original=self.base.read_bytes();r=m.observe(self.s,self.base,self.reader)
        self.assertIsNotNone(r['event_id']);self.assertIsNone(m.observe(self.s,self.base,self.reader)['event_id'])
        self.assertEqual(self.s.get('checkpoint')['pending_report_delta'],self.legacy['pending_report_delta'])
        self.assertEqual(self.base.read_bytes(),original)
        self.assertEqual(self.s.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],1)
    def test_concurrent_baseline_blocks_before_commit(self):
        def reader(out,base):
            r=self.reader(out,base);self.base.write_text('{}');return r
        r=m.observe(self.s,self.base,reader)
        self.assertEqual(r['status'],'blocked');self.assertIsNone(self.s.get('checkpoint'))
        packets=[json.loads(r[0]) for r in self.s.db.execute('SELECT packet FROM events')]
        self.assertEqual([p['source_type'] for p in packets],['monitor_fault'])
    def test_started_persisted_before_reader(self):
        def reader(out,base):
            self.assertTrue((out/'STARTED.json').exists());return {'status':'blocked','error':'HTTP403'}
        self.assertEqual(m.observe(self.s,self.base,reader)['status'],'blocked')
        self.assertIsNone(self.s.get('checkpoint'))
    def test_legacy_analysis_changes_do_not_block(self):
        m.observe(self.s,self.base,self.reader)
        self.legacy['pending_report_delta']['aliases'].append('NewAlias')
        self.base.write_text(json.dumps(self.legacy))
        r=m.observe(self.s,self.base,self.reader)
        self.assertEqual(r['status'],'success')
        self.assertIn('NewAlias',self.s.get('checkpoint')['pending_report_delta']['aliases'])
        self.assertEqual(len(self.s.get('pending_events')),1)
    def test_analysis_callback_and_actual_input_hash(self):
        r=m.observe(self.s,self.base,self.reader);eid=r['event_id']
        packet=json.loads(self.s.db.execute('SELECT packet FROM events WHERE id=?',(eid,)).fetchone()[0])
        source=Path(r['evidence']).with_name('input.json')
        self.assertEqual(packet['checkpoint_before_hash'],m.hashlib.sha256(source.read_bytes()).hexdigest())
        callback=self.root/'analysis.json';callback.write_text(json.dumps({'event_id':eid,'analysis':{'aliases':['CaseAlias'],'usage':'unknown'}}))
        m.analysis_record(self.s,callback)
        self.assertEqual(self.s.get('pending_events')[eid]['analysis']['aliases'],['CaseAlias'])
if __name__=='__main__':unittest.main()
