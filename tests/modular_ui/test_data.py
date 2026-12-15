"""Data contract, real editable workbook readback and browser integration."""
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
from palette import resolve,contrast
RUN=ROOT/'tests/e2e/output'/('modular-data-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))


class DataComponents(unittest.TestCase):
    def test_01_data_contracts_and_variants(self):
        theme=json.loads((showcase.CONFIG/'theme.json').read_text(encoding='utf-8'))
        colors=resolve(theme['colors'])['css_variables'];specs=showcase.registry('data');self.assertEqual(len(specs),6)
        for spec in specs:
            a,b=[showcase.component(spec['id'],spec['example'],v,colors) for v in spec['variants']]
            self.assertNotEqual(a['elements'],b['elements']);self.assertEqual(a['semantic_data'],spec['example']);self.assertEqual(b['semantic_data'],spec['example'])
            bad=copy.deepcopy(spec['example']);bad.pop('source')
            with self.assertRaises(ValueError):showcase.component(spec['id'],bad,spec['variants'][0],colors)
            for key in ['source','unit']:
                bad=copy.deepcopy(spec['example']);bad[key]=' '
                with self.assertRaises(ValueError):showcase.component(spec['id'],bad,spec['variants'][0],colors)
            if spec['id']=='data-chart':
                chart=next(n for n in a['elements'] if n['type']=='chart');self.assertEqual((chart['axis_max'],chart['axis_step']),(60,10))
            if spec['id']=='funnel':
                for n in a['elements']:
                    if n['type']=='shape' and n['shape']=='trapezoid':self.assertEqual(n['trapezoid_inset_px'],min(n['w'],n['h'])*.25)
        examples={c['id']:c['example'] for c in specs}
        for identity,update in [('data-chart',{'values':[1]}),('data-chart',{'values':[float('nan')]*4}),('data-chart',{'values':[-1,2,3,4]}),('funnel',{'values':[120,90,100,30]}),('heatmap',{'values':[[1,2],[3,4]]}),('matrix-quadrants',{'points':[{'label':'A','x':2,'y':.5}]}),('ranking-score',{'items':[{'label':'A','value':float('inf')},{'label':'B','value':4}]})]:
            bad={**copy.deepcopy(examples[identity]),**update};v=next(c['variants'][0] for c in specs if c['id']==identity)
            with self.subTest(identity=identity),self.assertRaises(ValueError):showcase.component(identity,bad,v,colors)
        bad=copy.deepcopy(examples['kpi-dashboard']);bad['metrics'][0]['target']=0
        with self.assertRaises(ValueError):showcase.component('kpi-dashboard',bad,'tiles',colors)
        tiny_target=copy.deepcopy(examples['kpi-dashboard']);tiny_target['metrics'][0].update({'target':1e-8,'value':2e-8})
        self.assertEqual(showcase.component('kpi-dashboard',tiny_target,'tiles',colors)['semantic_data'],tiny_target)
        over=copy.deepcopy(examples['kpi-dashboard']);over['metrics'][0]['value']=120
        for variant,expected_width in [('tiles',(1152-48)/3-36),('band',1100)]:
            page=showcase.component('kpi-dashboard',over,variant,colors)
            bars=[n for n in page['elements'] if n['type']=='shape' and n['fill']==colors['knowledge']]
            self.assertAlmostEqual(bars[0]['w'],expected_width)
            self.assertIn('120',[n['value'] for n in page['elements'] if n['type']=='text'])
        dense={**examples['matrix-quadrants'],'points':[{'label':'A','x':.5,'y':.5},{'label':'B','x':.51,'y':.51}]}
        with self.assertRaisesRegex(ValueError,'Dense|cover a data point'):showcase.component('matrix-quadrants',dense,'quadrants',colors)
        cover={**examples['matrix-quadrants'],'points':[{'label':'A','x':.2,'y':.5},{'label':'B','x':.38,'y':.5}]}
        with self.assertRaisesRegex(ValueError,'cover a data point'):showcase.component('matrix-quadrants',cover,'quadrants',colors)
        covered={**examples['matrix-quadrants'],'points':[{'label':'B','x':.3888888888888889,'y':.5},{'label':'A','x':.2,'y':.5}]}
        with self.assertRaisesRegex(ValueError,'cover a data point'):showcase.component('matrix-quadrants',covered,'quadrants',colors)
        heat=showcase.component('heatmap',examples['heatmap'],'grid',colors)
        for i,n in enumerate(heat['elements']):
            if n['type']=='text' and n['value'].isdigit():
                fill=heat['elements'][i-1]['fill'];self.assertGreaterEqual(contrast(n['color'],fill),4.5)

    def test_02_cli_native_charts_and_workbooks(self):
        command=[sys.executable,str(ROOT/'scripts/modular_ui/showcase.py'),'--batch','data','--output-dir',str(RUN/'deck')]
        result=subprocess.run(command,capture_output=True,timeout=60);RUN.mkdir(exist_ok=True);(RUN/'cli.log').write_bytes(result.stdout+result.stderr)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report=json.loads((RUN/'deck/build.json').read_text(encoding='utf-8'));self.assertEqual(report['pages'],12)
        self.assertEqual(sum(p['native_charts'] for p in report['native_objects']),2);self.assertTrue(all(p['pictures']==0 for p in report['native_objects']))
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

    def test_04_decimal_chart_display_contract(self):
        sys.path.insert(0,str(ROOT/'scripts'));from doctor import inspect_environment
        env=inspect_environment();theme=json.loads((showcase.CONFIG/'theme.json').read_text(encoding='utf-8'));palette=resolve(theme['colors']);spec=next(c for c in showcase.registry('data') if c['id']=='data-chart')
        data={**copy.deepcopy(spec['example']),'values':[24.5,40.25,32.125,52.75],'unit':'分','source':'公开合成小数回归，非企业业绩'}
        scene={'title':'小数数值原生回归','width':1280,'height':720,'palette':palette,'slides':[showcase.component('data-chart',data,v,palette['css_variables']) for v in spec['variants']]}
        out=RUN/'decimal';out.mkdir();(out/'scene.json').write_text(json.dumps(scene,ensure_ascii=False,indent=2),encoding='utf-8')
        command=[env['node']['executable'],str(ROOT/'scripts/modular_ui/native.cjs'),env['node']['packages']['pptxgenjs']['path'],str(out/'scene.json'),str(out/'decimals.pptx')]
        result=subprocess.run(command,capture_output=True,timeout=30);self.assertEqual(result.returncode,0,result.stderr)
        pages=showcase.inspect_pptx(out/'decimals.pptx',scene);self.assertEqual(sum(p['native_charts'] for p in pages),2)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(DataComponents));RUN.mkdir(parents=True,exist_ok=True)
    (RUN/'tests.json').write_text(json.dumps({'stage':'R02-M2B','tests':result.testsRun,'passed':result.wasSuccessful(),'exit_code':0 if result.wasSuccessful() else 1,'powerpoint':'not_run','visual':'not_run','run':str(RUN)},ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(RUN);raise SystemExit(not result.wasSuccessful())
