import tempfile,unittest
from pathlib import Path
from archive import create
from restore import restore

class ArchiveTests(unittest.TestCase):
    def test_roundtrip_and_collision_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);src=p/'source';src.mkdir();original=src/'sample.bin';original.write_bytes(bytes(range(256))*31)
            result=create(src,p/'archive');self.assertEqual(result['files'],1)
            out=p/'restored.bin';restore(p/'archive',str(original.resolve()),out)
            self.assertEqual(out.read_bytes(),original.read_bytes())
            with self.assertRaises(FileExistsError):restore(p/'archive',str(original.resolve()),out)
            chunk=p/'archive/chunks/chunk000001.tar.gz'
            with chunk.open('ab') as f:f.write(b'corruption')
            with self.assertRaises(ValueError):restore(p/'archive',str(original.resolve()),p/'bad')
            self.assertFalse((p/'bad').exists())
    def test_reject_archive_inside_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):create(tmp,Path(tmp)/'archive')

if __name__=='__main__':unittest.main(verbosity=2)
