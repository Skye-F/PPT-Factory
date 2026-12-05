"""Real PowerPoint fitting, protected text and bounded failure evidence."""
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest
from pptx import Presentation
from pptx.util import Inches,Pt

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('fit',ROOT/'scripts/localization/fit.py')
fit=importlib.util.module_from_spec(spec);spec.loader.exec_module(fit)
OUTPUT=ROOT/'tests/e2e/output'/('fit-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))


class FitJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        deck=Presentation();deck.slide_width=Inches(13.333);deck.slide_height=Inches(7.5)
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        title=slide.shapes.add_textbox(Inches(.7),Inches(.5),Inches(7),Inches(.65))
        title.text='A deliberately long operating plan heading for the next reporting period'
        title.text_frame.paragraphs[0].runs[0].font.size=Pt(36)
        title.name='Long heading'
        legal=slide.shapes.add_textbox(Inches(.7),Inches(2),Inches(11),Inches(.7))
        legal.text='Do not reduce services. Budget 120 CNY.'
        legal.text_frame.paragraphs[0].runs[0].font.size=Pt(18)
        korean=slide.shapes.add_textbox(Inches(.7),Inches(3),Inches(11),Inches(.8))
        korean.text='짧은 번역'
        korean.text_frame.paragraphs[0].runs[0].font.size=Pt(24)
        korean.text_frame.paragraphs[0].runs[0].font.name='Malgun Gothic'
        table=slide.shapes.add_table(2,2,Inches(.7),Inches(4.2),Inches(10),Inches(1.5)).table
        for row,values in enumerate([['항목','금액(CNY)'],['서비스','120']]):
            for col,value in enumerate(values):table.cell(row,col).text=value
        cls.source=OUTPUT/'translated.pptx';deck.save(cls.source)
        report=fit.inspector.inspect(cls.source)
        cls.heading=next(n['id'] for n in report['pages'][0]['objects'] if n['name']=='Long heading')
        reference_deck=Presentation(cls.source)
        reference_deck.slides[0].shapes[0].text='下一报告周期的详细经营计划标题'
        cls.reference=OUTPUT/'original-zh.pptx'
        reference_deck.save(cls.reference)
        cls.policy={'reference_sha256':fit.inspector.sha(cls.reference),'confirmed':True,'source_sha256':fit.inspector.sha(cls.source),'max_rounds':2,'objects':{cls.heading:{'min_size':16}}}

    def test_real_fit_preserves_text_and_builds_comparison(self):
        policy=OUTPUT/'policy.json';fit.inspector.write_json(policy,self.policy)
        result=fit.fit(self.source,policy,OUTPUT/'success',self.reference)
        self.assertEqual(result['status'],'ready',result)
        self.assertGreater(result['rounds'],0)
        before=fit.inspector.inspect(self.source);after=fit.inspector.inspect(result['output'])
        for original,current in zip(before['pages'][0]['objects'],after['pages'][0]['objects']):
            self.assertEqual(original['text'],current['text'])
            self.assertEqual(original['geometry_emu'],current['geometry_emu'])
            if original['id']!=self.heading:self.assertEqual(original['xml_sha256'],current['xml_sha256'])
        sys.path.insert(0,str(ROOT/'scripts'))
        from doctor import inspect_environment
        env=inspect_environment()
        process=subprocess.run([env['node']['executable'],str(ROOT/'tests/e2e/compare_browser.cjs'),env['node']['packages']['playwright']['path'],
                               r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',str(OUTPUT/'success/compare.html'),str(OUTPUT)],capture_output=True,text=True,timeout=45)
        self.assertEqual(process.returncode,0,process.stderr)

    def test_table_cell_metrics_and_reference_guard(self):
        history=json.loads((OUTPUT/'success/history.json').read_text(encoding='utf-8'))
        cells=[m for m in history[0]['measurements'] if '/cell:' in m['id']]
        self.assertEqual(len(cells),4)
        self.assertTrue(all(m['bound_height']>0 and m['available_width']>0 for m in cells))
        bad=OUTPUT/'bad-reference.json'
        fit.inspector.write_json(bad,{**self.policy,'reference_sha256':'0'*64})
        with self.assertRaises(ValueError):fit.fit(self.source,bad,OUTPUT/'bad-reference',self.reference)
        self.assertFalse((OUTPUT/'bad-reference').exists())

    def test_unknown_approval_is_rejected_before_worker_launch(self):
        from unittest.mock import patch
        policy=OUTPUT/'unknown-policy.json'
        fit.inspector.write_json(policy,{**self.policy,'objects':{'unknown':{'min_size':16}}})
        with patch.object(fit.inspector,'run_worker') as worker:
            with self.assertRaises(ValueError):fit.fit(self.source,policy,OUTPUT/'unknown')
            worker.assert_not_called()
        self.assertFalse((OUTPUT/'unknown').exists())

    def test_unapproved_overflow_stops_without_a_final_file(self):
        policy=OUTPUT/'protected-policy.json'
        fit.inspector.write_json(policy,{**self.policy,'objects':{},'max_rounds':1})
        result=fit.fit(self.source,policy,OUTPUT/'blocked')
        self.assertEqual(result['status'],'needs_review')
        self.assertFalse((OUTPUT/'blocked/fitted.pptx').exists())
        self.assertTrue(result['unresolved'])
        self.assertEqual(fit.inspector.sha(self.source),self.policy['source_sha256'])


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FitJourney))
    fit.inspector.write_json(OUTPUT/'result.json',{'stage':'S10','passed':result.wasSuccessful(),'tests':result.testsRun,'output':str(OUTPUT)})
    print(OUTPUT)
    raise SystemExit(0 if result.wasSuccessful() else 1)
