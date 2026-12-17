"""Real CLI setup, browser prepare, approved byte copy and gate-negative journeys."""
import copy,hashlib,json,shutil,subprocess,sys,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'scripts/workflow'))
from state import TaskStore,fingerprint
from html_reports import adapter
OUTPUT=ROOT/'projects'/('test-html-delivery-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))

class HtmlDeliveryJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir()
        workspace=OUTPUT/'baseline';store=TaskStore(workspace)
        def cli(action,extra=(),payload=None,state=None):
            command=[sys.executable,'-X','utf8',str(ROOT/'scripts/workflow/state.py'),'--workspace',str(workspace),action,'--task-id','report',*extra]
            if payload is not None:
                file=OUTPUT/('cli-'+action+'-'+str(state['revision'])+'.json');file.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
                command+=['--expected-revision',str(state['revision']),'--data',str(file)]
            result=subprocess.run(command,capture_output=True,encoding='utf-8',timeout=20)
            if result.returncode:raise RuntimeError(result.stdout+result.stderr)
            (OUTPUT/('cli-'+action+'-'+str(state['revision'] if state else 0)+'.log')).write_text(result.stdout,encoding='utf-8')
            return json.loads(result.stdout)['task']
        state=cli('create',['--goal','合成运营报告','--audience','工程验收','--mode','html'])
        state=cli('plan',payload={'workflow':'html_report','output':'html'},state=state)
        source=store.directory('report')/'inputs/data.json'
        source.write_text(json.dumps({'title':'运营月报','unit':'件','target':50,'rows':[{'period':p,'group':g,'value':v} for p,g,v in [('一月','东区',42),('一月','西区',38),('二月','东区',55),('二月','西区',46),('三月','东区',61),('三月','西区',52)]]},ensure_ascii=False),encoding='utf-8')
        state=cli('materials',payload={'files':[{'id':'counts','path':'inputs/data.json','provenance':'原创合成工程数据','usage':'HTML闭环验收'}],'claims':[],'gaps':[]},state=state)
        state=cli('confirm',payload={'section':'content','evidence':'工程测试夹具，不是用户业务批准','data':{'engine':'operations-html','source':'inputs/data.json','source_sha256':adapter.digest(source),'synthetic':True}},state=state)
        state=cli('confirm',payload={'section':'design','evidence':'工程测试夹具，沿认可方向，不代表新全稿用户批准','data':{'engine':'operations-html','profile':{'palette':'forest-sand','brand':'PF Insights'}}},state=state)
        result=subprocess.run([sys.executable,'-X','utf8','-m','scripts.html_reports.adapter','prepare','--workspace',str(workspace),'--task-id','report','--expected-revision',str(state['revision']),'--run-id','prepare'],cwd=ROOT,capture_output=True,encoding='utf-8',timeout=120)
        (OUTPUT/'prepare-cli.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        if result.returncode:raise RuntimeError(result.stdout+result.stderr)
        cls.prepared=json.loads(result.stdout);cls.baseline=workspace/'report'

    def setUp(self):
        self.workspace=OUTPUT/self._testMethodName
        shutil.copytree(self.baseline,self.workspace/'report')
        self.store=TaskStore(self.workspace);self.state=self.store.read('report');self.directory=self.store.directory('report')

    def mutate(self,action,payload):
        self.state=self.store.mutate('report',self.state['revision'],action,payload);return self.state

    def confirm_preview(self,data=None):
        return self.mutate('confirm',{'section':'preview','evidence':'全量合成夹具自动测试的确认，不是业务全稿批准','data':data or self.prepared['preview_confirmation']})

    def test_real_cli_to_final_zip_browser_and_delivery(self):
        self.confirm_preview()
        command=[sys.executable,'-X','utf8','-m','scripts.html_reports.adapter','generate','--workspace',str(self.workspace),'--task-id','report','--expected-revision',str(self.state['revision']),'--run-id','final']
        result=subprocess.run(command,cwd=ROOT,capture_output=True,encoding='utf-8',timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        final=json.loads(result.stdout);self.state=self.store.read('report')
        self.assertEqual(adapter.digest(Path(final['output'])),self.prepared['preview_confirmation']['candidate_sha256'])
        with ZipFile(final['output']) as archive:archive.extractall(self.directory/'content/unpacked')
        manifest=self.directory/self.prepared['manifest']['path'];job=manifest.parent
        env=adapter.inspect_environment();runtime=json.loads((ROOT/'config/runtime-paths.json').read_text(encoding='utf-8'))
        run=subprocess.run([env['node']['executable'],str(ROOT/'scripts/html_reports/browser.cjs'),env['node']['packages']['playwright']['path'],runtime['browser'],str(self.directory/'content/unpacked'),str(job/'browser-input.json'),str(self.directory/'qa/final-browser')],capture_output=True,timeout=90)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        qa=self.directory/'qa/delivery-check.json';adapter.write_json(qa,{'status':'passed','browser':'final-browser/result.json','synthetic_fixture':True,'visual_review':'engineering fixture,not user business approval'})
        self.mutate('record-run',{'run_id':'qa','capability':'operations-html:qa','input_hash':fingerprint(final['sha256']),'status':'passed','gate':'qa','outputs':[adapter.output_entry(self.directory,qa)]})
        self.mutate('advance',{'stage':'delivery'});self.assertEqual(self.state['status'],'complete')
        adapter.write_json(OUTPUT/'success-result.json',{'status':'passed','sha256':final['sha256'],'real_browser':True,'real_cli':True,'task_stage':self.state['stage'],'synthetic_fixture':True,'business_acceptance':False})

    def test_generate_without_exact_preview_is_rejected(self):
        with self.assertRaises(ValueError):adapter.generate(self.store,self.state,'final')
        self.assertFalse((self.directory/'content/final.zip').exists())

    def test_unregistered_manifest_is_rejected(self):
        data=copy.deepcopy(self.prepared['preview_confirmation']);original=self.directory/data['manifest_path'];fake=original.with_name('unregistered.json');fake.write_bytes(original.read_bytes())
        data.update(manifest_path=fake.relative_to(self.directory).as_posix(),manifest_sha256=adapter.digest(fake))
        self.confirm_preview(data)
        with self.assertRaisesRegex(ValueError,'registered'):adapter.generate(self.store,self.state,'final')

    def test_candidate_tamper_is_rejected(self):
        self.confirm_preview();manifest=json.loads((self.directory/self.prepared['manifest']['path']).read_text(encoding='utf-8'))
        candidate=self.directory/manifest['candidate']['path'];candidate.write_bytes(candidate.read_bytes()+b'altered')
        with self.assertRaises(ValueError):adapter.generate(self.store,self.state,'final')
        self.assertFalse((self.directory/'content/final.zip').exists())

    def test_source_change_and_design_change_invalidate(self):
        self.confirm_preview();source=self.directory/'inputs/data.json';raw=source.read_bytes();source.write_bytes(raw+b' ')
        with self.assertRaises(ValueError):adapter.generate(self.store,self.state,'final')
        source.write_bytes(raw)
        self.mutate('confirm',{'section':'design','evidence':'合成夹具改色','data':{'engine':'operations-html','profile':{'palette':'ink-vermilion'}}})
        self.assertNotIn('preview',self.state['confirmations'])
        with self.assertRaises(ValueError):adapter.generate(self.store,self.state,'final')

    def test_engine_drift_requires_new_prepare(self):
        self.confirm_preview()
        with patch.object(adapter,'engine_digest',return_value='0'*64),self.assertRaisesRegex(ValueError,'engine changed'):
            adapter.generate(self.store,self.state,'final')

    def test_copy_must_match_the_fixed_approved_sha(self):
        self.confirm_preview()
        with patch.object(adapter.shutil,'copyfile',side_effect=lambda a,b:Path(b).write_bytes(b'wrong bytes')),self.assertRaisesRegex(ValueError,'fixed approved SHA'):
            adapter.generate(self.store,self.state,'final')
        self.assertFalse((self.directory/'content/final.zip').exists())

    def test_existing_different_output_is_preserved(self):
        self.confirm_preview();output=self.directory/'content/final.zip';output.write_bytes(b'user file')
        with self.assertRaises(FileExistsError):adapter.generate(self.store,self.state,'final')
        self.assertEqual(output.read_bytes(),b'user file')

    def test_delivery_requires_generated_bundle_and_current_qa(self):
        self.confirm_preview()
        with self.assertRaisesRegex(ValueError,'generated'):self.mutate('advance',{'stage':'delivery'})
        result=adapter.generate(self.store,self.state,'final');self.state=self.store.read('report')
        with self.assertRaisesRegex(ValueError,'QA'):self.mutate('advance',{'stage':'delivery'})
        self.assertEqual(adapter.generate(self.store,self.state,'final')['reused'],True)

    def test_confirmed_unknown_brand_field_is_rejected(self):
        content=copy.deepcopy(self.state['confirmations']['content']['data']);content['company']='must not drop'
        design=copy.deepcopy(self.state['confirmations']['design']['data'])
        self.mutate('confirm',{'section':'content','data':content,'evidence':'合成未知字段测试'})
        self.mutate('confirm',{'section':'design','data':design,'evidence':'合成字段契约测试重新确认设计'})
        with self.assertRaisesRegex(ValueError,'unsupported'):adapter.prepare(self.store,self.state,'other')

    def test_guide_routes_explicit_html_without_reopening_confirmed_planning(self):
        from guidance import guide
        advice=guide(self.state,{})
        self.assertEqual(advice['route'],'operations_html_prepare');self.assertEqual(advice['questions'],[])
        self.confirm_preview();self.assertEqual(guide(self.state,{})['route'],'operations_html_generate')
        adapter.generate(self.store,self.state,'final');self.state=self.store.read('report')
        self.assertEqual(guide(self.state,{})['route'],'operations_html_qa')

    def test_unregistered_or_unproven_image_is_rejected(self):
        design=copy.deepcopy(self.state['confirmations']['design']['data'])
        design['hero']={'path':'inputs/hero.png','sha256':'0'*64,'rights':''}
        self.mutate('confirm',{'section':'design','data':design,'evidence':'未获准图片回归夹具'})
        with self.assertRaises(ValueError):adapter.prepare(self.store,self.state,'image')

    def test_registered_image_hash_and_rights_are_bound_to_actual_render(self):
        from PIL import Image
        hero=self.directory/'inputs/hero.png';Image.new('RGB',(80,80),'#173F38').save(hero)
        ledger=copy.deepcopy(self.state['material_ledger']);ledger['files']=[{k:f[k] for k in ('id','path','provenance','usage')} for f in ledger['files']]
        ledger['files'].append({'id':'hero','path':'inputs/hero.png','provenance':'test creates solid raster,original synthetic fixture','usage':'cover test'})
        content=copy.deepcopy(self.state['confirmations']['content']['data']);design=copy.deepcopy(self.state['confirmations']['design']['data'])
        self.mutate('materials',ledger)
        self.mutate('confirm',{'section':'content','data':content,'evidence':'合成测试源重确认'})
        design['hero']={'path':'inputs/hero.png','sha256':adapter.digest(hero),'rights':'Original synthetic raster created by this regression; no external asset'}
        self.mutate('confirm',{'section':'design','data':design,'evidence':'合成图片/设计重确认'})
        result=adapter.prepare(self.store,self.state,'image')
        actual=json.loads((self.directory/result['manifest']['path']).with_name('views').joinpath('manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(actual['asset']['sha256'],design['hero']['sha256'])

if __name__=='__main__':unittest.main()
