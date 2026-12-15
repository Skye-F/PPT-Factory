"""Confirmed opt-in content, adaptive layouts and the real prepare/approval/copy boundary."""
import copy
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
import zipfile
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/modular_ui'));sys.path.insert(0,str(ROOT/'scripts/workflow'))
from state import TaskStore,new_state
from deck import compose,design_seed,library_fingerprint,STYLE_ID
from showcase import registry
from template import palette_from_template
spec=importlib.util.spec_from_file_location('modular_adapter',ROOT/'scripts/modular_ui/run.py');adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
RUN=ROOT/'tests/e2e/output'/('modular-deck-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))
POLICY=json.loads((ROOT/'design-systems/modular-ui/layouts.json').read_text(encoding='utf-8'))
SPECS={c['id']:c for c in registry()}


def slide(kind,index=1):
    entry=next(e for e in POLICY['entries'] if e['component']==kind)
    return {'id':'page-'+str(index),'title':SPECS[kind]['name'],'page_type':'full-result' if kind=='full-result' else entry['page_types'][0],'logic':entry['logic'],'data':copy.deepcopy(SPECS[kind]['example']),'notes':'自动化公开材料回归，不代表业务效果或真实用户批准。','sources':['PPT-Factory原创公开结构与素材']}


def state_for(pages):
    state=new_state('model-test','自动化布局验证');deck={'title':'公开组件布局验证','brand':'PPT-Factory 公开验证','slides':pages};design,_=design_seed(deck)
    state['selection']={'resource_id':STYLE_ID,'fingerprint':design['library_fingerprint']};state['confirmations']={'content':{'data':{'deck':deck}},'design':{'data':{'spec':design}}};return state


class DeckJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):RUN.mkdir(parents=True,exist_ok=False)

    def test_01_all_logic_and_brand_fields(self):
        state=state_for([slide(c['id'],i+1) for i,c in enumerate(registry())]);scene=compose(state)
        self.assertEqual(len(scene['decisions']),24);self.assertEqual(len(scene['slides']),25)
        self.assertEqual({p['page_type'] for p in state['confirmations']['content']['data']['deck']['slides']},set(POLICY['page_types']))
        for page in scene['slides']:
            self.assertIn('PPT-Factory 公开验证',[n['value'] for n in page['elements'] if n['type']=='text']);self.assertEqual(page['notes'],'自动化公开材料回归，不代表业务效果或真实用户批准。');self.assertTrue(page['sources'])
        bad=copy.deepcopy(state);bad['confirmations']['design']['data']['spec']['style']='default'
        with self.assertRaises(ValueError):compose(bad)
        bad=copy.deepcopy(state);bad['confirmations']['content']['data']['deck']['brand']=' '
        with self.assertRaises(ValueError):compose(bad)
        bad=copy.deepcopy(state);bad['selection']['fingerprint']='0'*64
        with self.assertRaises(ValueError):compose(bad)

    def test_02_ambiguity_explicit_override_and_density(self):
        s=slide('data-chart');s.pop('logic');state=state_for([s])
        with self.assertRaisesRegex(ValueError,'candidates'):compose(state)
        state['confirmations']['design']['data']['spec']['layouts']={'page-1':{'component':'data-chart','variant':'line'}}
        scene=compose(state);self.assertEqual(scene['decisions'][0]['variant'],'line')
        for value in [{'variant':'unknown'},{'component':''},{'irrelevant':'x'}]:
            state['confirmations']['design']['data']['spec']['layouts']={'page-1':value}
            with self.assertRaises(ValueError):compose(state)
        dense=slide('timeline');dense['data']['events']=[{'date':d,'label':n} for d,n in [('2027-01-01','A'),('2027-01-02','B'),('2027-12-31','C')]]
        state=state_for([dense]);scene=compose(state);self.assertEqual(scene['decisions'][0]['variant'],'vertical');self.assertEqual(len(scene['decisions'][0]['rejected_layouts']),1)
        state['confirmations']['design']['data']['spec']['layouts']={'page-1':{'variant':'horizontal'}}
        with self.assertRaisesRegex(ValueError,'dense'):compose(state)
        table=slide('comparison-table');table['data']['highlight_row']=20
        with self.assertRaisesRegex(ValueError,'Highlight row'):compose(state_for([table]))

    def test_03_asset_and_template_pinning(self):
        path=RUN/'selected.png';shutil.copyfile(ROOT/'examples/modular-ui/assets/before.png',path)
        s=slide('full-result');s['data']['image']=path.relative_to(ROOT).as_posix();state=state_for([s]);compose(state)
        shutil.copyfile(ROOT/'examples/modular-ui/assets/after.png',path)
        with self.assertRaisesRegex(ValueError,'asset_bindings'):compose(state)
        from pptx import Presentation
        template=RUN/'template.pptx';Presentation().save(template)
        design={'path':template.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(template.read_bytes()).hexdigest(),'roles':{'ink':'dk1','paper':'lt1','surface':'lt2','knowledge':'accent1','execution':'accent2','notice':'accent3'}}
        colors,evidence=palette_from_template(design);self.assertEqual(colors['ink'],'#000000');self.assertEqual(colors['paper'],'#FFFFFF');self.assertEqual(evidence['sha256'],design['sha256'])
        design['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'changed'):palette_from_template(design)
        design['sha256']=hashlib.sha256(template.read_bytes()).hexdigest()
        with zipfile.ZipFile(template,'a') as archive:archive.writestr('ppt/theme/theme2.xml',archive.read('ppt/theme/theme1.xml'))
        design['sha256']=hashlib.sha256(template.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError,'Multiple'):palette_from_template(design)
        design['theme']='ppt/theme/theme1.xml';palette_from_template(design)
        from xml.etree import ElementTree as ET
        transformed=RUN/'transformed-template.pptx'
        with zipfile.ZipFile(template) as source,zipfile.ZipFile(transformed,'w') as target:
            for name in source.namelist():
                payload=source.read(name)
                if name=='ppt/theme/theme1.xml':
                    tree=ET.fromstring(payload);color=tree.find('.//{http://schemas.openxmlformats.org/drawingml/2006/main}accent1')[0];ET.SubElement(color,'{http://schemas.openxmlformats.org/drawingml/2006/main}lumMod',{'val':'50000'});payload=ET.tostring(tree)
                target.writestr(name,payload)
        design.update(path=transformed.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(transformed.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError,'transforms'):palette_from_template(design)
        code="import sys;sys.path.insert(0,'scripts/adapters/pptxgenjs');import scene;old=scene.__file__;sys.path.insert(0,'scripts/modular_ui');import deck;assert scene.__file__==old;from modular_ui.scene import Page;assert callable(Page)"
        result=subprocess.run([sys.executable,'-c',code],cwd=ROOT,capture_output=True,timeout=20);self.assertEqual(result.returncode,0,result.stderr)

    def cli(self,action,task,run=None,html_only=False,expect=0):
        command=[sys.executable,str(ROOT/'scripts/modular_ui/run.py'),action,'--workspace',str(self.store.workspace),'--task-id',task]
        if action!='inspect':command+=['--expected-revision',str(self.store.read(task)['revision']),'--run-id',run]
        if html_only:command+=['--html-only']
        result=subprocess.run(command,capture_output=True,timeout=120);self.assertEqual(result.returncode,expect,result.stdout+result.stderr);return json.loads(result.stdout)

    def setup_task(self,task):
        self.store=TaskStore(RUN/'tasks');state=self.store.create(task,'自动化五类公开页面验证','非业务回归')
        pages=[slide(kind,i+1) for i,kind in enumerate(['concept-card','interface-annotation','before-after','full-result','data-chart'])]
        deck={'title':'五类页面回归','brand':'公开验证品牌','slides':pages}
        state=self.store.mutate(task,state['revision'],'confirm',{'section':'content','data':{'deck':deck},'evidence':'自动化夹具确认，不代表真实用户批准'})
        inspected=self.cli('inspect',task);design=inspected['suggested_design'];state=self.store.mutate(task,state['revision'],'select',{'resource_id':STYLE_ID,'fingerprint':design['library_fingerprint']})
        return self.store.mutate(task,state['revision'],'confirm',{'section':'design','data':{'spec':design},'evidence':'自动化夹具设计确认，不代表真实用户批准'})

    def test_04_guards_preserve_receipts_and_approved_copy(self):
        state=self.setup_task('guards');prepared=self.cli('prepare','guards','exploration',html_only=True);state=self.store.read('guards');directory=self.store.directory('guards');manifest_path=directory/prepared['manifest']['path'];manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
        self.assertEqual(manifest['render_status'],'not_run');state=self.store.mutate('guards',state['revision'],'confirm',{'section':'preview','data':prepared['preview_confirmation'],'evidence':'自动化探索确认，真实渲染仍未通过'})
        self.cli('generate','guards','blocked-html',expect=1)
        # Synthetic deterministic gate test only; this state is never persisted as host acceptance.
        manifest['render_status']='passed';adapter.write_json(manifest_path,manifest);entry=adapter.output_entry(directory,manifest_path);state['runs']['exploration']['outputs'][-1]=entry;state['confirmations']['preview']['data']['manifest_sha256']=entry['sha256']
        for field,value in [('status','failed'),('capability','pptxgenjs:prepare')]:
            altered=copy.deepcopy(state);altered['runs']['exploration'][field]=value
            with self.assertRaisesRegex(ValueError,'prepare run'):adapter.generate(self.store,altered,'forgery')
        original_copy=shutil.copyfile;candidate=directory/manifest['candidate']['path']
        def race(source,destination):candidate.write_bytes(b'changed during copy');return original_copy(source,destination)
        with patch.object(self.store,'mutate',return_value=state),patch('approved.shutil.copyfile',side_effect=race):
            with self.assertRaisesRegex(ValueError,'Copied candidate'):adapter.generate(self.store,state,'race')
        self.assertFalse((directory/'pptx/race.pptx').exists())

    def test_05_real_prepare_browser_confirm_generate_and_invalidate(self):
        state=self.setup_task('real-flow');prepared=self.cli('prepare','real-flow','review');directory=self.store.directory('real-flow');manifest_path=directory/prepared['manifest']['path'];manifest=json.loads(manifest_path.read_text(encoding='utf-8'));self.assertEqual(manifest['slide_count'],6);self.assertEqual(manifest['render_status'],'passed')
        state=self.store.read('real-flow');state=self.store.mutate('real-flow',state['revision'],'confirm',{'section':'preview','data':prepared['preview_confirmation'],'evidence':'自动化夹具固定预览确认；实际用户视觉批准另外记录'})
        generated=self.cli('generate','real-flow','delivery');self.assertEqual(generated['sha256'],manifest['candidate']['sha256']);self.assertTrue(generated['same_as_preview']);self.assertTrue(self.cli('generate','real-flow','delivery')['reused'])
        from pptx import Presentation
        deck=Presentation(generated['output']);self.assertEqual(len(deck.slides),6)
        for page in deck.slides:self.assertTrue(any(s.has_text_frame and s.text=='公开验证品牌' for s in page.shapes))
        self.assertEqual(sum(s.has_chart for page in deck.slides for s in page.shapes),1)
        from doctor import inspect_environment
        env=inspect_environment();qa=RUN/'qa';qa.mkdir();command=[env['node']['executable'],str(ROOT/'tests/modular_ui/check_relations.cjs'),env['node']['packages']['playwright']['path'],'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',str(manifest_path.with_name('preview.html')),str(qa)]
        result=subprocess.run(command,capture_output=True,timeout=60);(qa/'browser.log').write_bytes(result.stdout+result.stderr);self.assertEqual(result.returncode,0,result.stderr)
        state=self.store.read('real-flow');changed=copy.deepcopy(state['confirmations']['content']['data']);changed['deck']['brand']='新确认品牌';state=self.store.mutate('real-flow',state['revision'],'confirm',{'section':'content','data':changed,'evidence':'自动化输入变化测试'})
        self.assertNotIn('design',state['confirmations']);self.assertNotIn('preview',state['confirmations']);self.cli('generate','real-flow','old-confirmation',expect=1)

    def test_06_failed_prepare_retry_preserves_inputs_and_evidence(self):
        state=self.setup_task('retry');directory=self.store.directory('retry')
        from doctor import inspect_environment
        environment=inspect_environment();failed=subprocess.CompletedProcess(['native'],1,stdout=b'',stderr=b'controlled native failure')
        with patch.object(adapter,'inspect_environment',return_value=environment),patch.object(adapter.subprocess,'run',return_value=failed):
            with self.assertRaisesRegex(RuntimeError,'Native renderer'):adapter.prepare(self.store,state,'recover',html_only=True)
        state=self.store.read('retry');self.assertEqual(state['runs']['recover']['status'],'failed');self.assertIn('content',state['confirmations']);self.assertIn('design',state['confirmations'])
        evidence=list((directory/'preview').glob('recover-*/failure.json'));self.assertEqual(len(evidence),1);before=evidence[0].read_bytes()
        retried=self.cli('prepare','retry','recover',html_only=True);self.assertEqual(retried['status'],'passed');self.assertEqual(evidence[0].read_bytes(),before)
        self.assertEqual(self.store.read('retry')['runs']['recover']['attempt'],2);self.assertTrue(self.cli('prepare','retry','recover',html_only=True)['reused'])


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(DeckJourney));RUN.mkdir(parents=True,exist_ok=True)
    (RUN/'tests.json').write_text(json.dumps({'stage':'R02-M3','tests':result.testsRun,'passed':result.wasSuccessful(),'exit_code':0 if result.wasSuccessful() else 1,'run':str(RUN),'confirmation_scope':'automated fixtures, not real user approval'},ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(RUN);raise SystemExit(not result.wasSuccessful())
