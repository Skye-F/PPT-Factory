"""Receiver CLI checks real extracted bytes; never install or invoke inspected payloads."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('verify_installation', ROOT / 'packaging/workbuddy/verify_installation.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class InstallationIntegrity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='test-installation-', dir=ROOT / 'projects')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.payload = {'SKILL.md': b'public entry', 'README.md': b'public instructions',
                        'factory/scripts/never_run.py': b'raise RuntimeError("must never execute")'}
        self.manifest = {'schema_version': 1, 'source_commit': 'a'*40, 'release_status': 'source_locked',
                         'files': {name: hashlib.sha256(data).hexdigest() for name, data in self.payload.items()}}
        self.package = self.base / 'package.zip'
        with ZipFile(self.package, 'w') as archive:
            for name, data in self.payload.items():
                archive.writestr(name, data)
            archive.writestr('MANIFEST.json', json.dumps(self.manifest))
        self.extracted = self.base / 'extracted'
        with ZipFile(self.package) as archive:
            archive.extractall(self.extracted)
        self.manifest_path = self.extracted / 'MANIFEST.json'
        self.pinned = hashlib.sha256(self.manifest_path.read_bytes()).hexdigest()

    def write_manifest(self):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding='utf-8')

    def test_cli_fresh_extraction_pinned_is_read_only(self):
        before = {p.relative_to(self.extracted).as_posix(): p.read_bytes() for p in self.extracted.rglob('*') if p.is_file()}
        run = subprocess.run([sys.executable, str(ROOT / 'packaging/workbuddy/verify_installation.py'),
                              '--package-root', str(self.extracted), '--expected-source', 'a'*40,
                              '--expected-manifest-sha256', self.pinned], capture_output=True, text=True, encoding='utf-8', timeout=15)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result['files_checked'], 3)
        self.assertEqual(result['trust_basis'], 'externally_pinned_manifest')
        self.assertEqual(result['workbuddy_ui'], 'not_verified')
        self.assertEqual(before, {p.relative_to(self.extracted).as_posix(): p.read_bytes() for p in self.extracted.rglob('*') if p.is_file()})

    def test_missing_and_damaged_files_report_both_without_repair(self):
        (self.extracted / 'SKILL.md').unlink()
        (self.extracted / 'README.md').write_bytes(b'changed')
        result = tool.inspect(self.extracted)
        self.assertEqual(result['status'], 'needs_attention')
        self.assertEqual({i['reason'] for i in result['issues']}, {'missing', 'sha256_mismatch'})
        self.assertFalse((self.extracted / 'SKILL.md').exists())

    def test_wrong_source_and_manifest_are_separate(self):
        result = tool.inspect(self.extracted, 'b'*40, '0'*64)
        self.assertEqual({i['stage'] for i in result['issues']}, {'version', 'manifest'})

    def test_unpinned_integrity_does_not_authenticate_origin(self):
        result = tool.inspect(self.extracted)
        self.assertEqual(result['trust_basis'], 'integrity_only_not_origin_authentication')
        self.assertEqual(result['environment'], 'not_checked')

    def test_local_projects_and_extra_files_not_read_or_exported(self):
        private = self.extracted / 'factory/projects/private'
        private.mkdir(parents=True)
        (private / 'data.txt').write_text('PRIVATE_TEST_MARKER', encoding='utf-8')
        result = tool.inspect(self.extracted)
        self.assertEqual(result['files_checked'], 3)
        self.assertNotIn('PRIVATE_TEST_MARKER', json.dumps(result))
        self.assertIn('unlisted_local_files_not_inspected', result['scope'])

    def test_traversal_and_private_manifest_entries_refuse(self):
        for name in ('../outside', 'factory/../outside', 'factory/config/runtime-paths.json', 'factory/projects/private.txt', 'factory//scripts/probe.py', 'factory/scripts\\outside', 'C:/outside'):
            with self.subTest(name=name):
                original = dict(self.manifest['files'])
                self.manifest['files'][name] = 'a'*64
                self.write_manifest()
                with self.assertRaises(ValueError):
                    tool.inspect(self.extracted)
                self.manifest['files'] = original

    def test_ambiguous_windows_names_and_duplicate_json_rejected(self):
        self.manifest['files']['skill.md'] = 'a'*64
        self.write_manifest()
        with self.assertRaises(ValueError):
            tool.inspect(self.extracted)
        self.manifest_path.write_text('{"schema_version":1,"schema_version":1}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            tool.inspect(self.extracted)

    def test_invalid_pin_and_wrong_directory_refuse(self):
        with self.assertRaises(ValueError):
            tool.inspect(self.extracted, 'short')
        with self.assertRaises(FileNotFoundError):
            tool.inspect(self.extracted / 'factory')

    def test_missing_cli_returns_actionable_exit_two(self):
        (self.extracted / 'README.md').unlink()
        run = subprocess.run([sys.executable, str(ROOT / 'packaging/workbuddy/verify_installation.py'), '--package-root', str(self.extracted)], capture_output=True, text=True, encoding='utf-8', timeout=15)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)['issues'][0]['path'], 'README.md')


if __name__ == '__main__':
    unittest.main()
