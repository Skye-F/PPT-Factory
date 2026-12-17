"""A stdlib-only diagnostic must survive missing production dependencies on Windows."""
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import doctor


class EnvironmentDiagnostics(unittest.TestCase):
    def test_no_site_packages_still_returns_machine_readable_missing_environment(self):
        process=subprocess.run([sys.executable,'-S',str(ROOT/'scripts/doctor.py')],capture_output=True,text=True,encoding='utf-8',timeout=30)
        self.assertEqual(process.returncode,1,process.stdout+process.stderr)
        report=json.loads(process.stdout)
        self.assertEqual(report['status'],'incomplete')
        self.assertIsNone(report['python']['packages']['tzdata'])
        self.assertFalse(report['checks']['python_pptx'])
        self.assertFalse(report['checks']['jsonschema'])
        self.assertEqual(report['timestamp'][-6:],'+08:00')
        self.assertEqual(report['changes'],[])
        self.assertFalse(report['powerpoint']['com_verified'])

    def test_node_and_python_missing_items_remain_separate_without_installation(self):
        with patch.object(doctor.importlib.metadata,'version',side_effect=importlib.metadata.PackageNotFoundError),patch.object(doctor.shutil,'which',return_value=None):
            report=doctor.inspect_environment()
        components={i['component'] for i in report['issues']}
        self.assertTrue({'node','pptxgenjs','playwright','tzdata','python_pptx','jsonschema'}<=components)
        self.assertEqual(report['status'],'incomplete')
        self.assertIsNone(report['node']['version'])

    def test_python_313_is_supported_but_older_python_is_not_claimed_ready(self):
        with patch.object(doctor.sys,'version_info',(3,13,14)):
            report=doctor.inspect_environment()
        self.assertTrue(report['checks']['python_supported'])
        with patch.object(doctor.sys,'version_info',(3,12,0)):
            report=doctor.inspect_environment()
        self.assertFalse(report['checks']['python_supported'])
        self.assertEqual(report['status'],'incomplete')

    def test_ready_is_limited_to_presence_and_does_not_imply_com(self):
        report=doctor.inspect_environment()
        self.assertFalse(report['powerpoint']['com_verified'])
        self.assertIn('not_real_render',report['scope'])
        self.assertEqual(report['status'],'ready' if all(report['checks'].values()) else 'incomplete')


if __name__=='__main__':unittest.main()
