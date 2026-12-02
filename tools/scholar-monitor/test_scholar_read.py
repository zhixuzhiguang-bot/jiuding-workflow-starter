import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import scholar_read as s

FIXTURE=Path(__file__).with_name('fixtures')/'profile.html'
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html=FIXTURE.read_bytes().decode('iso-8859-1')
        cls.parsed=s.parse_profile(cls.html)
        cls.baseline=json.loads((FIXTURE.parent/'baseline.json').read_text(encoding='utf-8-sig'))
    def test_live_evidence_complete(self):
        self.assertEqual(self.parsed['citation_total'],10)
        self.assertEqual(len(self.parsed['papers']),2)
        self.assertFalse(self.parsed['has_more'])
        self.assertEqual(s.compare(self.baseline['observation_baseline'],self.parsed)['paper_deltas'],{})
    def test_equal_total_opposite_paper_deltas(self):
        x=copy.deepcopy(self.parsed);ids=list(x['papers'])
        x['papers'][ids[0]]['count']+=1;x['papers'][ids[1]]['count']-=1
        d=s.compare(self.baseline['observation_baseline'],x)
        self.assertEqual(d['total_delta'],0);self.assertTrue(d['increases']);self.assertTrue(d['decreases'])
    def test_missing_paper_blocks(self):
        x=copy.deepcopy(self.parsed);x['papers'].pop(next(iter(x['papers'])))
        with self.assertRaises(ValueError):s.compare(self.baseline['observation_baseline'],x)
    def test_captcha_blocks(self):
        with self.assertRaises(ValueError):s.parse_profile('<html>unusual traffic</html>')
    def test_empty_wrong_profile_blocks(self):
        with self.assertRaises(ValueError):s.parse_profile('<html>login</html>')
        with self.assertRaises(ValueError):s.parse_profile(self.html.replace('DemoProfile','OtherProfile'))
    def test_checkpoint_and_pending_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base.json';base.write_text(json.dumps(self.baseline),encoding='utf-8');before=base.read_bytes()
            r=s.run(root/'out',base,FIXTURE)
            self.assertEqual(r['event_type'],'unchanged');self.assertFalse(r['notification_attempted'])
            self.assertEqual(base.read_bytes(),before)
            saved=json.loads((root/'out/checkpoint.snapshot.json').read_text(encoding='utf-8'))
            self.assertEqual(saved,self.baseline)
    def test_http_failure_preserves_state(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base.json';base.write_text(json.dumps(self.baseline),encoding='utf-8');before=base.read_bytes()
            with patch.object(s,'PROFILE_ID','ConfiguredProfile'), patch.object(s,'fetch',side_effect=RuntimeError('HTTP403')):r=s.run(root/'out',base)
            self.assertEqual(r['status'],'blocked');self.assertEqual(base.read_bytes(),before)
            self.assertFalse(r['notification_attempted'])

if __name__=='__main__':unittest.main()
