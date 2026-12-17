"""Real story prepare plus fixed-SHA generation and joint delivery gates."""
import copy,json,shutil,subprocess,sys,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'scripts/workflow'))
from state import TaskStore
from html_reports import adapter
from scripts.reports import joint_adapter,story_views
from scripts.html_reports.design import resolve
from tests.e2e.test_budget_story import dataset
OUTPUT=ROOT/'projects'/('test-budget-story-delivery-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
ENGINE='operations-metrics-joint'

class StoryDelivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir();store=TaskStore(OUTPUT/'baseline');s=store.create('story','预算叙事工程夹具','回归验证',mode='create')
        def mutate(action,data):
            nonlocal s
            s=store.mutate('story',s['revision'],action,data)
        mutate('plan',{'workflow':'quick','output':'both'});d=store.directory('story');source=d/'inputs/data.json';source.write_text(json.dumps(dataset(),ensure_ascii=False),encoding='utf-8')
        mutate('materials',{'files':[{'id':'data','path':'inputs/data.json','provenance':'公开合成数据','usage':'软件验证'}],'claims':[],'gaps':[]})
        mutate('confirm',{'section':'content','evidence':'工程夹具，不代表用户批准','data':{'engine':ENGINE,'source':'inputs/data.json','source_sha256':adapter.digest(source),'synthetic':True}})
        mutate('confirm',{'section':'design','evidence':'工程夹具，不代表完整视觉批准','data':{'engine':ENGINE,'profile':{'palette':'ocean-copper','brand':'合成预算验证'},'variant':'budget-story-v1'}})
        run=subprocess.run([sys.executable,'-X','utf8','-m','scripts.html_reports.adapter','prepare','--workspace',str(store.workspace),'--task-id','story','--expected-revision',str(s['revision']),'--run-id','prepare'],cwd=ROOT,capture_output=True,encoding='utf-8',timeout=150)
        (OUTPUT/'prepare.log').write_text(run.stdout+run.stderr,encoding='utf-8')
        if run.returncode:raise RuntimeError(run.stdout+run.stderr)
        cls.prepared=json.loads(run.stdout)

    def setUp(self):
        workspace=OUTPUT/self._testMethodName;shutil.copytree(OUTPUT/'baseline/story',workspace/'story');self.store=TaskStore(workspace);self.s=self.store.read('story');self.d=self.store.directory('story')

    def mutate(self,action,data):self.s=self.store.mutate('story',self.s['revision'],action,data);return self.s
    def confirm(self):return self.mutate('confirm',{'section':'preview','evidence':'固定SHA工程确认，不代表用户完整预览批准','data':self.prepared['preview_confirmation']})

    def test_real_prepare_exact_copy_qa_and_delivery(self):
        job=(self.d/self.prepared['manifest']['path']).parent;manifest=json.loads((job/'views/manifest.json').read_bytes());plan=json.loads((job/'views/plan.json').read_bytes())
        self.assertEqual(manifest['variant'],'budget-story-v1');self.assertEqual(len(plan['slides']),7);self.assertTrue(all('nodes' in p for p in plan['slides']))
        receipt=json.loads((self.d/self.prepared['manifest']['path']).read_bytes());self.assertEqual(receipt['powerpoint_status'],'passed');self.assertEqual(receipt['browser_status'],'passed')
        self.assertEqual(receipt['browser_code_sha256'],adapter.digest(ROOT/'scripts/reports/story_browser.cjs'))
        with self.assertRaises(ValueError):adapter.generate(self.store,self.s,'before-confirmation')
        self.confirm();r=adapter.generate(self.store,self.s,'final');self.s=self.store.read('story');self.assertEqual(r['sha256'],adapter.digest(Path(r['output'])));self.assertEqual(r['sha256'],self.prepared['preview_confirmation']['candidate_sha256'])
        with ZipFile(r['output']) as archive:
            for f in manifest['files']:self.assertEqual(adapter.hashlib.sha256(archive.read(f['path'])).hexdigest(),f['sha256'])
        with self.assertRaisesRegex(ValueError,'QA'):self.mutate('advance',{'stage':'delivery'})
        adapter.joint_quality(self.store,self.s,'qa');self.s=self.store.read('story');self.mutate('advance',{'stage':'delivery'});self.assertEqual(self.s['status'],'complete')
        adapter.write_json(OUTPUT/'actual-result.json',{'status':'passed','zip_sha256':r['sha256'],'pages':7,'browser':'actual Edge','powerpoint':'actual Office','host_acceptance':False,'user_visual_approval':False})

    def test_variant_change_invalidates_preview(self):
        self.confirm();design=copy.deepcopy(self.s['confirmations']['design']['data']);design.pop('variant');self.mutate('confirm',{'section':'design','evidence':'变更设计夹具','data':design})
        with self.assertRaises(ValueError):adapter.generate(self.store,self.s,'changed')

    def test_story_code_drift_rejected(self):
        self.confirm()
        with patch.object(story_views,'engine_digest',return_value='0'*64),self.assertRaisesRegex(ValueError,'engine changed'):adapter.generate(self.store,self.s,'drift')

    def test_unknown_variant_or_engine_rejected(self):
        for engine,variant in [(ENGINE,'unknown'),(ENGINE,None),('operations-metrics-html','budget-story-v1'),('operations-html','budget-story-v1')]:
            state=copy.deepcopy(self.s);state['confirmations']['design']['data'].update(engine=engine,variant=variant)
            with self.assertRaises(ValueError):adapter.compose(self.store,state)

    def test_confirmed_hero_and_profile_fields_are_not_lost(self):
        for field,value in [('hero',{'path':'inputs/a.png','sha256':'a'*64,'rights':'fixture'}),('unknown','not discarded')]:
            s=copy.deepcopy(self.s);s['confirmations']['design']['data'][field]=value
            with self.assertRaises(ValueError):adapter.compose(self.store,s)
        s=copy.deepcopy(self.s);s['confirmations']['design']['data']['profile']['font']='unknown'
        with self.assertRaises(ValueError):adapter.compose(self.store,s)

    def test_boundary_labels_and_records_actual_browser_and_powerpoint(self):
        results=[]
        for name,periods,groups in [('maximum',12,4),('zero',1,1)]:
            d=dataset(periods,groups);d['title']='年度预算执行复核'*6;d['metric'].update(unit='人民币金额核查专用单位元',target='0',decimals=4,basis='核查口径。'*100)
            for i,r in enumerate(d['rows']):r.update(period=(str(i//groups)+'期间名称'*8)[:32],group=(str(i%groups)+'分区名称'*8)[:32],value='999999999999.9999' if name=='maximum' else '0')
            source=self.d/'inputs'/(name+'.json');source.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8');job=self.d/'preview'/name
            profile={'brand':'公开测试'*9,'palette':'forest-sand' if name=='maximum' else 'ink-vermilion'}
            generated=joint_adapter.build(source,job/'views',design=profile,synthetic=True,variant='budget-story-v1')
            adapter.browser_check(job,d,resolve(profile),adapter.digest(source),'budget-story-v1');render=joint_adapter.powerpoint_check(job)
            self.assertEqual(render['slide_count'],generated['pages']);self.assertEqual(render['png_count'],generated['pages'])
            self.assertEqual(json.loads((job/'views/plan.json').read_bytes())['analysis']['summary']['records'],len(d['rows']))
            results.append({'case':name,'records':len(d['rows']),'pages':generated['pages'],'real_browser':'passed','real_powerpoint':'passed'})
        adapter.write_json(OUTPUT/'boundary-results.json',results)

    def test_ratio_or_higher_is_better_variant_rejected(self):
        source=self.d/'inputs/data.json';d=json.loads(source.read_bytes());d['metric']['direction']='at_least';source.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')
        self.mutate('materials',{'files':[{'id':'data','path':'inputs/data.json','provenance':'合成变更','usage':'拒绝错误预算语义'}],'claims':[],'gaps':[]})
        self.mutate('confirm',{'section':'content','evidence':'工程夹具','data':{'engine':ENGINE,'source':'inputs/data.json','source_sha256':adapter.digest(source),'synthetic':True}})
        self.mutate('confirm',{'section':'design','evidence':'工程夹具','data':{'engine':ENGINE,'profile':{},'variant':'budget-story-v1'}})
        with self.assertRaisesRegex(ValueError,'upper limit'):adapter.compose(self.store,self.s)

if __name__=='__main__':unittest.main()
