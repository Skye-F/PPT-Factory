"""Calendar spacing, inclusive-day durations and real opt-in candidate generation."""
import copy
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
RUN=ROOT/'tests/e2e/output'/('modular-time-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))


class Planning(unittest.TestCase):
    def test_01_dates_semantics_and_variants(self):
        colors=resolve(json.loads((showcase.CONFIG/'theme.json').read_text(encoding='utf-8'))['colors'])['css_variables'];specs=showcase.registry('time');self.assertEqual(len(specs),4)
        examples={c['id']:c['example'] for c in specs}
        for spec in specs:
            a,b=[showcase.component(spec['id'],spec['example'],v,colors) for v in spec['variants']]
            self.assertNotEqual(a['elements'],b['elements']);self.assertEqual(a['semantic_data'],spec['example']);self.assertEqual(b['semantic_data'],spec['example'])
            bad=copy.deepcopy(spec['example']);bad['source']=' '
            with self.assertRaises(ValueError):showcase.component(spec['id'],bad,spec['variants'][0],colors)
        timeline={'events':[{'date':d,'label':n} for d,n in [('2027-01-01','A'),('2027-01-11','B'),('2027-02-10','C')]],'source':'公开日历间距回归'}
        page=showcase.component('timeline',timeline,'horizontal',colors);points=[n['x']+7 for n in page['elements'] if n['type']=='shape' and n['shape']=='ellipse'];self.assertAlmostEqual((points[1]-points[0])/(points[2]-points[0]),.25)
        for events in [[{'date':'2027-02-30','label':'A'},{'date':'2027-03-01','label':'B'}],[{'date':'2027-01-02','label':'A'},{'date':'2027-01-01','label':'B'}],[{'date':'2027-01-01','label':'A'},{'date':'2027-01-02','label':'B'},{'date':'2027-12-31','label':'C'}]]:
            with self.assertRaises(ValueError):showcase.component('timeline',{'events':events,'source':'公开错误输入回归'},'horizontal',colors)
        leap={'tasks':[{'label':'A','lane':'计划','start':'2028-02-28','end':'2028-03-01'},{'label':'B','lane':'计划','start':'2028-02-29','end':'2028-03-02'}],'source':'公开闰年与含结束日回归'}
        page=showcase.component('gantt',leap,'bars',colors);bars=[n for n in page['elements'] if n['type']=='shape' and n['h']==24]
        self.assertEqual(len(bars),2);self.assertTrue(all(n['w']==630 for n in bars));self.assertEqual(bars[1]['x']-bars[0]['x'],210)
        with self.assertRaisesRegex(ValueError,'Overlapping'):showcase.component('gantt',leap,'swimlane',colors)
        reverse=copy.deepcopy(leap);reverse['tasks'][0]['end']='2028-02-27'
        with self.assertRaises(ValueError):showcase.component('gantt',reverse,'bars',colors)
        span=copy.deepcopy(leap);span['tasks'][0].update({'start':'2027-01-01','end':'2028-01-02'})
        with self.assertRaises(ValueError):showcase.component('gantt',span,'bars',colors)

    def test_02_cli_native_objects(self):
        command=[sys.executable,str(ROOT/'scripts/modular_ui/showcase.py'),'--batch','time','--output-dir',str(RUN/'deck')]
        result=subprocess.run(command,capture_output=True,timeout=60);self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report=json.loads((RUN/'deck/build.json').read_text(encoding='utf-8'));self.assertEqual(report['pages'],8);self.assertEqual(report['components'],4)
        self.assertTrue(all(p['pictures']==0 and p['native_charts']==0 for p in report['native_objects']))
        for n,sha in report['files'].items():self.assertEqual(hashlib.sha256((RUN/'deck'/n).read_bytes()).hexdigest(),sha)
        before=(RUN/'deck/build.json').read_bytes();repeat=subprocess.run(command,capture_output=True,timeout=20);self.assertNotEqual(repeat.returncode,0);self.assertEqual(before,(RUN/'deck/build.json').read_bytes())

    def test_03_browser(self):
        sys.path.insert(0,str(ROOT/'scripts'));from doctor import inspect_environment
        env=inspect_environment();(RUN/'qa').mkdir(exist_ok=True)
        command=[env['node']['executable'],str(ROOT/'tests/modular_ui/check_relations.cjs'),env['node']['packages']['playwright']['path'],'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',str(RUN/'deck/preview.html'),str(RUN/'qa')]
        try:result=subprocess.run(command,capture_output=True,timeout=60)
        except subprocess.TimeoutExpired as error:
            (RUN/'qa/browser.log').write_bytes((error.stdout or b'')+(error.stderr or b''));raise
        (RUN/'qa/browser.log').write_bytes(result.stdout+result.stderr);self.assertEqual(result.returncode,0,result.stderr)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Planning));RUN.mkdir(parents=True,exist_ok=True)
    (RUN/'tests.json').write_text(json.dumps({'stage':'R02-M2C','tests':result.testsRun,'passed':result.wasSuccessful(),'exit_code':0 if result.wasSuccessful() else 1,'powerpoint':'not_run','visual':'not_run','run':str(RUN)},ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(RUN);raise SystemExit(not result.wasSuccessful())
