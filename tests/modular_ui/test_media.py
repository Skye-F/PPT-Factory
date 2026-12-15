"""Local media to native objects, missing inputs and offline playback regressions."""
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
from assets import snapshot,local_path,focus
RUN=ROOT/'tests/e2e/output'/('modular-media-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))


class Media(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.colors=resolve(json.loads((showcase.CONFIG/'theme.json').read_text(encoding='utf-8'))['colors'])['css_variables']
        cls.specs=showcase.registry('media')

    def test_01_semantics_variants_and_media_rules(self):
        self.assertEqual(len(self.specs),8)
        for spec in self.specs:
            results=[showcase.component(spec['id'],spec['example'],v,self.colors) for v in spec['variants']]
            a,b=results;self.assertNotEqual(a,b)
            for result in results:
                for page in result if isinstance(result,list) else [result]:
                    self.assertEqual(page['semantic_data'],spec['example'])
                    for n in page['elements']:
                        if n['type'] in ('picture','video') and not n.get('crop'):
                            self.assertAlmostEqual(n['w']/n['h'],n['asset']['width']/n['asset']['height'])
            bad=copy.deepcopy(spec['example']);bad['source']=' '
            with self.assertRaises(ValueError):showcase.component(spec['id'],bad,spec['variants'][0],self.colors)
        before=next(c for c in self.specs if c['id']=='before-after')
        pages=showcase.component(before['id'],before['example'],'separate',self.colors);self.assertEqual(len(pages),2);self.assertNotEqual(pages[0]['id'],pages[1]['id'])
        self.assertTrue(all(p['media_coverage']['original_visible_area_ratio']>=.7 for p in pages))
        side=showcase.component(before['id'],before['example'],'side-by-side',self.colors);self.assertLess(side['media_coverage']['original_visible_area_ratio'],.7)
        full=next(c for c in self.specs if c['id']=='full-result');missing={**full['example'],'image':None}
        page=showcase.component(full['id'],missing,'contain',self.colors);self.assertEqual(page['media_coverage']['original_visible_area_ratio'],0);self.assertFalse(any(n['type']=='picture' for n in page['elements']))
        self.assertIsNone(snapshot('examples/modular-ui/assets/intentionally-absent.png'))
        for value in ['https://example.com/x.png','\\\\server\\private.png','C:/Users/Administrator/private.png','examples/modular-ui/assets/../../../../README.md']:
            with self.assertRaises(ValueError):local_path(value)
        for crop in [[0,0,0,1],[.8,0,.5,1],[0,0,float('nan'),1]]:
            with self.assertRaises(ValueError):focus(crop)
        zoom=next(c for c in self.specs if c['id']=='zoom-detail')
        for variant in zoom['variants']:
            with self.assertRaisesRegex(ValueError,'not be enlarged'):showcase.component(zoom['id'],{**zoom['example'],'focus':[0,0,1,1]},variant,self.colors)
        annotation=next(c for c in self.specs if c['id']=='interface-annotation');overlap={**annotation['example'],'annotations':[{'label':'A','point':[.5,.5],'bounds':[.4,.4,.2,.2]},{'label':'B','point':[.5,.5],'bounds':[.4,.4,.2,.2]}]}
        for variant in annotation['variants']:
            with self.assertRaisesRegex(ValueError,'overlap'):showcase.component(annotation['id'],overlap,variant,self.colors)
        table=next(c for c in self.specs if c['id']=='comparison-table')
        for key,value in [('widths',[.2,.2,.2]),('rows',[['missing']]),('highlight_row',20)]:
            bad=copy.deepcopy(table['example']);bad[key]=value
            with self.assertRaises(ValueError):showcase.component(table['id'],bad,'highlight',self.colors)
        dialogue=next(c for c in self.specs if c['id']=='ai-conversation');bad=copy.deepcopy(dialogue['example']);bad['messages'][0]['role']='assistant'
        with self.assertRaises(ValueError):showcase.component(dialogue['id'],bad,'bubbles',self.colors)

    def test_02_cli_native_and_receipt(self):
        command=[sys.executable,str(ROOT/'scripts/modular_ui/showcase.py'),'--batch','media','--output-dir',str(RUN/'deck')]
        result=subprocess.run(command,capture_output=True,timeout=60);self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report=json.loads((RUN/'deck/build.json').read_text(encoding='utf-8'));self.assertEqual(report['pages'],17);self.assertEqual(report['components'],8)
        self.assertEqual(sum(p['native_tables'] for p in report['native_objects']),2);self.assertEqual(sum(p['videos'] for p in report['native_objects']),2)
        for name,sha in report['files'].items():self.assertEqual(hashlib.sha256((RUN/'deck'/name).read_bytes()).hexdigest(),sha)
        before=(RUN/'deck/build.json').read_bytes();repeat=subprocess.run(command,capture_output=True,timeout=20);self.assertNotEqual(repeat.returncode,0);self.assertEqual(before,(RUN/'deck/build.json').read_bytes())

    def test_03_browser_actual_media_playback(self):
        sys.path.insert(0,str(ROOT/'scripts'));from doctor import inspect_environment
        env=inspect_environment();(RUN/'qa').mkdir(exist_ok=True)
        command=[env['node']['executable'],str(ROOT/'tests/modular_ui/check_relations.cjs'),env['node']['packages']['playwright']['path'],'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',str(RUN/'deck/preview.html'),str(RUN/'qa')]
        result=subprocess.run(command,capture_output=True,timeout=60);(RUN/'qa/browser.log').write_bytes(result.stdout+result.stderr);self.assertEqual(result.returncode,0,result.stderr)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Media));RUN.mkdir(parents=True,exist_ok=True)
    (RUN/'tests.json').write_text(json.dumps({'stage':'R02-M2D','tests':result.testsRun,'passed':result.wasSuccessful(),'exit_code':0 if result.wasSuccessful() else 1,'powerpoint':'not_run','visual':'not_run','run':str(RUN)},ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(RUN);raise SystemExit(not result.wasSuccessful())
