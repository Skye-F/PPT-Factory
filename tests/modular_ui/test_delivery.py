"""Current 24-class delivery and actual editable text/chart/table proof using public inputs."""
import copy
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest
from zipfile import ZipFile
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'scripts/workflow'))
from modular_ui.deck import design_seed,STYLE_ID
from modular_ui.showcase import registry,CONFIG
from modular_ui.qa import inspect as delivery_qa
from modular_ui.identities import normalize
from modular_ui.run import run_worker
from state import TaskStore
from approved import digest,write_json
from doctor import inspect_environment
RUN=ROOT/'tests/e2e/output'/('modular-delivery-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))


def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):RUN.mkdir(parents=True,exist_ok=False);cls.environment=inspect_environment()

    def test_01_full_native_library_from_task_to_exact_file_and_actual_browser(self):
        policy=json.loads((CONFIG/'layouts.json').read_text(encoding='utf-8'));entries={v['component']:v for v in policy['entries']};slides=[]
        for c in registry():
            for variant in c['variants']:
                entry=entries[c['id']];slides.append({'id':c['id']+'-'+variant,'title':c['name']+' · '+entry['variant_names'][variant],'page_type':'full-result' if c['id']=='full-result' else entry['page_types'][0],'logic':entry['logic'],'variant':variant,'data':copy.deepcopy(c['example']),
                    'notes':'公开原生组件展示。文字、常规形状、数据图表和表格为原生对象；图像与视频为独立媒体。内部测试确认不代表用户业务稿批准。','sources':['PPT-Factory原创公开组件与素材；非企业数据']})
        self.assertEqual(len(slides),48);deck={'title':'Modular UI Slides · 24类组件展示','brand':'PPT-Factory · 原生组件展示','slides':slides};design,_=design_seed(deck);store=TaskStore(RUN/'tasks');state=store.create('library','公开24类组件交付回归','组件使用者')
        for section,data in [('content',{'deck':deck})]:state=store.mutate('library',state['revision'],'confirm',{'section':section,'data':data,'evidence':'自动化公开展示范围确认，不代表用户业务批准'})
        state=store.mutate('library',state['revision'],'select',{'resource_id':STYLE_ID,'fingerprint':design['library_fingerprint']});state=store.mutate('library',state['revision'],'confirm',{'section':'design','data':{'spec':design},'evidence':'自动化无品牌示例风格确认；未来文稿仍按其模板'})
        command=[sys.executable,str(ROOT/'scripts/modular_ui/run.py'),'prepare','--workspace',str(store.workspace),'--task-id','library','--expected-revision',str(state['revision']),'--run-id','showcase'];r=subprocess.run(command,capture_output=True,timeout=150);(RUN/'prepare.log').write_bytes(r.stdout+r.stderr);self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        prepared=json.loads(r.stdout);directory=store.directory('library');path=directory/prepared['manifest']['path'];manifest=json.loads(path.read_text(encoding='utf-8'));self.assertEqual(manifest['slide_count'],49)
        report=delivery_qa(path.with_name('scene.json'),directory/manifest['candidate']['path'],path.parent/'render/readback.json',RUN/'structural-qa');self.assertEqual(report['pages'],49);self.assertEqual(report['native_media']['native_charts'],2);self.assertEqual(report['native_media']['native_tables'],2);self.assertEqual(report['native_media']['video_objects'],2)
        state=store.read('library');state=store.mutate('library',state['revision'],'confirm',{'section':'preview','data':prepared['preview_confirmation'],'evidence':'自动化固定预览夹具确认，独立视觉复核另外记录'})
        command=[sys.executable,str(ROOT/'scripts/modular_ui/run.py'),'generate','--workspace',str(store.workspace),'--task-id','library','--expected-revision',str(state['revision']),'--run-id','reference'];r=subprocess.run(command,capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stdout+r.stderr);generated=json.loads(r.stdout);self.assertEqual(generated['sha256'],manifest['candidate']['sha256'])
        qa=RUN/'browser';qa.mkdir();r=subprocess.run([self.environment['node']['executable'],str(ROOT/'tests/modular_ui/check_relations.cjs'),self.environment['node']['packages']['playwright']['path'],'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',str(path.with_name('preview.html')),str(qa)],capture_output=True,timeout=90);(qa/'browser.log').write_bytes(r.stdout+r.stderr);self.assertEqual(r.returncode,0,r.stderr)
        type(self).main={'manifest':str(path),'candidate':generated['output'],'qa':report};write_json(RUN/'delivery.json',type(self).main)

    def test_02_qa_rejects_unrelated_host_evidence(self):
        self.assertTrue(hasattr(type(self),'main'));path=Path(self.main['manifest']);manifest=json.loads(path.read_text(encoding='utf-8'));report=json.loads((path.parent/'render/readback.json').read_text(encoding='utf-8'));report['source_sha256']='0'*64;forged=RUN/'unrelated-render.json';write_json(forged,report)
        with self.assertRaisesRegex(ValueError,'exact candidate'):delivery_qa(path.with_name('scene.json'),Path(self.main['candidate']),forged,RUN/'rejected-qa')
        self.assertFalse((RUN/'rejected-qa').exists())

    def test_03_real_native_text_chart_and_table_edits(self):
        self.assertTrue(hasattr(type(self),'main'));scene=json.loads(Path(self.main['manifest']).with_name('scene.json').read_text(encoding='utf-8'));selected=[]
        for kind in ('concept-card','data-chart','comparison-table'):selected.append(copy.deepcopy(next(p for p in scene['slides'] if p['component']==kind)))
        smoke={**scene,'slides':selected,'title':'原生可编辑性抽查'};target=RUN/'editability';target.mkdir();write_json(target/'scene.json',smoke);source=target/'candidate.pptx';r=subprocess.run([self.environment['node']['executable'],str(ROOT/'scripts/modular_ui/native.cjs'),self.environment['node']['packages']['pptxgenjs']['path'],str(target/'scene.json'),str(source)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr);write_json(target/'native-identities.json',normalize(source,smoke))
        inspector=load_module('m5_inspector',ROOT/'scripts/native/inspect.py');editor=load_module('m5_native_editor',ROOT/'scripts/adapters/native-edit/run.py');inspector.build(source,target/'inspection');report_path=target/'inspection/report.json';report=json.loads(report_path.read_text(encoding='utf-8'))
        text=next(n for n in inspector.flatten(report['pages'][0]['objects']) if n.get('text')==['目标']);chart=next(n for n in inspector.flatten(report['pages'][1]['objects']) if n['type']=='chart');table=next(n for n in inspector.flatten(report['pages'][2]['objects']) if n['type']=='table');unlocked={text['id'],chart['id'],table['id']}
        selection={'schema_version':1,'confirmed':True,'source_sha256':digest(source),'report_sha256':digest(report_path),'editable_pages':[1,2,3],'protected_objects':[n['id'] for p in report['pages'] for n in inspector.flatten(p['objects']) if n['id'] not in unlocked]};write_json(target/'selection.json',selection);inspector.confirm(source,report_path,target/'selection.json');protection=target/'inspection/protection.json'
        mapping={'confirmed':True,'source_sha256':digest(source),'report_sha256':digest(report_path),'protection_sha256':digest(protection),'changes':[{'id':text['id'],'type':'text','expected':'目标','value':'聚焦'},{'id':chart['id'],'type':'chart','expected':[24,40,32,52],'value':[24.5,40.25,32.125,52.75]},{'id':table['id'],'type':'table','row':1,'column':1,'expected':'一页对照','value':'同页比较'}]};write_json(target/'mapping.json',mapping);updated=target/'edited.pptx';result=editor.apply(source,report_path,protection,target/'mapping.json',updated);self.assertEqual(digest(source),selection['source_sha256'])
        after=inspector.inspect(updated);self.assertTrue(any(n.get('text')==['聚焦'] for n in inspector.flatten(after['pages'][0]['objects'])));self.assertEqual(next(n['series'][0]['values'] for n in inspector.flatten(after['pages'][1]['objects']) if n['type']=='chart'),[24.5,40.25,32.125,52.75]);self.assertEqual(next(n['cells'][1][1] for n in inspector.flatten(after['pages'][2]['objects']) if n['type']=='table'),'同页比较')
        code,host=run_worker(updated,target/'render');self.assertEqual(code,0,host);self.assertEqual(host['slides'][1]['chart_values'],[24.5,40.25,32.125,52.75]);self.assertIn('同页比较',host['slides'][2]['table_cells']);self.assertIn('聚焦',host['slides'][0]['texts']);self.assertFalse(any(m['overflow'] for p in host['slides'] for m in p['measurements']))
        write_json(target/'result.json',{'status':'native_editability_verified','source_sha256':digest(source),'edited_sha256':digest(updated),'changed_parts':result['changed_parts'],'pages':3,'actual_host_values':host['slides'][1]['chart_values'],'scope':'scratch editability proof; regenerated content/preview and refreshed semantic notes are needed before an edited business delivery'})

    def test_04_qa_rejects_missing_or_duplicate_page_and_measurement_evidence(self):
        self.assertTrue(hasattr(type(self),'main'));path=Path(self.main['manifest']);original=json.loads((path.parent/'render/readback.json').read_text(encoding='utf-8'))
        cases={}
        bad=copy.deepcopy(original);bad['slides']=[];cases['no-pages']=bad
        bad=copy.deepcopy(original);bad['slides'][-1]=copy.deepcopy(bad['slides'][0]);cases['duplicate-page']=bad
        bad=copy.deepcopy(original);bad['slides'][0]['measurements']=[];cases['no-measurements']=bad
        bad=copy.deepcopy(original);bad['slides'][0]['measurements'][0]['text']='unrelated';cases['wrong-text']=bad
        bad=copy.deepcopy(original);bad['slides'][0]['measurements'][0].pop('bound_height');cases['missing-geometry']=bad
        for name,bad in cases.items():
            with self.subTest(name=name):
                file=path.parent/(name+'.json');write_json(file,bad);target=RUN/('rejected-'+name)
                with self.assertRaises(ValueError):delivery_qa(path.with_name('scene.json'),Path(self.main['candidate']),file,target)
                self.assertFalse(target.exists())


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Delivery));RUN.mkdir(parents=True,exist_ok=True);write_json(RUN/'tests.json',{'stage':'R02-M5','tests':result.testsRun,'passed':result.wasSuccessful(),'exit_code':0 if result.wasSuccessful() else 1,'run':str(RUN),'visual':'separate','host':'actual PowerPoint; not WorkBuddy'});print(RUN);raise SystemExit(not result.wasSuccessful())
