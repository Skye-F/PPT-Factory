"""Inspect a public old deck, choose page two in a real browser and persist protection."""
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest
from zipfile import ZipFile
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt
from jsonschema import validate

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from doctor import inspect_environment
spec=importlib.util.spec_from_file_location('native_inspector',ROOT/'scripts/native/inspect.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
OUTPUT=ROOT/'tests/e2e/output'/('native-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))


class NativeJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        cls.source=OUTPUT/'public-old-deck.pptx'
        deck=Presentation();deck.slide_width=Inches(13.333);deck.slide_height=Inches(7.5)
        for n in range(1,4):
            slide=deck.slides.add_slide(deck.slide_layouts[6])
            title=slide.shapes.add_textbox(Inches(.7),Inches(.5),Inches(11),Inches(1));title.text=f'Public baseline {n}'
            title.text_frame.paragraphs[0].runs[0].font.size=Pt(32)
            body=slide.shapes.add_textbox(Inches(.7),Inches(2),Inches(10),Inches(1));body.name=f'Body {n}';body.text='Editable public content'
            body.text_frame.paragraphs[0].runs[0].font.name='PPTFactoryMissingFont'
            group=slide.shapes.add_group_shape()
            text=group.shapes.add_textbox(Inches(.7),Inches(3),Inches(4),Inches(.5));text.text='Grouped public label'
            table=slide.shapes.add_table(2,2,Inches(.7),Inches(4),Inches(4),Inches(1.5)).table
            table.cell(0,0).text='Count';table.cell(1,1).text='120'
            data=CategoryChartData();data.categories=['A','B'];data.add_series('Public',[80,120])
            slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(6),Inches(3),Inches(5),Inches(3),data)
            slide.notes_slide.notes_text_frame.text=f'Public notes {n}'
        deck.save(cls.source)
        cls.source_sha=module.sha(cls.source)

    def cli(self,*args,expect=0):
        result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'scripts/native/inspect.py'),'--source',str(self.source),*map(str,args)],capture_output=True,text=True,encoding='utf-8',timeout=120)
        self.assertEqual(result.returncode,expect,result.stdout+result.stderr)
        return json.loads(result.stdout)

    def test_real_browser_selection_render_and_readback(self):
        output=OUTPUT/'inspection'
        self.cli('--output',output,'--render')
        report=json.loads((output/'report.json').read_text(encoding='utf-8'))
        self.assertEqual(report['render']['status'],'passed')
        self.assertEqual(len(report['pages']),3)
        self.assertTrue(report['masters'][0]['layouts'])
        objects=list(module.flatten(report['pages'][1]['objects']))
        self.assertTrue(any(o['type']=='group' for o in objects))
        self.assertTrue(any(o['text']==['Grouped public label'] for o in objects))
        self.assertTrue(any(o['type']=='table' and o['cells'][1][1]=='120' for o in objects))
        self.assertTrue(any(o['type']=='chart' and o['series'][0]['values']==[80.0,120.0] for o in objects))
        self.assertIn('Public notes 2',report['pages'][1]['notes'])
        self.assertIn({'name':'PPTFactoryMissingFont','status':'not_found_in_registry'},report['fonts'])
        env=inspect_environment();browser=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
        run=subprocess.run([env['node']['executable'],str(ROOT/'tests/e2e/native_browser.cjs'),env['node']['packages']['playwright']['path'],browser,str(output/'index.html'),str(OUTPUT)],capture_output=True,text=True,timeout=45)
        self.assertEqual(run.returncode,0,run.stderr)
        self.cli('--report',output/'report.json','--confirm-selection',OUTPUT/'selection.json')
        saved=json.loads((output/'protection.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['editable_pages'],[2])
        body=next(o['id'] for o in objects if o['name']=='Body 2')
        self.assertNotIn(body,saved['protected_objects'])
        self.assertTrue(all(o['id'] in saved['protected_objects'] for p in (report['pages'][0],report['pages'][2]) for o in module.flatten(p['objects'])))
        self.assertTrue(saved['protected_parts'])
        self.assertEqual(module.sha(self.source),self.source_sha)
        self.cli('--report',output/'report.json','--confirm-selection',OUTPUT/'selection.json',expect=1)

    def test_unsupported_object_and_tampered_report_cannot_be_unprotected(self):
        from pptx.enum.shapes import MSO_CONNECTOR
        source = OUTPUT / "unsupported.pptx"
        deck = Presentation(self.source)
        deck.slides[1].shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(1), Inches(6), Inches(4), Inches(6))
        deck.save(source)
        output = OUTPUT / "unsupported-inspection"
        module.build(source, output)
        report_path = output / "report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertTrue(report["unsupported"])
        selection = {"schema_version": 1, "confirmed": True, "source_sha256": module.sha(source),
                     "report_sha256": module.sha(report_path), "editable_pages": [2],
                     "protected_objects": [o["id"] for p in report["pages"] for o in module.flatten(p["objects"])
                                           if o["type"] != "unsupported"]}
        file = OUTPUT / "unsupported-selection.json"
        module.write_json(file, selection)
        with self.assertRaisesRegex(ValueError, "Unsupported objects"):
            module.confirm(source, report_path, file)
        report["pages"][1]["notes"] = "forged report"
        module.write_json(report_path, report)
        selection["report_sha256"] = module.sha(report_path)
        module.write_json(file, selection)
        with self.assertRaisesRegex(ValueError, "structure"):
            module.confirm(source, report_path, file)

    def test_readonly_determinism_errors_and_selection_guards(self):
        a=module.inspect(self.source);b=module.inspect(self.source)
        self.assertEqual(a['pages'],b['pages']);self.assertEqual(a['parts'],b['parts'])
        output=OUTPUT/'guards';module.build(self.source,output)
        report=output/'report.json'
        selection={'schema_version':1,'confirmed':True,'source_sha256':self.source_sha,'report_sha256':module.sha(report),'editable_pages':[2],'protected_objects':[o['id'] for p in a['pages'] for o in module.flatten(p['objects'])]}
        for key,value in [('confirmed',False),('report_sha256','0'*64),('editable_pages',[True]),('editable_pages',[99]),('protected_objects',[]),('protected_objects',['unknown'])]:
            altered={**selection,key:value};file=OUTPUT/'invalid-selection.json';module.write_json(file,altered)
            with self.subTest(key=key),self.assertRaises(ValueError):module.confirm(self.source,report,file)
            self.assertFalse((output/'protection.json').exists())
        with self.assertRaises(FileExistsError):module.build(self.source,output)
        with self.assertRaises(ValueError):module.build(self.source,ROOT/'projects')
        bad=OUTPUT/'invalid.pptx';bad.write_text('not a zip')
        with self.assertRaises(Exception):module.inspect(bad)
        self.assertEqual(module.sha(self.source),self.source_sha)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NativeJourney))
    OUTPUT.mkdir(parents=True,exist_ok=True)
    module.write_json(OUTPUT/'result.json',{'stage':'S07','passed':result.wasSuccessful(),'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),'output':str(OUTPUT)})
    print(OUTPUT)
    raise SystemExit(0 if result.wasSuccessful() else 1)
