"""Deterministic source-bound English/Korean round-trip and rejection tests."""
import copy
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import unittest
from zipfile import ZipFile
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches,Pt

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('localizer',ROOT/'scripts/localization/run.py')
localizer=importlib.util.module_from_spec(spec);spec.loader.exec_module(localizer)
OUTPUT=ROOT/'tests/e2e/output'/('localization-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
TERMS={'schema_version':1,'confirmed':True,'entries':[{'source':'经营计划','en':'Operating Plan','ko':'경영 계획'},
      {'source':'服务','en':'services','ko':'서비스'},{'source':'预算','en':'Budget','ko':'예산'},{'source':'不减少','en':'will not be reduced','ko':'줄이지 않습니다'}],
      'protected_literals':['FACTORY DEMO','Q1','Q2']}
TEXT={
 '经营计划':('Operating Plan','경영 계획'),
 '预算为120 CNY，服务不减少。':('Budget: 120 CNY. The services will not be reduced.','예산은 120 CNY이며 서비스는 줄이지 않습니다.'),
 '项目':('Item','항목'),'金额(CNY)':('Amount (CNY)','금액(CNY)'),
 '服务':('services','서비스'),'120':('120','120'),
 '预算':('Budget','예산'),'季度预算120 CNY。':('Quarterly Budget: 120 CNY.','분기 예산은 120 CNY입니다.')}


class LocalizationJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        cls.source=OUTPUT/'public-zh.pptx'
        deck=Presentation();deck.slide_width=Inches(13.333);deck.slide_height=Inches(7.5)
        for n in range(3):
            slide=deck.slides.add_slide(deck.slide_layouts[6])
            for y,text,size in [(.2,'FACTORY DEMO',12),(1,'经营计划',28),(2,'预算为120 CNY，服务不减少。',20)]:
                box=slide.shapes.add_textbox(Inches(.6),Inches(y),Inches(12),Inches(.8));box.text=text
                for run in box.text_frame.paragraphs[0].runs:run.font.size=Pt(size)
            table=slide.shapes.add_table(2,2,Inches(.6),Inches(3.2),Inches(4),Inches(1.5)).table
            for row,values in enumerate([['项目','金额(CNY)'],['服务','120']]):
                for col,value in enumerate(values):table.cell(row,col).text=value
            data=CategoryChartData();data.categories=['Q1','Q2'];data.add_series('预算',[80,120])
            slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(5),Inches(3),Inches(7),Inches(3),data)
            slide.notes_slide.notes_text_frame.text='季度预算120 CNY。'
        deck.save(cls.source)
        cls.glossary=OUTPUT/'glossary.json';localizer.inspector.write_json(cls.glossary,TERMS)
        cls.request=OUTPUT/'request.json'
        cls.units=localizer.extract(cls.source,cls.glossary,cls.request)
        cls.bundle={'confirmed':True,'source_sha256':localizer.inspector.sha(cls.source),
                    'request_sha256':localizer.inspector.sha(cls.request),'translations':{}}
        for lang,index in [('en',0),('ko',1)]:
            cls.bundle['translations'][lang]={u['id']:[TEXT[u['source']][index]] for u in cls.units['units']}
        cls.bundle_path=OUTPUT/'bundle.json';localizer.inspector.write_json(cls.bundle_path,cls.bundle)

    def test_two_languages_keep_native_data_brand_and_source(self):
        before=localizer.inspector.sha(self.source)
        for lang in ['en','ko']:
            output=OUTPUT/f'public-{lang}.pptx'
            localizer.apply(self.source,self.request,self.glossary,self.bundle_path,lang,output)
            deck=Presentation(output)
            self.assertEqual(len(deck.slides),3)
            for slide in deck.slides:
                texts=[s.text for s in slide.shapes if s.has_text_frame]
                self.assertIn('FACTORY DEMO',texts)
                self.assertIn(TEXT['经营计划'][0 if lang=='en' else 1],texts)
                chart=next(s.chart for s in slide.shapes if s.has_chart)
                self.assertEqual(list(chart.series[0].values),[80.0,120.0])
                self.assertEqual(chart.series[0].name,TEXT['预算'][0 if lang=='en' else 1])
                self.assertIn('120',slide.notes_slide.notes_text_frame.text)
            with ZipFile(self.source) as a,ZipFile(output) as b:
                from openpyxl import load_workbook
                from io import BytesIO
                workbooks = [name for name in b.namelist() if name.startswith('ppt/embeddings/') and name.endswith('.xlsx')]
                self.assertEqual(len(workbooks),3)
                for name in workbooks:
                    book = load_workbook(BytesIO(b.read(name)))
                    self.assertEqual(book.active['B1'].value,TEXT['预算'][0 if lang=='en' else 1])
                for name in a.namelist():
                    if name.startswith(('ppt/slideMasters/','ppt/slideLayouts/','ppt/theme/')):
                        self.assertEqual(a.read(name),b.read(name))
            with self.assertRaises(FileExistsError):localizer.apply(self.source,self.request,self.glossary,self.bundle_path,lang,output)
        self.assertEqual(localizer.inspector.sha(self.source),before)

    def test_missing_numbers_terms_and_placeholders_fail_before_output(self):
        identity=next(u['id'] for u in self.units['units'] if '不减少' in u['source'])
        for kind in ['missing','number','term','placeholder','approval','negation','unit']:
            bundle=copy.deepcopy(self.bundle)
            if kind=='missing':del bundle['translations']['en'][identity]
            elif kind=='unit':bundle['translations']['en'][identity]=['Budget: 120. The services will not be reduced.']
            elif kind=='number':bundle['translations']['en'][identity]=['Budget 999 CNY services']
            elif kind=='term':bundle['translations']['en'][identity]=['120 CNY']
            elif kind=='negation':bundle['translations']['en'][identity]=['Budget 120 CNY services will be reduced']
            elif kind=='placeholder':bundle['translations']['en'][identity]=['Budget 120 CNY services __TERM_1']
            else:bundle['confirmed']=False
            path=OUTPUT/f'{kind}.json';localizer.inspector.write_json(path,bundle)
            output=OUTPUT/f'{kind}.pptx'
            with self.subTest(kind=kind),self.assertRaises(ValueError):localizer.apply(self.source,self.request,self.glossary,path,'en',output)
            self.assertFalse(output.exists())

    def test_glossary_save_requires_confirmation_and_private_explicit_output(self):
        invalid = OUTPUT / "unconfirmed-glossary.json"
        localizer.inspector.write_json(invalid, {**TERMS, "confirmed": False})
        with self.assertRaises(Exception): localizer.glossary(invalid)
        destination = OUTPUT / "saved-terms.json"
        result = subprocess.run([sys.executable, str(ROOT / "scripts/localization/run.py"), "save-glossary",
                                 "--glossary", str(self.glossary), "--output", str(destination)],
                                 capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), TERMS)
        amended = copy.deepcopy(TERMS)
        amended["entries"][0]["en"] = "Approved Corporate Plan"
        path = OUTPUT / "amended-terms.json"
        localizer.inspector.write_json(path, amended)
        with self.assertRaises(ValueError):
            localizer.apply(self.source,self.request,path,self.bundle_path,'en',OUTPUT/'stale-terms.pptx')
        self.assertFalse((OUTPUT/'stale-terms.pptx').exists())

    def test_quarter_normalization_keeps_numeric_meaning(self):
        localizer.verify_quarters('第二季度完成率80%。','2분기 완료율은 80%입니다.')
        localizer.verify_quarters('第二季度完成率80%。','The completion rate reaches 80% in the second quarter.')
        with self.assertRaises(ValueError): localizer.verify_quarters('第二季度','Q4')
        with self.assertRaises(ValueError): localizer.verify_quarters('Q1','Q2')
        self.assertEqual(localizer.numeric_tokens('第二季度80%'),['80%'])

    def test_real_powerpoint_two_language_render_and_readback(self):
        for lang in ['en','ko']:
            output=OUTPUT/f'render-{lang}.pptx'
            localizer.apply(self.source,self.request,self.glossary,self.bundle_path,lang,output)
            code,report=localizer.inspector.run_worker(output,OUTPUT/f'{lang}-render')
            self.assertEqual(code,0,json.dumps(report,ensure_ascii=False))
            self.assertEqual(report['slide_count'],3)
            self.assertEqual(report['slides'][0]['chart_values'],[80,120])
            self.assertIn(TEXT['经营计划'][0 if lang=='en' else 1],report['slides'][0]['texts'])


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(LocalizationJourney))
    localizer.inspector.write_json(OUTPUT/'result.json',{'stage':'S09','passed':result.wasSuccessful(),'tests':result.testsRun,'output':str(OUTPUT),'language_test_kind':'fixed_public_translation_fixture','real_online_model':'not_run'})
    print(OUTPUT)
    raise SystemExit(0 if result.wasSuccessful() else 1)
