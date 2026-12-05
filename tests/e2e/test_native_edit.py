"""Exercise exact native updates on a protected public old deck."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import unittest
from zipfile import ZipFile

from test_native import NativeJourney, OUTPUT as BASE, module as inspect

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('native_edit',ROOT/'scripts/adapters/native-edit/run.py')
edit=importlib.util.module_from_spec(spec);spec.loader.exec_module(edit)


class EditJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        NativeJourney.setUpClass()
        cls.source=NativeJourney.source
        from pptx import Presentation
        from pptx.oxml import parse_xml
        deck = Presentation(cls.source)
        body = next(shape for shape in deck.slides[1].shapes if shape.name == "Body 2")
        body.text_frame.paragraphs[0].runs[0].hyperlink.address = "https://example.com/public-monthly"
        timing = f'<p:timing xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst><p:animEffect transition="in" filter="fade"><p:cBhvr><p:cTn id="2" dur="500"/><p:tgtEl><p:spTgt spid="{body.shape_id}"/></p:tgtEl></p:cBhvr></p:animEffect></p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>'
        deck.slides[1]._element.append(parse_xml(timing))
        deck.save(cls.source)
        cls.out=BASE/'edit'
        inspect.build(cls.source,cls.out)
        cls.report=cls.out/'report.json'
        report=json.loads(cls.report.read_text(encoding='utf-8'))
        nodes=list(inspect.flatten(report['pages'][1]['objects']))
        cls.body=next(n['id'] for n in nodes if n['name']=='Body 2')
        cls.table=next(n['id'] for n in nodes if n['type']=='table')
        cls.chart=next(n['id'] for n in nodes if n['type']=='chart')
        unlocked={cls.body,cls.table,cls.chart}
        selection={'schema_version':1,'confirmed':True,'source_sha256':inspect.sha(cls.source),'report_sha256':inspect.sha(cls.report),'editable_pages':[2],
                   'protected_objects':[n['id'] for p in report['pages'] for n in inspect.flatten(p['objects']) if n['id'] not in unlocked]}
        cls.selection=cls.out/'selection.json';inspect.write_json(cls.selection,selection)
        inspect.confirm(cls.source,cls.report,cls.selection)
        cls.protection=cls.out/'protection.json'
        cls.mapping={'confirmed':True,'source_sha256':inspect.sha(cls.source),'report_sha256':inspect.sha(cls.report),'protection_sha256':inspect.sha(cls.protection),
                     'changes':[{'id':cls.body,'type':'text','expected':'Editable public content','value':'Updated public month'},
                                {'id':cls.table,'type':'table','row':1,'column':1,'expected':'120','value':'150'},
                                {'id':cls.chart,'type':'chart','expected':[80,120],'value':[100,150]}]}

    def test_updates_native_values_and_preserves_other_parts(self):
        mapping=self.out/'mapping.json';inspect.write_json(mapping,self.mapping)
        output=self.out/'updated.pptx'
        result=edit.apply(self.source,self.report,self.protection,mapping,output)
        self.assertEqual(result['page_count'],3)
        after=inspect.inspect(output)
        nodes=list(inspect.flatten(after['pages'][1]['objects']))
        self.assertTrue(any(n['text']==['Updated public month'] for n in nodes))
        self.assertTrue(any(n.get('cells',[[]])[-1][-1:] == ['150'] for n in nodes))
        self.assertTrue(any(n.get('series') and n['series'][0]['values']==[100.0,150.0] for n in nodes))
        with ZipFile(self.source) as a,ZipFile(output) as b:
            changed={n for n in a.namelist() if a.read(n)!=b.read(n)}
            self.assertEqual(changed,set(result['changed_parts']))
            from lxml import etree
            old_slide = edit.xml(a.read('ppt/slides/slide2.xml'))
            new_slide = edit.xml(b.read('ppt/slides/slide2.xml'))
            self.assertEqual(etree.tostring(old_slide.find('p:timing', edit.NS)), etree.tostring(new_slide.find('p:timing', edit.NS)))
            for n in ['ppt/slides/slide1.xml','ppt/slides/slide3.xml','ppt/notesSlides/notesSlide2.xml','ppt/slides/_rels/slide2.xml.rels']:
                self.assertEqual(a.read(n),b.read(n))
        with self.assertRaises(FileExistsError):edit.apply(self.source,self.report,self.protection,mapping,output)
        self.assertEqual(inspect.sha(self.source),self.mapping['source_sha256'])

    def test_real_powerpoint_old_and_new_and_preserved_pages(self):
        from PIL import Image
        mapping = self.out / "real-mapping.json"
        inspect.write_json(mapping, self.mapping)
        mapping_spec = importlib.util.spec_from_file_location("mapping", ROOT / "scripts/adapters/native-edit/mapping.py")
        mapping_module = importlib.util.module_from_spec(mapping_spec)
        mapping_spec.loader.exec_module(mapping_module)
        view = self.out / "mapping.html"
        mapping_module.build(self.report, self.protection, view)
        from doctor import inspect_environment
        env = inspect_environment()
        browser = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        process = subprocess.run([env["node"]["executable"], str(ROOT / "tests/e2e/native_edit_browser.cjs"),
                                  env["node"]["packages"]["playwright"]["path"], browser, str(view), str(self.out)],
                                 capture_output=True, text=True, timeout=45)
        self.assertEqual(process.returncode, 0, process.stderr)
        mapping = self.out / "browser-mapping.json"
        output = self.out / "real-updated.pptx"
        edit.apply(self.source, self.report, self.protection, mapping, output)
        reports = []
        for index, source in enumerate((self.source, output)):
            code, report = inspect.run_worker(source, self.out / f"render-{index}")
            self.assertEqual(code, 0, json.dumps(report, ensure_ascii=False))
            self.assertEqual(report["slide_count"], 3)
            reports.append(report)
        self.assertIn("Updated public month", reports[1]["slides"][1]["texts"])
        self.assertIn("150", reports[1]["slides"][1]["table_cells"])
        self.assertEqual(reports[1]["slides"][1]["chart_values"], [100,150])
        for number in (1,3):
            a = next((self.out / "render-0").glob(f"*{number}.PNG"))
            b = next((self.out / "render-1").glob(f"*{number}.PNG"))
            with Image.open(a) as old, Image.open(b) as new:
                self.assertEqual(old.tobytes(), new.tobytes())

    def test_template_descriptor_requires_approval_and_omits_business_content(self):
        module_spec = importlib.util.spec_from_file_location("save_template", ROOT / "scripts/adapters/native-edit/save_template.py")
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        approval = self.out / "template-approval-browser.json"
        self.assertTrue(approval.is_file(), "Template approval must come from the real browser")
        target = ROOT / "templates/native" / (BASE.name + ".json")
        try:
            module.save(self.source, self.report, approval, target)
            data = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(data["kind"], "layout_descriptor")
            self.assertEqual(len(data["pages"]), 3)
            for page in data["pages"]:
                for item in page["objects"]:
                    self.assertEqual(set(item), {"type", "geometry_emu", "fonts"})
            with self.assertRaises(FileExistsError): module.save(self.source, self.report, approval, target)
        finally:
            target.unlink(missing_ok=True)

    def test_bad_mapping_leaves_existing_output_and_source_unchanged(self):
        old=self.out/'old.pptx';old.write_bytes(self.source.read_bytes())
        for kind in ['unconfirmed','protected','expected','source']:
            data=copy.deepcopy(self.mapping)
            if kind=='unconfirmed':data['confirmed']=False
            elif kind=='source':data['source_sha256']='0'*64
            elif kind=='expected':data['changes'][0]['expected']='not existing'
            else:data['changes'][0]['id']=data['changes'][0]['id'].replace('slide2','slide1')
            mapping=self.out/'bad.json';inspect.write_json(mapping,data)
            target=self.out/(kind+'.pptx')
            with self.assertRaises(ValueError):edit.apply(self.source,self.report,self.protection,mapping,target)
            self.assertFalse(target.exists())
            self.assertEqual(inspect.sha(old),self.mapping['source_sha256'])


if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(EditJourney)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    print(BASE)
    raise SystemExit(0 if result.wasSuccessful() else 1)
