"""Public three-page theme selection -> browser/presenter -> both real CLI exports."""
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('slidev_adapter',ROOT/'scripts/adapters/slidev/run.py')
adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
OUTPUT=ROOT/'tests/e2e/output'/('slidev-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
RUNTIME=ROOT/'tests/e2e/output/s11-lab'
EDGE=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')


class SlidevJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        sys.path.insert(0,str(ROOT/'scripts'))
        from doctor import inspect_environment
        cls.env=inspect_environment()
        gallery=OUTPUT/'gallery.html'
        result=subprocess.run([sys.executable,str(ROOT/'scripts/catalog/build_gallery.py'),'--output',str(gallery)],capture_output=True,timeout=45)
        assert result.returncode==0,result.stderr
        cls.gallery=gallery

    def test_01_both_themes_browser_exports_and_powerpoint(self):
        sys.path.insert(0,str(ROOT/'scripts/preview'))
        from powerpoint import run_worker
        for theme in ['default','seriph']:
            with self.subTest(theme=theme):
                choice=OUTPUT/(theme+'-choice');choice.mkdir()
                selection=subprocess.run([self.env['node']['executable'],str(ROOT/'tests/e2e/slidev_browser.cjs'),
                    self.env['node']['packages']['playwright']['path'],str(EDGE),'-',str(self.gallery),str(choice),theme],capture_output=True,timeout=35)
                self.assertEqual(selection.returncode,0,selection.stderr)
                selected=json.loads((choice/'theme-selection.json').read_text(encoding='utf-8'))
                self.assertFalse(selected['confirmed'])
                source=OUTPUT/(theme+'.json')
                adapter.write(source,{'confirmed':True,'title':'Public operating plan','theme':selected['theme'],'slides':[
                    {'title':'Operating plan','body':['Public fixture · 2027','Budget 120 CNY; services will not be reduced.'],'notes':'Introduce the confirmed public plan.'},
                    {'title':'Delivery commitments','body':['第一阶段：完成三项工作。','지역 서비스 유지 · 80%'],'notes':'Preserve services and the 120 CNY budget.'},
                    {'title':'Quarterly evidence','body':['Q1: 20','Q2: 30','Q3: 45'],'notes':'Values are public synthetic test data.','visual':'gradient'}]})
                workspace=OUTPUT/theme
                adapter.prepare(source,workspace,RUNTIME)
                with adapter.serve(workspace) as url:
                    result=subprocess.run([self.env['node']['executable'],str(ROOT/'tests/e2e/slidev_browser.cjs'),
                        self.env['node']['packages']['playwright']['path'],str(EDGE),url,str(self.gallery),str(workspace),theme],capture_output=True,timeout=150)
                    (workspace/'browser.log').write_bytes(result.stdout+result.stderr)
                    self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
                self.assertTrue(json.loads((workspace/'server-state.json').read_text())['port_released'])
                image=adapter.export(workspace,'pptx',EDGE)
                self.assertTrue(all(p['native_text_runs']==0 and p['pictures']+p['background_images']>=1 for p in image['pages']))
                native=adapter.export(workspace,'pptx-editable',EDGE)
                self.assertTrue(all(p['native_text_runs']>0 for p in native['pages']),native)
                self.assertEqual(native['note_parts'],3)
                self.assertGreater(native['pages'][2]['pictures'],0,'Controlled gradient should disclose rasterization')
                self.assertIn('120 CNY',' '.join(native['pages'][0]['text']))
                self.assertIn('80%',' '.join(native['pages'][1]['text']))
                code,report=run_worker(workspace/'pptx-editable.pptx',workspace/'powerpoint-render')
                self.assertEqual(code,0,report)
                self.assertEqual(len(report['slides']),3)

    def test_02_source_tamper_and_unadapted_theme_rejected(self):
        source=OUTPUT/'guards.json';adapter.write(source,{'confirmed':True,'theme':'unknown','slides':[{'title':'x'}]})
        with self.assertRaises(ValueError):adapter.prepare(source,OUTPUT/'unknown',RUNTIME)
        self.assertFalse((OUTPUT/'unknown').exists())
        adapter.write(source,{'confirmed':True,'theme':'default','slides':[{'title':'<script>alert(1)</script>{{evil}}','notes':'--> <script>evil</script>'}]})
        workspace=OUTPUT/'escaped';adapter.prepare(source,workspace,RUNTIME)
        md=(workspace/'slides.md').read_text(encoding='utf-8')
        self.assertNotIn('<script>',md);self.assertNotIn('{{evil}}',md)
        (workspace/'slides.md').write_text(md+'tamper',encoding='utf-8')
        with self.assertRaises(ValueError):adapter.verify(workspace)
        with self.assertRaises(ValueError):adapter.bounded(ROOT/'projects')
        with self.assertRaises(FileExistsError):adapter.prepare(source,workspace,RUNTIME)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SlidevJourney))
    adapter.write(OUTPUT/'result.json',{'stage':'S11','passed':result.wasSuccessful(),'tests':result.testsRun,'output':str(OUTPUT)})
    print(OUTPUT)
    raise SystemExit(0 if result.wasSuccessful() else 1)
