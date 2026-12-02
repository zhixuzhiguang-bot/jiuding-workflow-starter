"""Independent small deterministic contract tests; no production access."""
import copy
import tempfile
import unittest
from pathlib import Path
from eta_engine import Calibration, simulate

def stage(seconds=10, complexity=1, group='v1:hpc:fit'):
    return dict(group=group,complexity=complexity,prior=dict(complexity=1,seconds=seconds,source='test benchmark'),factors=dict(fast=1,central=1,slow=1))

def task(tid,seconds=10,platform='hpc',cpu=4,memory=16,pool='p',dependencies=()):
    return dict(id=tid,pool=pool,state='queued',profiles={platform:[stage(seconds)]},requests={platform:dict(cpu=cpu,memory_mb=memory)},dependencies=list(dependencies))

def resources(cpu=4,memory=16,workers=(),reservations=()):
    return dict(platforms={'hpc':dict(cpu=cpu,memory_mb=memory)},workers=list(workers),reservations=list(reservations))

class EtaContract(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.cal=Calibration(Path(self.temp.name)/'events.sqlite');self.cal.ingest([])
    def tearDown(self):
        self.cal.db.close();self.temp.cleanup()
    def test_event_dedup_weight_and_conflict(self):
        e=dict(id='event1',group='v1:hpc:fit',complexity=3,seconds=18)
        self.assertEqual(self.cal.ingest([e,e]),1)
        self.assertEqual(self.cal.ingest([e]),0)
        self.assertEqual(self.cal.coefficient(stage(10)),(7,1))
        with self.assertRaises(ValueError):self.cal.ingest([dict(e,seconds=19)])
    def test_complexity_linear_and_initialization_once(self):
        t=task('a');t['profiles']['hpc']=[stage(100,1,'init'),stage(2,11,'compute')]
        self.assertEqual(self.cal.duration(t,'hpc','central')[0],122)
        t['profiles']['hpc'][1]['complexity']=22
        self.assertEqual(self.cal.duration(t,'hpc','central')[0],144)
    def test_slow_right_censored_nonnegative(self):
        t=task('a',10);t.update(state='running',elapsed_seconds=100)
        self.assertEqual(self.cal.duration(t,'hpc','central')[0],50)
        self.cal.ingest([dict(id='long',group='v1:hpc:fit',complexity=1,seconds=140)])
        self.assertEqual(self.cal.duration(t,'hpc','central')[0],40)
    def test_checkpoint_remaining_work(self):
        t=task('a',10);t.update(state='running',elapsed_seconds=100,checkpoint_bound=True)
        t['profiles']['hpc'][0]['remaining_complexity']=.2
        self.assertEqual(self.cal.duration(t,'hpc','central')[0],2)
    def test_actual_four_cpu_not_requested_one(self):
        result=simulate([task('a'),task('b')],resources(),self.cal)
        self.assertEqual(result['seconds'],20)
    def test_memory_limit(self):
        result=simulate([task('a'),task('b')],resources(cpu=8,memory=16),self.cal)
        self.assertEqual(result['seconds'],20)
    def test_persistent_allocation_above_qos_then_expiry(self):
        w=dict(id='w',platform='hpc',cpu=4,memory_mb=16,allowed_pools=['p'],persistent=True,expires_seconds=25)
        result=simulate([task('a'),task('b')],resources(cpu=1,memory=16,workers=[w]),self.cal)
        self.assertEqual(result['seconds'],20)
        result=simulate([task('a'),task('b'),task('c'),task('d')],resources(cpu=1,memory=16,workers=[w]),self.cal)
        self.assertIsNone(result['seconds']);self.assertEqual(len(result['unresolved']),1)
        self.assertEqual(result['walltime_crossings'],1)
    def test_external_allocation_blocks_new_then_release(self):
        r=dict(id='other',platform='hpc',cpu=4,memory_mb=16,expires_seconds=30)
        result=simulate([task('a')],resources(reservations=[r]),self.cal)
        self.assertEqual(result['seconds'],40)
    def test_dependencies_and_platform_adaptation(self):
        a=task('a',10,platform='local',cpu=1,memory=1)
        b=task('b',20,dependencies=['a']);c=task('c',5)
        r=resources();r['platforms']['local']=dict(cpu=1,memory_mb=1)
        result=simulate([a,b,c],r,self.cal)
        self.assertEqual(result['finish_by_id']['a'],10)
        self.assertEqual(result['finish_by_id']['b'],30)
        self.assertEqual(result['finish_by_id']['c'],5)
    def test_missing_benchmark_not_zero(self):
        t=task('a');del t['profiles']['hpc'][0]['prior']
        with self.assertRaises((KeyError,ValueError)):simulate([t],resources(),self.cal)
        t=task('a',0)
        with self.assertRaises(ValueError):simulate([t],resources(),self.cal)
    def test_existing_worker_must_fit_request(self):
        w=dict(id='small',platform='hpc',cpu=1,memory_mb=4,allowed_pools=['p'],persistent=True,expires_seconds=20)
        result=simulate([task('a')],resources(workers=[w]),self.cal)
        # Full new allocation fits only after small allocation exits.
        self.assertEqual(result['seconds'],30)
    def test_nonfinite_benchmark_rejected(self):
        for value in (float('nan'),float('inf')):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):self.cal.coefficient(stage(value))
    def test_pool_completion_releases_all_idle_allocations(self):
        workers=[dict(id='w'+str(i),platform='hpc',cpu=4,memory_mb=16,allowed_pools=['p'],persistent=True,expires_seconds=100) for i in range(2)]
        a=task('a',10);a.update(state='running',checkpoint_bound=True)
        workers[0]['task_id']='a'
        b=task('lal',5,pool='lal',dependencies=['a'])
        result=simulate([a,b],resources(cpu=4,memory=16,workers=workers),self.cal)
        self.assertEqual(result['finish_by_id']['a'],10)
        self.assertEqual(result['finish_by_id']['lal'],15)
    def test_crossing_walltime_does_not_release_busy_allocation(self):
        w=dict(id='w',platform='hpc',cpu=4,memory_mb=16,allowed_pools=['p'],persistent=True,expires_seconds=5,task_id='a')
        a=task('a',10);a.update(state='running',checkpoint_bound=True)
        b=task('lal',2,pool='lal')
        result=simulate([a,b],resources(workers=[w]),self.cal)
        self.assertEqual(result['walltime_crossings'],1)
        self.assertEqual(result['finish_by_id']['lal'],12)

if __name__=='__main__':unittest.main(verbosity=2)
