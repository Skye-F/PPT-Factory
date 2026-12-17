"""Four user routes into existing tools. Fixed public utterances/translations, never a host test."""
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
from PIL import Image
ROOT=Path(__file__).resolve().parents[2]
for part in ('scripts','scripts/workflow','scripts/adapters'):sys.path.insert(0,str(ROOT/part))
from state import TaskStore,fingerprint,StateConflict
from approved import digest,write_json
RUN=ROOT/'tests/e2e/output'/('entry-journeys-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))
EVIDENCE='公开自动化旅程夹具确认，不代表用户业务稿批准'
TEXT={
 '入门培训':('Getting Started','입문 교육'),
 '预算120 CNY，服务不减少。':('Budget: 120 CNY. Services will not be reduced.','예산은 120 CNY이며 서비스는 줄이지 않습니다.'),
 '确认流程':('Confirmation Process','확인 절차'),
 '先确认内容，再确认设计。':('Confirm content first, then confirm the design.','내용을 먼저 확인한 후 디자인을 확인합니다.'),
 '保留原稿':('Preserve the original','원본 보존'),'另存副本':('Save a separate copy','별도 사본 저장'),
 '预算对照':('Budget Comparison','예산 비교'),'公开示例，非业绩。':('Public example, not business results.','공개 예시이며 실제 실적이 아닙니다.'),
 '项目':('Item','항목'),'预算(CNY)':('Budget (CNY)','예산(CNY)'),'服务':('Services','서비스'),'120':('120','120'),
 '数据':('Data','데이터'),'Q1':('Q1','Q1'),'Q2':('Q2','Q2'),
 '内部测试，不代表真实业绩。':('Internal test, not actual business results.','내부 테스트이며 실제 실적을 나타내지 않습니다.')}


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path);result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


class FourRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        RUN.mkdir(parents=True,exist_ok=False);cls.store=TaskStore(RUN/'tasks');cls.author=module('entry_author','tests/e2e/test_authoring.py');cls.author.AuthoringJourney.setUpClass();cls.inspector=module('entry_inspect','scripts/native/inspect.py');cls.editor=module('entry_editor','scripts/adapters/native-edit/run.py');cls.localizer=module('entry_localizer','scripts/localization/run.py')

    def action(self,state,action,payload):return self.store.mutate(state['task_id'],state['revision'],action,payload)
    def guide(self,state,payload):
        state=self.action(state,'guide',payload);decision=next(e['guidance'] for e in reversed(state['history']) if e['event']=='guidance');self.assertLessEqual(len(decision['questions']),1);return state,decision
    def confirm(self,state,section,data):return self.action(state,'confirm',{'section':section,'data':data,'evidence':EVIDENCE})
    def no_overflow(self,host):
        self.assertEqual(host['status'],'passed');self.assertEqual(host['slide_count'],3);self.assertEqual(len(host['slides']),3);self.assertFalse(any(m['overflow'] for p in host['slides'] for m in p['measurements']))
    def finish(self,state,files,report):
        directory=self.store.directory(state['task_id']);outputs=[{'path':p.relative_to(directory).as_posix(),'sha256':digest(p)} for p in files]
        state=self.action(state,'record-run',{'run_id':'execution','capability':'entry:'+state['mode'],'input_hash':fingerprint(outputs),'status':'passed','outputs':outputs})
        path=directory/'qa/route-result.json';write_json(path,report);state=self.action(state,'record-run',{'run_id':'qa','capability':'entry:qa','gate':'qa','input_hash':fingerprint(report),'status':'passed','outputs':[{'path':path.relative_to(directory).as_posix(),'sha256':digest(path)}]})
        state=self.action(state,'advance',{'stage':'delivery'});self.assertEqual(self.store.read(state['task_id'])['status'],'complete');return state

    def test_01_new_deck_from_actual_gallery_to_exact_approved_file(self):
        utterance='材料已齐，给新员工做三页流程培训，先看几个风格。';state=self.store.create('new',utterance,'新员工');state,g=self.guide(state,{'intent':'materials','answers':{'purpose':'理解确认流程','desired_action':'能按确认节点使用工具','evidence':'本测试的公开内容'},'choices':{'gallery':'accepted','modular_ui':'declined'}});self.assertEqual(g['questions'],[])
        selection=self.author.AuthoringJourney.selection;state=self.action(state,'select',{k:v for k,v in selection.items() if k!='schema_version'})
        slides=[{'id':'start','kind':'cover','title':'入门培训','body':'预算120 CNY，服务不减少。'}, {'id':'process','kind':'content','title':'确认流程','body':'先确认内容，再确认设计。','bullets':['保留原稿','另存副本']},{'id':'budget','kind':'data','title':'预算对照','body':'公开示例，非业绩。','table':[['项目','预算(CNY)'],['服务','120']],'chart':{'labels':['Q1','Q2'],'values':[80,120]}}]
        for slide in slides:slide['notes']='内部测试，不代表真实业绩。'
        state=self.confirm(state,'content',{'deck':{'title':'入门培训','brand':'FACTORY DEMO','slides':slides}});state=self.confirm(state,'design',{'spec':{'mode':'parameter_sample','layout':'editorial','references':[{'resource_id':selection['resource_id'],'fingerprint':selection['fingerprint'],'role':'primary'}]}})
        def call(action,run_id):
            current=self.store.read('new');r=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'scripts/adapters/pptxgenjs/run.py'),action,'--workspace',str(self.store.workspace),'--task-id','new','--expected-revision',str(current['revision']),'--run-id',run_id],capture_output=True,timeout=130);(RUN/(action+'.log')).write_bytes(r.stdout+r.stderr);self.assertEqual(r.returncode,0,r.stdout+r.stderr);return json.loads(r.stdout)
        prepared=call('prepare','preview');directory=self.store.directory('new');manifest=directory/prepared['manifest']['path'];source=manifest.with_name('candidate.pptx');self.inspector.inspect(source);self.no_overflow(json.loads((manifest.parent/'render/readback.json').read_text(encoding='utf-8')))
        identities=json.loads(manifest.with_name('native-identities.json').read_text(encoding='utf-8'));self.assertEqual(len(identities['changes']),1)
        state=self.confirm(self.store.read('new'),'preview',prepared['preview_confirmation']);generated=call('generate','final');self.assertEqual(generated['sha256'],digest(source));type(self).source=Path(generated['output']);type(self).source_render=manifest.parent/'render/readback.json';self.author.AuthoringJourney.browser('entry',manifest.with_name('actual.html'))
        self.finish(self.store.read('new'),[self.source],{'scope':'new route actual PowerPoint3 pages, gallery browser selection and fixed SHA','source_sha256':digest(self.source),'guide':g});write_json(RUN/'new.json',{'source':str(self.source),'manifest':str(manifest)})

    def test_02_new_result_can_enter_protected_update_and_preserve_other_pages(self):
        self.assertTrue(hasattr(type(self),'source'));before=digest(self.source);state=self.store.create('edit','旧稿仅改第2页正文，Logo和第1/3页必须保持。','新员工','edit');state,g=self.guide(state,{'intent':'edit','answers':{'reuse_mode':'原版更新','change_scope':'只改第2页正文，其他对象及第1/3页保护'},'choices':{'gallery':'declined'}});self.assertEqual(g['questions'],[]);directory=self.store.directory('edit');self.inspector.build(self.source,directory/'qa/inspection');report_path=directory/'qa/inspection/report.json';report=json.loads(report_path.read_text(encoding='utf-8'));node=next(n for n in self.inspector.flatten(report['pages'][1]['objects']) if n.get('text')==['先确认内容，再确认设计。'])
        selection={'schema_version':1,'confirmed':True,'source_sha256':before,'report_sha256':digest(report_path),'editable_pages':[2],'protected_objects':[n['id'] for p in report['pages'] for n in self.inspector.flatten(p['objects']) if n['id']!=node['id']]};write_json(directory/'content/selection.json',selection);self.inspector.confirm(self.source,report_path,directory/'content/selection.json');protection=report_path.with_name('protection.json');mapping={'confirmed':True,'source_sha256':before,'report_sha256':digest(report_path),'protection_sha256':digest(protection),'changes':[{'id':node['id'],'type':'text','expected':'先确认内容，再确认设计。','value':'确认内容后，再检查设计。'}]};write_json(directory/'content/mapping.json',mapping)
        state=self.confirm(state,'protection',selection);state=self.confirm(state,'mapping',mapping);output=directory/'pptx/updated.pptx';self.editor.apply(self.source,report_path,protection,directory/'content/mapping.json',output);code,host=self.inspector.run_worker(output,directory/'qa/render');self.assertEqual(code,0,host);self.assertIn('确认内容后，再检查设计。',host['slides'][1]['texts']);self.assertEqual(digest(self.source),before)
        with ZipFile(self.source) as a,ZipFile(output) as b:
            self.assertEqual({n for n in a.namelist() if a.read(n)!=b.read(n)},{'ppt/slides/slide2.xml'})
        for number in (1,3):
            with Image.open(next(self.source_render.parent.glob(f'*{number}.PNG'))) as a,Image.open(next((directory/'qa/render').glob(f'*{number}.PNG'))) as b:self.assertEqual(a.tobytes(),b.tobytes())
        self.no_overflow(host);self.finish(state,[output],{'scope':'protected native update on actual new route output, original bytes unchanged','source_sha256':before,'pages':3,'guide':g})

    def test_03_same_new_result_to_separate_en_ko_with_context_and_data(self):
        before=digest(self.source);state=self.store.create('translate','中文稿分别出英文韩文，先确认术语，120 CNY不能变。','新员工','translate');state,g=self.guide(state,{'intent':'translate','answers':{'target_languages':'英语和韩语分别输出','terminology':'预算/服务/不减少按公开夹具术语，数字单位不变'}});self.assertEqual(g['questions'],[]);directory=self.store.directory('translate');terms={'schema_version':1,'confirmed':True,'entries':[{'source':'服务','en':'Services','ko':'서비스'},{'source':'不减少','en':'will not be reduced','ko':'줄이지 않습니다'}],'protected_literals':['FACTORY DEMO','Q1','Q2']};glossary=directory/'content/terms.json';write_json(glossary,terms);request=directory/'content/request.json';extracted=self.localizer.extract(self.source,glossary,request);bundle={'confirmed':True,'source_sha256':before,'request_sha256':digest(request),'translations':{}}
        for lang,index in [('en',0),('ko',1)]:
            values={}
            for unit in extracted['units']:
                source=unit['source'];self.assertEqual(len(unit['runs']),1,source);self.assertTrue(source in TEXT or source.isdigit(),source);values[unit['id']]=[TEXT[source][index] if source in TEXT else source]
            bundle['translations'][lang]=values
        bundle_path=directory/'content/translations.json';write_json(bundle_path,bundle);state=self.confirm(state,'terminology',terms);state=self.confirm(state,'protection',{'source_sha256':before,'request_sha256':digest(request)});outputs=[]
        for lang,index in [('en',0),('ko',1)]:
            output=directory/f'pptx/{lang}.pptx';self.localizer.apply(self.source,request,glossary,bundle_path,lang,output);code,host=self.inspector.run_worker(output,directory/f'qa/{lang}-render');self.assertEqual(code,0,host);self.no_overflow(host);self.assertIn(TEXT['入门培训'][index],host['slides'][0]['texts']);self.assertEqual(host['slides'][2]['chart_values'],[80,120]);self.assertIn('120',host['slides'][2]['table_cells']);outputs.append(output)
        self.assertEqual(digest(self.source),before);self.finish(state,outputs,{'scope':'fixed translation fixture; actual PowerPoint for two native language outputs; not model quality or professional sign-off','guide':g,'source_sha256':before})

    def test_04_discussion_stops_before_generation_and_preserves_refusal_on_resume(self):
        state=self.store.create('discuss','只讨论这套培训怎样讲，不制作PPT、不再推荐图库。','新员工');state,g=self.guide(state,{'intent':'discuss','answers':{'purpose':'讨论讲法','desired_action':'比较结构','evidence':'已提供的公开示例'},'choices':{'gallery':'declined'}});self.assertEqual(g['questions'],[]);self.assertEqual(g['options'],[]);self.assertEqual(g['execution_policy'],'content_only_no_generation');directory=self.store.directory('discuss');path=directory/'content/discussion.md';path.write_text('内部行为夹具：可按实际操作旅程组织，也可按常见错误组织。前者适合新员工练习，后者适合有使用经验的同事；错误发生率尚无数据，不编造比例。当前只讨论，未批准内容或制作。',encoding='utf-8');state=self.store.read('discuss');state,g=self.guide(state,{});self.assertEqual(g['questions'],[]);self.assertEqual(state['confirmations'],{});self.assertEqual(state['runs'],{});self.assertFalse(list(directory.rglob('*.pptx')))
        with self.assertRaises(StateConflict):self.action(state,'advance',{'stage':'generation'})
        old=self.store.read('new');updated=self.action(old,'update',{'audience':'有经验的主管'});self.assertEqual(updated['confirmations'],{})
        with self.assertRaises(StateConflict):self.action(updated,'advance',{'stage':'delivery'})


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FourRoutes));RUN.mkdir(parents=True,exist_ok=True);write_json(RUN/'result.json',{'stage':'R03','tests':result.testsRun,'passed':result.wasSuccessful(),'run':str(RUN),'kind':'fixed public route contract and actual tool integration','not_claimed':['natural-language classifier','WorkBuddy','human/professional translation acceptance']});print(RUN);raise SystemExit(not result.wasSuccessful())
