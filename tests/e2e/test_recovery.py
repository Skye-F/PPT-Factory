"""Independent CLI restoration and damage/failure checks; no render or host simulation claim."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/workflow'))
from state import TaskStore
import recovery


class RecoveryJourney(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='test-recovery-', dir=ROOT / 'projects')
        self.addCleanup(self.temp.cleanup)
        self.store = TaskStore(Path(self.temp.name))
        self.state = self.store.create('sample', '公开恢复工程夹具', '工程验证')
        self.directory = self.store.directory('sample')

    def mutate(self, action, data):
        self.state = self.store.mutate('sample', self.state['revision'], action, data)

    def output(self, name, content):
        path = self.directory / name
        path.write_bytes(content)
        return {'path': name, 'sha256': hashlib.sha256(content).hexdigest()}

    def complete(self):
        for name in ('content', 'design', 'preview'):
            data = {'candidate_sha256': 'b'*64} if name == 'preview' else {}
            self.mutate('confirm', {'section': name, 'data': data, 'evidence': '合成工程夹具，不代表业务批准'})
        for run_id, gate, output in [('generate', 'execution', self.output('content/final.txt', b'final')),
                                      ('qa', 'qa', self.output('qa/report.json', b'{"synthetic":true}'))]:
            self.mutate('record-run', {'run_id': run_id, 'capability': 'synthetic:' + gate,
                        'status': 'passed', 'input_hash': 'a' * 64, 'outputs': [output], 'gate': gate})
        self.mutate('advance', {'stage': 'delivery'})

    def check(self):
        return recovery.inspect(self.store.workspace, 'sample')

    def test_cli_complete_new_process_is_read_only(self):
        self.complete()
        before = {p.relative_to(self.directory).as_posix(): p.read_bytes() for p in self.directory.rglob('*') if p.is_file()}
        run = subprocess.run([sys.executable, str(ROOT / 'scripts/workflow/recovery.py'), '--workspace', str(self.store.workspace),
                              '--task-id', 'sample', '--expected-revision', str(self.state['revision'])],
                             capture_output=True, text=True, encoding='utf-8', timeout=20)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result['registered_outputs_checked'], 2)
        self.assertEqual(result['task_status'], 'complete')
        self.assertEqual(result['changes'], [])
        self.assertNotIn('goal', result)
        self.assertEqual(before, {p.relative_to(self.directory).as_posix(): p.read_bytes() for p in self.directory.rglob('*') if p.is_file()})

    def test_damaged_final_and_missing_qa_need_attention(self):
        self.complete()
        (self.directory / 'content/final.txt').write_bytes(b'damaged')
        (self.directory / 'qa/report.json').unlink()
        result = self.check()
        self.assertEqual(result['status'], 'needs_attention')
        self.assertEqual(len([i for i in result['issues'] if i['stage'] == 'outputs']), 2)
        self.assertEqual(self.store.read('sample')['status'], 'complete')

    def test_failed_run_retained_and_cli_reports_exit_two(self):
        self.mutate('record-run', {'run_id': 'failed', 'capability': 'synthetic', 'status': 'failed',
                     'input_hash': 'a' * 64, 'outputs': [], 'error': '公开失败夹具'})
        run = subprocess.run([sys.executable, str(ROOT / 'scripts/workflow/recovery.py'), '--workspace', str(self.store.workspace), '--task-id', 'sample'], capture_output=True, text=True, encoding='utf-8', timeout=20)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)['issues'][0]['stage'], 'runs')
        self.assertEqual(self.store.read('sample')['runs']['failed']['attempt'], 1)

    def test_changed_material_and_stale_revision(self):
        (self.directory / 'inputs/data.txt').write_text('original', encoding='utf-8')
        self.mutate('materials', {'files': [{'id': 'data', 'path': 'inputs/data.txt', 'provenance': '原创夹具', 'usage': '诊断'}], 'claims': [], 'gaps': []})
        (self.directory / 'inputs/data.txt').write_text('changed', encoding='utf-8')
        result = recovery.inspect(self.store.workspace, 'sample', 999)
        self.assertEqual({i['stage'] for i in result['issues']}, {'materials', 'revision'})

    def test_historical_context_output_is_not_current(self):
        self.complete()
        (self.directory / 'content/final.txt').write_bytes(b'old changed')
        self.mutate('update', {'goal': '新的工程目标'})
        result = self.check()
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['registered_outputs_checked'], 0)
        self.assertEqual(result['task_status'], 'draft')

    def test_complete_without_current_qa_is_not_verified(self):
        self.complete()
        path = self.directory / 'state.json'
        state = self.store.read('sample')
        del state['runs']['qa']
        path.write_text(json.dumps(state), encoding='utf-8')
        self.assertIn('delivery', [i['stage'] for i in self.check()['issues']])

    def test_concurrent_state_change_is_detected_without_lock_or_write(self):
        original = self.store.read
        def changed_read(task_id):
            result = original(task_id)
            path = self.directory / 'state.json'
            path.write_bytes(path.read_bytes() + b' ')
            return result
        with patch.object(TaskStore, 'read', side_effect=changed_read):
            result = self.check()
        self.assertIn('concurrency', [i['stage'] for i in result['issues']])

    def test_invalid_task_id_and_missing_state_refuse(self):
        with self.assertRaises(ValueError):
            recovery.inspect(self.store.workspace, '../outside')
        with self.assertRaises(FileNotFoundError):
            recovery.inspect(self.store.workspace, 'missing')

    def test_fake_approved_manifest_cannot_pass(self):
        self.mutate('plan', {'workflow': 'quick', 'output': 'both'})
        for name in ('content', 'design'):
            self.mutate('confirm', {'section': name, 'data': {'engine': 'operations-metrics-joint'}, 'evidence': '工程夹具'})
        entry = self.output('preview/fake.json', b'{}')
        self.mutate('confirm', {'section': 'preview', 'data': {'manifest_path': entry['path'], 'manifest_sha256': entry['sha256'], 'candidate_sha256': 'a'*64}, 'evidence': '工程夹具'})
        self.assertEqual(self.check()['approved_bundle']['status'], 'needs_attention')

    def test_completed_delivery_code_drift_warns_without_losing_saved_delivery(self):
        self.complete()
        # Deterministic decision regression; actual gate/file checks are separately exercised.
        with patch('html_delivery.enabled', return_value=True), \
             patch('html_delivery.manifest', return_value={'run_id': 'saved', 'input_hash': '0'*64}), \
             patch('html_delivery.delivered', return_value={}), \
             patch('html_reports.adapter.compose', return_value=(None, None, None, None, {'new': 'code'})):
            result = self.check()
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['approved_bundle']['fixed_delivery'], 'verified')
        self.assertEqual(result['approved_bundle']['generation_from_existing_prepare'], 'requires_new_prepare')
        self.assertEqual(result['warnings'][0]['stage'], 'prepare')
        self.assertEqual(result['issues'], [])

    def test_unfinished_preview_code_drift_blocks_continuation(self):
        self.mutate('confirm', {'section': 'preview', 'data': {'candidate_sha256': 'b'*64}, 'evidence': '工程夹具'})
        with patch('html_delivery.enabled', return_value=True), \
             patch('html_delivery.manifest', return_value={'run_id': 'saved', 'input_hash': '0'*64}), \
             patch('html_reports.adapter.compose', return_value=(None, None, None, None, {'new': 'code'})):
            result = self.check()
        self.assertEqual(result['status'], 'needs_attention')
        self.assertEqual(result['issues'][0]['stage'], 'prepare')
        self.assertEqual(result['warnings'], [])


if __name__ == '__main__':
    unittest.main()
