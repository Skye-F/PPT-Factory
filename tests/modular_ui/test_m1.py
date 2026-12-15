"""Foundation content rules, original protection and real preview browser checks."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest
import os
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('modular_preview',ROOT/'scripts/modular_ui/preview.py')
preview=importlib.util.module_from_spec(spec);spec.loader.exec_module(preview)
TASK=ROOT/'projects/20261206_1715_ModularUISlides'
RUN=Path(os.environ.get('PPT_FACTORY_MUI_TEST_OUTPUT',str(ROOT/'tests/e2e/output'/('modular-m1-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f')))))


class Foundation(unittest.TestCase):
    def test_00_adaptive_palette_priority_and_readability(self):
        fallback=json.loads((ROOT/'design-systems/modular-ui/theme.json').read_text(encoding='utf-8'))['colors']
        result=preview.resolve(fallback,{'knowledge':'#516A54'},{'knowledge':'#704536'},{'knowledge':'#75538B'})
        self.assertEqual(result['colors']['knowledge'],'#75538B');self.assertEqual(result['sources']['knowledge'],'explicit_override')
        dark=preview.resolve(fallback,deck={'paper':'#141B23','ink':'#F8FAFC','surface':'#263342','knowledge':'#B7D5FF'})
        self.assertEqual(dark['colors']['paper'],'#141B23')
        light=preview.resolve(fallback,override={'notice':'#FFEE99'})
        self.assertEqual(light['css_variables']['notice-text'],light['colors']['ink'])
        from palette import contrast
        for resolved in [result,dark,light,preview.resolve(fallback)]:
            for surface in ['paper','surface']:
                for role in ['knowledge','execution','notice']:
                    self.assertGreaterEqual(contrast(resolved['css_variables'][role+'-text'],resolved['colors'][surface]),4.5)
                    self.assertGreaterEqual(contrast(resolved['css_variables'][role+'-stroke'],resolved['colors'][surface]),3)
                self.assertGreaterEqual(contrast(resolved['css_variables']['muted'],resolved['colors'][surface]),4.5)
        with self.assertRaises(ValueError):preview.resolve(fallback,override={'ink':'#FFFFFF'})
        with self.assertRaises(ValueError):preview.resolve(fallback,override={'knowledge':'url(https://invalid)'})

    def test_01_components_reject_bad_data_and_escape_markup(self):
        self.assertIn('&lt;script&gt;',preview.component('concept',{'items':[{'title':'<script>','body':'text'}]}))
        for kind,data,variant in [('unknown',{},None),('process',{'steps':['one']},None),('bar_chart',{'labels':['a'],'values':[-1]},None),('comparison_table',{'columns':['a','b'],'rows':[['a']]},None),('concept',{'items':[]},None),('hierarchy',{'root':'x','children':['a']},'unknown')]:
            with self.subTest(kind=kind),self.assertRaises(ValueError):preview.component(kind,data,variant)
        registry=json.loads((ROOT/'design-systems/modular-ui/foundation.json').read_text(encoding='utf-8'))
        self.assertEqual(len(registry['components']),6)
        for item in registry['components']:
            for variant in item['variants']:self.assertIn('data-component',preview.component(item['id'],item['example'],variant))

    def test_02_preview_browser_and_source_hashes(self):
        sys.path.insert(0,str(ROOT/'scripts'))
        from doctor import inspect_environment
        import hashlib
        reference=None
        if (TASK/'state.json').is_file():
            state=json.loads((TASK/'state.json').read_text(encoding='utf-8'));reference=ROOT/state['visual_baseline']['path']
            before=hashlib.sha256(reference.read_bytes()).hexdigest()
            self.assertEqual(before,state['visual_baseline']['sha256'])
        self.__class__.baseline_check='private baseline hash checked' if reference else 'not configured; public browser test still runs'
        target=RUN/'preview/ModularUI_M1.html'
        (RUN/'qa').mkdir(parents=True,exist_ok=True)
        preview.build(target)
        self.__class__.latest_preview=target
        original=target.read_bytes()
        with self.assertRaises(FileExistsError):preview.build(target)
        self.assertEqual(original,target.read_bytes())
        environment=inspect_environment()
        process=subprocess.run([environment['node']['executable'],str(ROOT/'tests/modular_ui/check_m1.cjs'),environment['node']['packages']['playwright']['path'],
             'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',str(target),str(RUN/'qa')],capture_output=True,timeout=90)
        (RUN/'qa/browser.log').write_bytes(process.stdout+process.stderr)
        self.assertEqual(process.returncode,0,process.stderr)
        if reference:self.assertEqual(hashlib.sha256(reference.read_bytes()).hexdigest(),before)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Foundation))
    (RUN/'qa').mkdir(parents=True,exist_ok=True)
    (RUN/'qa/m1-tests.json').write_text(json.dumps({'stage':'M1','tests':result.testsRun,'passed':result.wasSuccessful(),'preview':str(getattr(Foundation,'latest_preview','')),'baseline_check':getattr(Foundation,'baseline_check','not_run'),'visual_confirmation':'content-driven principles confirmed; per-deck visuals separate','pptx':'not_run'},ensure_ascii=False,indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
