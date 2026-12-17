"""Core readiness remains distinct from optional upstream skills and real rendering."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('bootstrap_readiness', ROOT/'packaging/workbuddy/bootstrap.py')
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


class BootstrapReadiness(unittest.TestCase):
    def test_optional_skill_absence_is_disclosed_without_blocking_core(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'projects') as folder:
            root = Path(folder)
            (root/'config').mkdir()
            (root/'packaging/workbuddy').mkdir(parents=True)
            (root/'config/skills-lock.json').write_text(json.dumps([{'name': 'optional-example'}]))
            (root/'packaging/workbuddy/routes.json').write_text(json.dumps({'routes': {'doctor': 'doctor.py'}}))
            (root/'doctor.py').write_text('# fixture')
            replies = [subprocess.CompletedProcess([], 0, '{"status":"ready","powerpoint":{"com_verified":false}}', ''),
                       subprocess.CompletedProcess([], 0, json.dumps({n: 'fixture' for n in ['jsonschema','python-pptx','pillow','lxml','openpyxl','tzdata']}), '')]
            with patch.object(bootstrap.subprocess, 'run', side_effect=replies) as run:
                report = bootstrap.check(root)
            self.assertEqual(report['status'], 'ready')
            self.assertEqual(report['missing_skills'], ['optional-example'])
            self.assertEqual(report['optional_skills_status'], 'incomplete')
            self.assertEqual(report['changes'], [])
            self.assertEqual(report['workbuddy_ui'], 'not_verified')
            self.assertEqual(run.call_count, 2)
            self.assertFalse(report['toolchain']['powerpoint']['com_verified'])

    def test_missing_core_dependency_still_blocks(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'projects') as folder:
            root = Path(folder)
            (root/'config').mkdir()
            (root/'packaging/workbuddy').mkdir(parents=True)
            (root/'config/skills-lock.json').write_text('[]')
            (root/'packaging/workbuddy/routes.json').write_text('{"routes":{}}')
            replies = [subprocess.CompletedProcess([], 1, '{"status":"incomplete"}', ''),
                       subprocess.CompletedProcess([], 0, '{"tzdata":null}', '')]
            with patch.object(bootstrap.subprocess, 'run', side_effect=replies):
                report = bootstrap.check(root)
            self.assertEqual(report['status'], 'incomplete')
            self.assertEqual(report['changes'], [])


if __name__ == '__main__':
    unittest.main()
