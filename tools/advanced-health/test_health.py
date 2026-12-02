import unittest
from slurm_health import command
class Health(unittest.TestCase):
 def test_readonly_commands_and_id_validation(self):
  s=command(['123','123_4']);self.assertIn('sacct --jobs=123,123_4',s);self.assertIn('squeue --me',s)
  for bad in ['1;id','--all','x']:
   with self.assertRaises(ValueError):command([bad])
if __name__=='__main__':unittest.main()
