import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).absolute().parents[1] / 'scripts/workflow.py'
spec = importlib.util.spec_from_file_location('workflow', SCRIPT)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.src = self.base / 'bundle'
        self.target = self.base / 'workspace'
        self.put('templates/workspace/AGENTS.md', '[Start](docs/START_HERE.md)\n')
        self.put('docs/START_HERE.md', '# Start\n')
        self.put('skills/example/SKILL.md', '---\nname: example\ndescription: Example workflow\n---\nRead instructions.\n')

    def put(self, name, text):
        p = self.src / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')
        return p

    def test_dry_run_writes_nothing(self):
        before = sorted(str(p) for p in self.base.rglob('*'))
        result = w.initialize(self.src, self.target, True)
        self.assertEqual(result['status'], 'planned')
        self.assertEqual(before, sorted(str(p) for p in self.base.rglob('*')))
        self.assertFalse(self.target.exists())

    def test_init_doctor_and_preserve_bytes(self):
        w.initialize(self.src, self.target)
        self.assertEqual((self.target / 'AGENTS.md').read_bytes(), (self.src / 'templates/workspace/AGENTS.md').read_bytes())
        result = w.doctor(self.target)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['skills'], 1)
        self.assertTrue(result['warnings'])
        self.assertEqual(json.loads((self.target/'local/task_registry.json').read_text())['roles'], {})

    def test_tools_and_shared_protocol_docs_installed(self):
        self.put('tools/demo/app.py', 'print("demo")\n')
        self.put('skills/PROTOCOL_INDEX.md', '# Protocol index\n')
        w.initialize(self.src, self.target)
        self.assertEqual((self.target/'tools/demo/app.py').read_bytes(), (self.src/'tools/demo/app.py').read_bytes())
        self.assertTrue((self.target/'.agents/skills/PROTOCOL_INDEX.md').exists())
        self.assertEqual(w.doctor(self.target)['status'], 'ok')

    def test_existing_target_not_overwritten(self):
        self.target.mkdir()
        sentinel = self.target / 'keep.txt'
        sentinel.write_text('unchanged')
        with self.assertRaises(w.SafetyError):
            w.initialize(self.src, self.target)
        self.assertEqual(sentinel.read_text(), 'unchanged')
        self.assertEqual(len(list(self.target.iterdir())), 1)

    def test_existing_file_target_and_missing_parent(self):
        self.target.write_text('keep')
        with self.assertRaises(w.SafetyError):
            w.initialize(self.src, self.target)
        with self.assertRaises(w.SafetyError):
            w.initialize(self.src, self.base/'missing'/'new')

    def test_traversal_and_nonportable_names(self):
        for name in ['../escape', '/absolute', 'C:/escape', 'dir\\escape', 'NUL.txt', 'dir/trailing.']:
            with self.subTest(name=name), self.assertRaises(w.SafetyError):
                w.safe_relative(name)
        with self.assertRaises(w.SafetyError):
            w.initialize(self.src, self.base/'..'/'escape', True)

    def test_source_collision(self):
        self.put('templates/workspace/docs/START_HERE.md', 'collision')
        with self.assertRaises(w.SafetyError):
            w.initialize(self.src, self.target)
        self.assertFalse(self.target.exists())

    def test_git_metadata_rejected(self):
        self.put('templates/workspace/.git/config', 'untrusted metadata')
        with self.assertRaises(w.SafetyError):
            w.initialize(self.src, self.target)
        self.assertFalse(self.target.exists())

    def test_prefix_collision(self):
        self.put('templates/workspace/docs', 'not a directory')
        with self.assertRaises(w.SafetyError):
            w.plan(self.src)

    def test_source_link_rejected(self):
        outside = self.base/'outside'
        outside.write_text('private')
        link = self.src/'docs'/'linked'
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest('OS does not permit symlink creation')
        with self.assertRaises(w.SafetyError):
            w.initialize(self.src, self.target)
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows junction test')
    def test_junction_source_and_target_parent_rejected(self):
        outside = self.base/'outside'
        outside.mkdir()
        junction = self.base/'junction'
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(junction), str(outside)], check=True, capture_output=True)
        # Explicitly remove only the junction entry, never its target.
        self.addCleanup(lambda: os.rmdir(junction) if junction.exists() else None)
        with self.assertRaises(w.SafetyError):
            w.initialize(self.src, junction/'new')
        with self.assertRaises(w.SafetyError):
            list(w.files(junction))
        self.assertFalse((outside/'new').exists())

    def test_doctor_detects_broken_state(self):
        w.initialize(self.src, self.target)
        (self.target/'local/task_registry.json').write_text('{broken')
        (self.target/'.gitignore').write_text('/local/\n!local/config.json\n')
        (self.target/'docs/START_HERE.md').unlink()
        result = w.doctor(self.target)
        self.assertEqual(result['status'], 'error')
        self.assertGreaterEqual(len(result['errors']), 3)

    def test_scan_redacts_and_finds_private_content(self):
        token = 'sk-' + 'x'*30
        mail = 'person' + '@' + 'private.test'
        self.put('leak.txt', token+'\n'+mail+'\n'+'C:'+chr(92)+'Users'+chr(92)+'someone'+chr(92)+'private\n')
        self.put('local/notes.md', 'private notes')
        result = w.scan(self.src)
        serialized = json.dumps(result)
        self.assertNotIn(token, serialized)
        self.assertNotIn(mail, serialized)
        self.assertTrue({'credential-like','email','machine-home-path','private-local-directory'} <= {f['rule'] for f in result['findings']})

    def test_scan_binary_and_size_fail_closed(self):
        self.put('binary.dat', '\x00')
        self.put('large.txt', 'a'*(w.MAX_BYTES+1))
        rules = {f['rule'] for f in w.scan(self.src)['findings']}
        self.assertIn('binary-or-non-utf8-unscanned',rules)
        self.assertIn('oversized-unscanned',rules)

    def test_clean_fixture_scan_and_git_exclusion(self):
        self.put('.git/config', 'not audited')
        result = w.scan(self.src)
        self.assertEqual(result['status'], 'no_findings')
        self.assertEqual(len(result['excluded']), 1)

    def test_documented_child_target_cli(self):
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), 'init', 'my-assistant', '--source', str(self.src)], cwd=self.base, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue((self.base/'my-assistant/AGENTS.md').is_file())
        self.assertEqual(w.doctor(self.base/'my-assistant')['status'], 'ok')

    def test_cli_exit_codes_and_json(self):
        def call(*args):
            p = subprocess.run([sys.executable,'-B',str(SCRIPT),*map(str,args)],capture_output=True,text=True)
            return p.returncode, json.loads(p.stdout)
        code, obj = call('init',self.target,'--source',self.src,'--dry-run')
        self.assertEqual(code,0)
        self.assertFalse(self.target.exists())
        code, obj = call('doctor',self.target)
        self.assertEqual(code,2)
        self.put('.env','placeholder')
        code, obj = call('scan',self.src)
        self.assertEqual(code,1)

if __name__ == '__main__':
    unittest.main()
