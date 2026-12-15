"""Real opt-in CLI -> shared scene -> HTML/native file -> readback/browser."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/modular_ui'))
import showcase
from palette import resolve
RUN=ROOT/'tests/e2e/output'/('modular-relations-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))


class Relations(unittest.TestCase):
    def test_01_semantics_and_variants(self):
        theme=json.loads((showcase.CONFIG/'theme.json').read_text(encoding='utf-8'))
        colors=resolve(theme['colors'])['css_variables'];specs=showcase.registry('relations')
        self.assertEqual(len(specs),6)
        for spec in specs:
            scenes=[showcase.component(spec['id'],spec['example'],variant,colors) for variant in spec['variants']]
            self.assertEqual(len(scenes),2);self.assertNotEqual(scenes[0]['elements'],scenes[1]['elements'])
            for scene in scenes:self.assertEqual(scene['semantic_data'],spec['example'])
            for scene in scenes:
                visible={n['id'] for n in scene['elements'] if n['type']=='line'}
                for edge in scene['edges']:
                    self.assertTrue(edge['line_ids']);self.assertTrue(set(edge['line_ids']).issubset(visible))
            if spec['id']=='process-loop':
                self.assertEqual(len(scenes[0]['edges']),len(spec['example']['steps'])-1)
                self.assertEqual(len(scenes[1]['edges']),len(spec['example']['steps']))
                self.assertEqual(scenes[1]['edges'][-1]['to'],scenes[1]['edges'][0]['from'])
            if spec['id'] in ('file-hierarchy','org-chart'):
                for scene in scenes:self.assertEqual(len(scene['edges']),len(spec['example']['nodes'])-1)
        for identity,data,variant in [('unknown',{},'open'),('concept-card',{'items':[]},'open'),('concept-card',{'items':[{'title':'A','body':'B','extra':'do not omit'}]},'card'),('process-loop',{'steps':['a']},'horizontal'),('step-ladder',{'steps':['x'*100,'b']},'vertical'),('org-chart',{'nodes':[{'id':'a','label':'a','parent':'b'},{'id':'b','label':'b','parent':'a'}]},'top-down')]:
            with self.subTest(identity=identity),self.assertRaises(ValueError):showcase.component(identity,data,variant,colors)
        with self.assertRaisesRegex(ValueError,'density'):
            showcase.component('concept-card',{'items':[{'title':'概念','body':'密'*48} for _ in range(6)]},'card',colors)
        with self.assertRaisesRegex(ValueError,'density'):
            showcase.component('concept-card',{'items':[{'title':'A','body':'a\n'*23+'a'} for _ in range(6)]},'card',colors)
        with self.assertRaisesRegex(ValueError,'density'):
            showcase.component('concept-card',{'items':[{'title':'A','body':'W'*47} for _ in range(6)]},'card',colors)

    def test_02_opt_in_cli_and_native_objects(self):
        command=[sys.executable,str(ROOT/'scripts/modular_ui/showcase.py'),'--batch','relations','--output-dir',str(RUN/'deck')]
        result=subprocess.run(command,capture_output=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report=json.loads((RUN/'deck/build.json').read_text(encoding='utf-8'))
        self.assertEqual(report['pages'],12);self.assertEqual(report['components'],6)
        self.assertTrue(all(v['pictures']==0 and v['native_objects']>10 for v in report['native_objects']))
        for name,sha in report['files'].items():self.assertEqual(hashlib.sha256((RUN/'deck'/name).read_bytes()).hexdigest(),sha)
        before=(RUN/'deck/build.json').read_bytes()
        repeat=subprocess.run(command,capture_output=True,timeout=20)
        self.assertNotEqual(repeat.returncode,0);self.assertEqual(before,(RUN/'deck/build.json').read_bytes())
        for target in [ROOT/'projects',ROOT/'tests/e2e/output',ROOT/'scripts/modular_ui/invalid-output']:
            with self.assertRaises(ValueError):showcase.output_root(target)

    def test_03_browser(self):
        sys.path.insert(0,str(ROOT/'scripts'));from doctor import inspect_environment
        environment=inspect_environment();(RUN/'qa').mkdir(exist_ok=True)
        command=[environment['node']['executable'],str(ROOT/'tests/modular_ui/check_relations.cjs'),environment['node']['packages']['playwright']['path'],'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',str(RUN/'deck/preview.html'),str(RUN/'qa')]
        try:result=subprocess.run(command,capture_output=True,timeout=60)
        except subprocess.TimeoutExpired as error:
            (RUN/'qa/browser.log').write_bytes((error.stdout or b'')+(error.stderr or b''))
            (RUN/'qa/timeout.json').write_text(json.dumps({'stage':'browser','status':'timeout','seconds':60,'detail':'see stages.jsonl for last completed boundary'}),encoding='utf-8')
            raise
        (RUN/'qa/browser.log').write_bytes(result.stdout+result.stderr)
        self.assertEqual(result.returncode,0,result.stderr)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Relations))
    RUN.mkdir(parents=True,exist_ok=True)
    (RUN/'tests.json').write_text(json.dumps({'stage':'R02-M2A','tests':result.testsRun,'passed':result.wasSuccessful(),'exit_code':0 if result.wasSuccessful() else 1,'powerpoint':'not_run','visual':'not_run','run':str(RUN)},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(RUN)
    raise SystemExit(0 if result.wasSuccessful() else 1)
