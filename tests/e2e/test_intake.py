"""Exercise 2.0 task planning and material provenance across real CLI processes."""

import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'tests/e2e/output' / ('intake-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))


class IntakeJourney(unittest.TestCase):
    def command(self, task, action, *, args=(), payload=None, revision=None, success=True):
        cmd = [sys.executable, str(ROOT/'scripts/workflow/state.py'), '--workspace', str(OUTPUT/'tasks'),
               action, '--task-id', task, *args]
        if payload is not None:
            path = OUTPUT/f'{task}-{action}-{revision}.json'
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
            cmd += ['--expected-revision', str(revision), '--data', str(path)]
        result = subprocess.run(cmd, capture_output=True, encoding='utf-8', timeout=20)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def create(self, task, mode='create'):
        return self.command(task, 'create', args=('--goal', '公开运营简报', '--audience', '运营团队', '--mode', mode))['task']

    def mutate(self, state, action, payload, *, success=True):
        result = self.command(state['task_id'], action, payload=payload, revision=state['revision'], success=success)
        return result['task'] if success else result

    def directory(self, state):
        return OUTPUT/'tasks'/state['task_id']

    def test_five_modes_survive_independent_cli_resume(self):
        for mode, workflow, output, route in [
            ('create', 'quick', 'pptx', 'content_review'), ('create', 'coauthor', 'both', 'coauthor'),
            ('edit', 'update', 'pptx', 'native_inspect'), ('translate', 'localize', 'pptx', 'localization'),
            ('html', 'html_report', 'html', 'html_report_planning'),
        ]:
            with self.subTest(workflow=workflow):
                plan = {'workflow': workflow, 'output': output}
                task = self.mutate(self.create(workflow, mode), 'plan', plan)
                result = self.mutate(task, 'guide', {})
                guidance = result['history'][-2]['guidance']
                self.assertEqual(guidance['route'], route)
                self.assertEqual(guidance['work_plan'], plan)
                self.assertLessEqual(len(guidance['questions']), 1)
                self.assertEqual(self.command(workflow, 'resume')['task'], result)
                self.assertEqual(result['confirmations'], {})
                if output != 'pptx':
                    blocked = self.mutate(result, 'advance', {'stage': 'delivery'}, success=False)
                    self.assertIn('pending the M5 engine', blocked['error'])

    def build_ledger(self, task):
        path = self.directory(task)/'inputs'/'运营数字.csv'
        path.write_text('月,地区,服务量\n3月,东区,61\n3月,西区,52\n', encoding='utf-8')
        payload = {
            'files': [{'id': 'march', 'path': 'inputs/运营数字.csv', 'provenance': '原创公开模拟台账', 'usage': '三月服务量'}],
            'claims': [{'id': 'east', 'statement': '东区三月61件', 'status': 'confirmed',
                        'references': [{'file_id': 'march', 'location': '第2行第3列'}],
                        'metric_basis': '自然月，件，单一区域', 'review_evidence': '公开夹具按第2行复核61件'}],
            'gaps': [{'id': 'district', 'question': '需要合并哪个地区的统计？'}],
        }
        return path, payload

    def test_stale_input_is_reported_then_refresh_invalidates_confirmation(self):
        task = self.create('drift')
        task = self.mutate(task, 'plan', {'workflow': 'quick', 'output': 'pptx'})
        path, ledger = self.build_ledger(task)
        task = self.mutate(task, 'materials', ledger)
        self.assertEqual(task['material_ledger']['files'][0]['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(task['material_ledger']['files'][0]['reader'], 'spreadsheet')
        confirmation = {'section': 'content', 'evidence': '已核对公开夹具', 'data': {'title': '东区月报'}}
        task = self.mutate(task, 'confirm', confirmation)
        path.write_text('月,地区,服务量\n3月,东区,62\n3月,西区,52\n', encoding='utf-8')
        self.assertEqual(self.command('drift', 'resume')['changed_materials'], ['march'])
        rejected = self.mutate(task, 'advance', {'stage': 'design'}, success=False)
        self.assertIn('Material changed', rejected['error'])
        rejected = self.mutate(task, 'materials', ledger, success=False)
        self.assertIn('Re-review confirmed claims', rejected['error'])
        ledger['claims'][0].update(statement='东区三月62件', review_evidence='重新核对第2行62件')
        updated = self.mutate(task, 'materials', ledger)
        self.assertEqual(updated['confirmations'], {})
        self.assertEqual(self.command('drift', 'resume')['changed_materials'], [])
        self.assertEqual(updated['history'][-2]['confirmations']['content']['data'], confirmation['data'])

    def test_missing_facts_ask_once_and_declined_gallery_stays_hidden(self):
        task = self.create('one-question')
        task = self.mutate(task, 'plan', {'workflow': 'coauthor', 'output': 'pptx'})
        _, ledger = self.build_ledger(task)
        del ledger['claims'][0]['review_evidence']
        ledger['claims'][0]['status'] = 'unverified'
        task = self.mutate(task, 'materials', ledger)
        task = self.mutate(task, 'guide', {'answers': {'purpose': '看完知道三月表现', 'evidence': '合成CSV', 'desired_action': '核对服务量'},
                                           'choices': {'gallery': 'declined'}})
        guidance = task['history'][-2]['guidance']
        self.assertEqual([q['id'] for q in guidance['questions']], ['material:district'])
        self.assertEqual(guidance['materials']['claims']['confirmed'], [])
        self.assertEqual(guidance['materials']['claims']['unverified'], ['east'])
        again = self.mutate(self.command('one-question', 'resume')['task'], 'guide', {})['history'][-2]['guidance']
        self.assertEqual(again['questions'], [])
        self.assertNotIn('gallery', [option['id'] for option in again['options']])

    def test_invalid_inputs_leave_state_bytes_unchanged(self):
        task = self.create('reject-metadata')
        _, ledger = self.build_ledger(task)
        state_file = self.directory(task)/'state.json'
        before = state_file.read_bytes()
        cases = []
        invalid = copy.deepcopy(ledger)
        invalid['files'][0]['path'] = 'inputs/../state.json'
        cases.append(invalid)
        invalid = copy.deepcopy(ledger)
        invalid['claims'][0]['references'][0]['file_id'] = 'missing'
        cases.append(invalid)
        invalid = copy.deepcopy(ledger)
        invalid['claims'][0]['status'] = 'conflicting'
        cases.append(invalid)
        for invalid in cases:
            self.mutate(task, 'materials', invalid, success=False)
            self.assertEqual(state_file.read_bytes(), before)
        self.mutate(task, 'plan', {'workflow': 'html_report', 'output': 'html'}, success=False)
        self.assertEqual(state_file.read_bytes(), before)


if __name__ == '__main__':
    OUTPUT.mkdir(parents=True, exist_ok=False)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(IntakeJourney))
    (OUTPUT/'result.json').write_text(json.dumps({'passed': result.wasSuccessful(), 'tests': result.testsRun}, indent=2), encoding='utf-8')
    print(OUTPUT)
    raise SystemExit(0 if result.wasSuccessful() else 1)
