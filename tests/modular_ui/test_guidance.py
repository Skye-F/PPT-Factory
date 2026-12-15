"""One-question material guidance, actual visual options and user-directed revisions."""
import copy
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import unittest
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'scripts/workflow'))
from state import TaskStore
from modular_ui.actions import revise,style_cases,EXAMPLE_PALETTES
from modular_ui.deck import design_seed,STYLE_ID
from modular_ui.showcase import registry
from modular_ui.actions import sample_deck
from modular_ui.deck import compose
from modular_ui.palette import contrast
from state import new_state
RUN=ROOT/'tests/e2e/output'/('modular-guidance-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))
SPECS={s['id']:s for s in registry()}


def draft(kind='full-result'):
    return {'title':'公开演示规划','brand':'公开验证','slides':[{'id':'demo','title':SPECS[kind]['name'],'page_type':'data' if kind=='data-chart' else 'full-result','logic':'series' if kind=='data-chart' else 'showcase','data':copy.deepcopy(SPECS[kind]['example']),'notes':'自动化公开夹具，非业务或用户批准。','sources':['PPT-Factory原创公开素材']}]}


class Guidance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):RUN.mkdir(parents=True,exist_ok=False)

    def setUp(self):
        self.store=TaskStore(RUN/'tasks');self.task=self._testMethodName;self.state=self.store.create(self.task,'公开演示材料','办公同事')

    def guide(self,payload):
        payload={'intent':'materials','answers':{'purpose':'解释公开组件','desired_action':'看懂如何复用'},**payload};file=RUN/(self.task+'-guide-'+str(self.state['revision'])+'.json');file.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
        r=subprocess.run([sys.executable,str(ROOT/'scripts/workflow/state.py'),'--workspace',str(self.store.workspace),'guide','--task-id',self.task,'--expected-revision',str(self.state['revision']),'--data',str(file)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.state=self.store.read(self.task);result=next(e['guidance'] for e in reversed(self.state['history']) if e['event']=='guidance');self.assertLessEqual(len(result['questions']),1);return result

    def command(self,action,payload=None,run_id=None,expect=0):
        command=[sys.executable,str(ROOT/'scripts/modular_ui/actions.py'),action,'--workspace',str(self.store.workspace),'--task-id',self.task,'--expected-revision',str(self.store.read(self.task)['revision'])]
        if run_id:command+=['--run-id',run_id]
        if payload is not None:
            path=RUN/(self.task+'-'+str(self.store.read(self.task)['revision'])+'-'+str(expect)+'.json');path.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8');command+=['--payload',str(path)]
        r=subprocess.run(command,capture_output=True,timeout=90);self.assertEqual(r.returncode,expect,r.stdout+r.stderr);self.state=self.store.read(self.task);return json.loads(r.stdout)

    def test_01_missing_materials_resume_no_false_confirmation(self):
        deck=draft();deck['slides'][0]['data']['image']=None
        result=self.guide({'modular':{'draft':deck,'style':'known'}});self.assertEqual(len(result['questions']),1);self.assertEqual(result['modular']['missing'][0]['field'],'image');self.assertEqual(self.state['confirmations'],{})
        result=self.guide({'modular':{'draft':deck}});self.assertEqual(result['questions'],[]);self.assertTrue(result['modular']['missing'])
        result=self.guide({'modular':{'draft':draft(),'style':'known'}});self.assertEqual(result['questions'],[]);self.assertEqual(result['modular']['missing'],[]);self.assertEqual(result['modular']['recommendations'][0]['component'],'full-result');self.assertEqual(self.state['confirmations'],{})

    def test_02_decline_skip_reopen_and_known_style(self):
        result=self.guide({'choices':{'modular_ui':'declined'},'modular':{'draft':draft(),'style':'unknown'}});self.assertEqual(result['modular']['status'],'declined_not_recommended');self.assertEqual(result['questions'],[])
        result=self.guide({'requested_features':['modular_ui'],'modular':{'draft':draft(),'style':'unknown'}});self.assertEqual(len(result['questions']),1);self.assertTrue(result['modular']['style_preview_needed'])
        result=self.guide({'choices':{'modular_ui':'accepted','gallery':'declined'},'modular':{'draft':draft(),'style':'unknown'}});self.assertFalse(result['modular']['style_preview_needed']);self.assertEqual(result['questions'],[])
        result=self.guide({'modular':{'draft':draft(),'style':'known','skip_questions':True}});self.assertEqual(result['questions'],[]);self.assertFalse(result['modular']['style_preview_needed'])

    def test_03_actual_style_options_browser_and_reuse(self):
        result=self.command('styles',run_id='visual-options');self.assertEqual(len(result['options']),3);self.assertEqual(self.state['confirmations'],{});self.assertIsNone(self.state['selection']);index=self.store.directory(self.task)/result['index']['path'];self.assertTrue(index.is_file())
        self.assertTrue(self.command('styles',run_id='visual-options')['reused']);self.command('styles',{'palette':EXAMPLE_PALETTES[0][2]},run_id='visual-options',expect=1)
        from doctor import inspect_environment
        env=inspect_environment();qa=RUN/'qa';qa.mkdir();command=[env['node']['executable'],str(ROOT/'tests/modular_ui/check_styles.cjs'),env['node']['packages']['playwright']['path'],'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',str(index),str(qa)]
        r=subprocess.run(command,capture_output=True,timeout=90);(qa/'browser.log').write_bytes(r.stdout+r.stderr);self.assertEqual(r.returncode,0,r.stderr)

    def test_04_natural_instruction_revisions_invalidate_preview_and_persist(self):
        deck=draft('data-chart');design,_=design_seed(deck);self.state=self.store.mutate(self.task,self.state['revision'],'confirm',{'section':'content','data':{'deck':deck},'evidence':'自动化内容夹具确认'})
        self.state=self.store.mutate(self.task,self.state['revision'],'select',{'resource_id':STYLE_ID,'fingerprint':design['library_fingerprint']});design['palette']=EXAMPLE_PALETTES[2][2];self.state=self.store.mutate(self.task,self.state['revision'],'confirm',{'section':'design','data':{'spec':design},'evidence':'自动化暖色整稿确认'})
        cases=style_cases(self.state,{});self.assertEqual(len(cases),1);self.assertEqual(cases[0][2],EXAMPLE_PALETTES[2][2])
        for change in [{'kind':'chart','slide_id':'demo','chart_type':'line'},{'kind':'layout','slide_id':'demo','variant':'bar'},{'kind':'palette','roles':{'knowledge':'#347055'}}]:
            self.state=self.store.mutate(self.task,self.state['revision'],'confirm',{'section':'preview','data':{'synthetic_marker':'invalidation_only_no_host_claim'},'evidence':'自动化失效测试标记'})
            result=self.command('revise',{'change':change,'evidence':'自动化模拟用户明确改设计；非真实用户批准'});self.assertTrue(result['changed']);self.assertTrue(result['preview_invalidated']);self.assertNotIn('preview',self.state['confirmations'])
        before=(self.store.directory(self.task)/'state.json').read_bytes()
        self.command('revise',{'change':{'kind':'palette','roles':{'ink':'#FFFFFF','paper':'#FFFFFF'}},'evidence':'自动化非法对比度'},expect=1);self.assertEqual((self.store.directory(self.task)/'state.json').read_bytes(),before)
        self.command('revise',{'change':{'kind':'layout','slide_id':'missing','variant':'bar'},'evidence':'自动化越界页面'},expect=1);self.assertEqual((self.store.directory(self.task)/'state.json').read_bytes(),before)
        # The applied instruction must reach an actual rendered artifact, not only a config field.
        command=[sys.executable,str(ROOT/'scripts/modular_ui/run.py'),'prepare','--workspace',str(self.store.workspace),'--task-id',self.task,'--expected-revision',str(self.state['revision']),'--run-id','revised-artifact']
        r=subprocess.run(command,capture_output=True,timeout=120);self.assertEqual(r.returncode,0,r.stdout+r.stderr);prepared=json.loads(r.stdout);self.state=self.store.read(self.task);directory=self.store.directory(self.task);manifest_path=directory/prepared['manifest']['path'];manifest=json.loads(manifest_path.read_text(encoding='utf-8'));scene=json.loads(manifest_path.with_name('scene.json').read_text(encoding='utf-8'));host=json.loads((manifest_path.parent/'render/readback.json').read_text(encoding='utf-8'))
        self.assertEqual(scene['palette']['colors']['knowledge'],'#347055');self.assertEqual(scene['palette']['colors']['paper'],EXAMPLE_PALETTES[2][2]['paper']);self.assertEqual(host['slide_count'],1);self.assertEqual(host['slides'][0]['chart_values'],[24,40,32,52]);self.assertFalse(any(m['overflow'] for p in host['slides'] for m in p['measurements']))
        self.state=self.store.mutate(self.task,self.state['revision'],'confirm',{'section':'preview','data':prepared['preview_confirmation'],'evidence':'自动化回归固定渲染确认，不代表真实用户批准'})
        command=[sys.executable,str(ROOT/'scripts/modular_ui/run.py'),'generate','--workspace',str(self.store.workspace),'--task-id',self.task,'--expected-revision',str(self.state['revision']),'--run-id','revised-delivery'];r=subprocess.run(command,capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertEqual(json.loads(r.stdout)['sha256'],manifest['candidate']['sha256'])

    def test_05_new_style_selection_is_reused_and_invalid_data_stays_visible(self):
        first=self.guide({'modular':{'draft':draft(),'style':'unknown'}});self.assertTrue(first['modular']['style_preview_needed'])
        design,_=design_seed(draft());self.state=self.store.mutate(self.task,self.state['revision'],'select',{'resource_id':STYLE_ID,'fingerprint':design['library_fingerprint']})
        again=self.guide({'modular':{'draft':draft()}});self.assertFalse(again['modular']['style_preview_needed']);self.assertEqual(again['questions'],[])
        data=draft('data-chart');data['slides'][0]['data']['values']=[24,40,32];result=self.guide({'modular':{'draft':data}});self.assertTrue(result['modular']['missing']);self.assertEqual(result['modular']['missing'][0]['field'],'parameters')
        before=(self.store.directory(self.task)/'state.json').read_bytes();bad=draft();bad['slides'][0]['data']['image']='https://example.invalid/private.png'
        with self.assertRaises(ValueError):self.store.mutate(self.task,self.state['revision'],'guide',{'modular':{'draft':bad}})
        self.assertEqual((self.store.directory(self.task)/'state.json').read_bytes(),before)

    def test_06_dark_marker_native_regression(self):
        deck=sample_deck();design,_=design_seed(deck);design['palette']=EXAMPLE_PALETTES[1][2];state=new_state('dark-marker','公开深色标注回归');state['selection']={'resource_id':STYLE_ID,'fingerprint':design['library_fingerprint']};state['confirmations']={'content':{'data':{'deck':deck}},'design':{'data':{'spec':design}}};scene=compose(state);page=scene['slides'][1]
        original=next(n for n in page['elements'] if n['type']=='picture');marker=next(n for n in page['elements'] if n['type']=='text' and n['value']=='1' and original['x']<n['x']<original['x']+original['w'])
        substrate=next(n for n in page['elements'] if n['type']=='shape' and n['x']<=marker['x'] and n['y']<=marker['y'] and n['x']+n['w']>=marker['x']+marker['w'] and n['y']+n['h']>=marker['y']+marker['h'])
        self.assertGreaterEqual(contrast(marker['color'],substrate['fill']),4.5)
        target=RUN/'dark-native';target.mkdir();scene['slides']=[page];path=target/'scene.json';path.write_text(json.dumps(scene,ensure_ascii=False,indent=2),encoding='utf-8')
        from doctor import inspect_environment
        from modular_ui.run import run_worker
        from modular_ui.showcase import inspect_pptx
        env=inspect_environment();output=target/'candidate.pptx';r=subprocess.run([env['node']['executable'],str(ROOT/'scripts/modular_ui/native.cjs'),env['node']['packages']['pptxgenjs']['path'],str(path),str(output)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(len(inspect_pptx(output,scene)),1)
        code,report=run_worker(output,target/'render');self.assertEqual(code,0,report);self.assertEqual(report['slide_count'],1);self.assertFalse(any(m['overflow'] for p in report['slides'] for m in p['measurements']))

    def test_07_unconfirmed_draft_recovers_without_becoming_confirmation(self):
        pending=draft();pending['slides'][0]['data'].update(image=None,caption='未确认草稿唯一正文标记')
        first=self.guide({'modular':{'draft':pending,'style':'known'}});self.assertEqual(first['modular']['draft'],pending);self.assertEqual(self.state['confirmations'],{})
        resumed=self.guide({'modular':{}});self.assertEqual(len(resumed['modular']['recommendations']),1);self.assertEqual(resumed['modular']['draft_origin'],'recovered_unconfirmed_snapshot');self.assertTrue(resumed['modular']['missing']);self.assertNotIn('draft',resumed['modular']);self.assertIn('未确认草稿唯一正文标记',(self.store.directory(self.task)/'state.json').read_text(encoding='utf-8'))
        confirmed=draft();confirmed['slides'][0]['data']['caption']='正式确认的新内容';self.state=self.store.mutate(self.task,self.state['revision'],'confirm',{'section':'content','data':{'deck':confirmed},'evidence':'自动化确认内容替代旧草稿'})
        resumed=self.guide({'modular':{}});self.assertEqual(resumed['modular']['draft_origin'],'current_confirmed_content');self.assertEqual(resumed['modular']['missing'],[])
        revised=copy.deepcopy(confirmed);revised['slides'][0]['data']['image']=None;self.guide({'modular':{'draft':revised}});resumed=self.guide({'modular':{}});self.assertTrue(resumed['modular']['missing']);self.assertEqual(self.state['confirmations']['content']['data']['deck'],confirmed)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Guidance));RUN.mkdir(parents=True,exist_ok=True)
    (RUN/'tests.json').write_text(json.dumps({'stage':'R02-M4','tests':result.testsRun,'passed':result.wasSuccessful(),'exit_code':0 if result.wasSuccessful() else 1,'run':str(RUN),'host_scope':'CLI and actual local browser; not WorkBuddy or model understanding'},ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(RUN);raise SystemExit(not result.wasSuccessful())
