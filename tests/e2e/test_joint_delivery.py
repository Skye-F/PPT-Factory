"""Opt-in amount/ratio delivery shares exact-copy gates without borrowing count receipts."""
import copy,json,shutil,subprocess,sys,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'scripts/workflow'));sys.path.insert(0,str(ROOT/'tests/e2e'))
from state import TaskStore,fingerprint
from guidance import guide
from html_reports import adapter,metric_views
from scripts.reports import joint_adapter
from test_html_metrics import fixture
OUTPUT=ROOT/'projects'/('test-joint-delivery-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
ENGINE='operations-metrics-joint'

class JointDelivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir();cls.prepared={}
        store=TaskStore(OUTPUT/'baseline')
        for name in ('amount','ratio'):
            state=store.create(name,'金额/比例交付合成夹具','工程验证',mode='create');directory=store.directory(name)
            def update(action,payload):
                nonlocal state
                state=store.mutate(name,state['revision'],action,payload)
            update('plan',{'workflow':'quick','output':'both'})
            source=directory/'inputs/data.json';source.write_text(json.dumps(fixture(name),ensure_ascii=False),encoding='utf-8')
            update('materials',{'files':[{'id':'data','path':'inputs/data.json','provenance':'原创合成数据','usage':'金额比例软件验证'}],'claims':[],'gaps':[]})
            update('confirm',{'section':'content','evidence':'合成夹具，不代表用户业务内容批准','data':{'engine':ENGINE,'source':'inputs/data.json','source_sha256':adapter.digest(source),'synthetic':True}})
            update('confirm',{'section':'design','evidence':'合成工程设计夹具，不是新全稿视觉批准','data':{'engine':ENGINE,'profile':{'palette':'forest-sand'}}})
            cmd=[sys.executable,'-X','utf8','-m','scripts.html_reports.adapter','prepare','--workspace',str(store.workspace),'--task-id',name,'--expected-revision',str(state['revision']),'--run-id','prepare']
            run=subprocess.run(cmd,cwd=ROOT,capture_output=True,encoding='utf-8',timeout=120)
            (OUTPUT/(name+'-prepare.log')).write_text(run.stdout+run.stderr,encoding='utf-8')
            if run.returncode:raise RuntimeError(run.stdout+run.stderr)
            cls.prepared[name]=json.loads(run.stdout)

    def clone(self,name='ratio'):
        workspace=OUTPUT/(self._testMethodName+'-'+name);shutil.copytree(OUTPUT/'baseline'/name,workspace/name)
        self.store=TaskStore(workspace);self.state=self.store.read(name);self.directory=self.store.directory(name);self.name=name
        return self.state

    def mutate(self,action,payload):
        self.state=self.store.mutate(self.name,self.state['revision'],action,payload);return self.state

    def confirm(self):
        return self.mutate('confirm',{'section':'preview','evidence':'固定版本合成工程夹具确认，不代表用户新业务批准','data':self.prepared[self.name]['preview_confirmation']})

    def test_both_types_real_cli_exact_bundle_unpacked_browser_and_delivery(self):
        for name in ('amount','ratio'):
            with self.subTest(kind=name):
                self.clone(name);self.confirm()
                cmd=[sys.executable,'-X','utf8','-m','scripts.html_reports.adapter','generate','--workspace',str(self.store.workspace),'--task-id',name,'--expected-revision',str(self.state['revision']),'--run-id','final']
                run=subprocess.run(cmd,cwd=ROOT,capture_output=True,encoding='utf-8',timeout=30);self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                result=json.loads(run.stdout);self.state=self.store.read(name);self.assertEqual(adapter.digest(Path(result['output'])),self.prepared[name]['preview_confirmation']['candidate_sha256'])
                with ZipFile(result['output']) as archive:archive.extractall(self.directory/'content/unpacked')
                job=(self.directory/self.prepared[name]['manifest']['path']).parent
                expected=json.loads((job/'browser-input.json').read_text(encoding='utf-8'));self.assertIn('analysis',expected)
                env=adapter.inspect_environment();runtime=json.loads((ROOT/'config/runtime-paths.json').read_text(encoding='utf-8'))
                browser=subprocess.run([env['node']['executable'],str(ROOT/'scripts/html_reports/browser.cjs'),env['node']['packages']['playwright']['path'],runtime['browser'],str(self.directory/'content/unpacked'),str(job/'browser-input.json'),str(self.directory/'qa/unpacked-browser')],capture_output=True,timeout=90)
                self.assertEqual(browser.returncode,0,browser.stdout+browser.stderr)
                qa=self.directory/'qa/report.json';adapter.write_json(qa,{'status':'passed','synthetic_fixture':True,'browser':'unpacked-browser/result.json','visual_review':'not_user_business_acceptance'})
                adapter.joint_quality(self.store,self.state,'joint-qa');self.state=self.store.read(self.name)
                self.mutate('advance',{'stage':'delivery'});self.assertEqual(self.state['status'],'complete')
                adapter.write_json(OUTPUT/(name+'-success.json'),{'status':'passed','sha256':result['sha256'],'task':str(self.directory.relative_to(ROOT)),'summary':expected['analysis']['summary'],'actual_cli_and_browser':True,'synthetic_fixture':True,'business_acceptance':False})

    def test_no_exact_preview_or_unregistered_manifest(self):
        self.clone()
        with self.assertRaises(ValueError):adapter.generate(self.store,self.state,'final')
        data=copy.deepcopy(self.prepared['ratio']['preview_confirmation']);old=self.directory/data['manifest_path'];fake=old.with_name('unregistered.json');fake.write_bytes(old.read_bytes());data.update(manifest_path=fake.relative_to(self.directory).as_posix(),manifest_sha256=adapter.digest(fake))
        self.mutate('confirm',{'section':'preview','data':data,'evidence':'未登记manifest测试夹具'})
        with self.assertRaisesRegex(ValueError,'registered'):adapter.generate(self.store,self.state,'final')

    def test_count_capability_cannot_authorize_metric_manifest(self):
        self.clone();self.confirm();self.state['runs']['prepare']['capability']='operations-html:prepare'
        with self.assertRaisesRegex(ValueError,'registered'):adapter.generate(self.store,self.state,'final')

    def test_matching_content_and_design_engines_required(self):
        self.clone();self.mutate('confirm',{'section':'design','evidence':'跨引擎拒绝夹具','data':{'engine':'operations-html','profile':{}}})
        with self.assertRaises(ValueError):adapter.prepare(self.store,self.state,'other')

    def test_metric_code_drift_and_wrong_copied_bytes_rejected(self):
        self.clone();self.confirm()
        with patch.object(joint_adapter,'engine_digest',return_value='0'*64),self.assertRaisesRegex(ValueError,'engine changed'):adapter.generate(self.store,self.state,'final')
        with patch.object(adapter.shutil,'copyfile',side_effect=lambda a,b:Path(b).write_bytes(b'changed')),self.assertRaisesRegex(ValueError,'fixed approved SHA'):adapter.generate(self.store,self.state,'final')
        self.assertFalse((self.directory/'content/final.zip').exists())

    def test_source_change_and_existing_output_are_protected(self):
        self.clone();self.confirm();source=self.directory/'inputs/data.json';raw=source.read_bytes();source.write_bytes(raw+b' ')
        with self.assertRaises(ValueError):adapter.generate(self.store,self.state,'final')
        source.write_bytes(raw);output=self.directory/'content/final.zip';output.write_bytes(b'user existing output')
        with self.assertRaises(FileExistsError):adapter.generate(self.store,self.state,'final')
        self.assertEqual(output.read_bytes(),b'user existing output')

    def test_explicit_guide_and_qa_gate_and_idempotent_copy(self):
        self.clone();self.assertEqual(guide(self.state,{})['route'],'operations_joint_prepare');self.confirm()
        self.assertEqual(guide(self.state,{})['route'],'operations_joint_generate')
        adapter.generate(self.store,self.state,'final');self.state=self.store.read(self.name)
        self.assertEqual(guide(self.state,{})['route'],'operations_joint_qa')
        self.assertTrue(adapter.generate(self.store,self.state,'final')['reused'])
        with self.assertRaisesRegex(ValueError,'QA'):self.mutate('advance',{'stage':'delivery'})

    def test_generic_qa_cannot_complete_joint_delivery(self):
        self.clone();self.confirm();adapter.generate(self.store,self.state,'final');self.state=self.store.read(self.name)
        qa=self.directory/'qa/generic.json';adapter.write_json(qa,{'status':'passed'})
        self.mutate('record-run',{'run_id':'generic','capability':'generic:qa','input_hash':'a'*64,'status':'passed','gate':'qa','outputs':[adapter.output_entry(self.directory,qa)]})
        with self.assertRaisesRegex(ValueError,'both-format QA'):self.mutate('advance',{'stage':'delivery'})

    def test_fixed_approved_zip_sha_is_not_taken_from_changed_candidate(self):
        self.clone();self.confirm();entry=self.prepared['ratio']['preview_confirmation'];candidate=self.directory/json.loads((self.directory/entry['manifest_path']).read_bytes())['candidate']['path'];candidate.write_bytes(b'different')
        with self.assertRaises((ValueError,OSError)):adapter.generate(self.store,self.state,'changed')
        self.assertFalse((self.directory/'content/changed.zip').exists())

    def test_approved_image_field_is_not_silently_dropped(self):
        self.clone();self.mutate('confirm',{'section':'design','evidence':'Unsupported image guard fixture','data':{'engine':ENGINE,'profile':{},'hero':{'path':'inputs/missing.png','sha256':'a'*64,'rights':'fixture'}}})
        with self.assertRaisesRegex(ValueError,'not adapted'):adapter.prepare(self.store,self.state,'image')

if __name__=='__main__':unittest.main()
