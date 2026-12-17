import copy,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests/e2e'))
from scripts.reports.localize_metrics import extract,apply,digest
from test_html_metrics import fixture

class MetricLocalization(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'projects',prefix='test-metric-languages-');self.addCleanup(self.temp.cleanup);self.base=Path(self.temp.name);self.source=self.base/'source.json';data=fixture('ratio');data['title']='结果';data['metric']['basis']='同一口径，样本不重复'
        self.source.write_text(json.dumps(data),encoding='utf-8');self.terms={'confirmed':True,'terms':{}}
        self.request=extract(self.source,self.terms,self.base/'extracted');self.request_path=self.base/'extracted/request.json'
        t={'title':'Results','unit':'%','basis':'Same basis; non-overlapping samples','period:0':'January','period:1':'February','group:0':'East'}
        self.bundle={'confirmed':True,'source_sha256':digest(self.source),'request_sha256':digest(self.request_path),'translations':{'en':t,'ko':{**t,'title':'결과','basis':'같은 기준, 중복 없는 표본','period:0':'일월','period:1':'이월','group:0':'동부'}}};self.path=self.base/'bundle.json'
    def run_apply(self,bundle=None,name='localized',lang='en'):
        self.path.write_text(json.dumps(bundle or self.bundle),encoding='utf-8');return apply(self.source,self.request_path,self.path,lang,self.base/name)
    def test_real_two_language_outputs_keep_counts_and_weighted_result(self):
        for language in ('en','ko'):
            result=self.run_apply(name=language,lang=language);self.assertTrue(result['numeric_summary_unchanged']);self.assertFalse(result['approval']);self.assertEqual(result['language_review'],'pending')
            data=json.loads((self.base/language/(language+'.json')).read_bytes());self.assertEqual([(r['numerator'],r['denominator']) for r in data['rows']],[(1,2),(9,10)])
    def test_source_or_request_sha_drift_is_rejected(self):
        data=json.loads(self.source.read_bytes());data['rows'][0]['numerator']=0;self.source.write_text(json.dumps(data),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'drifted'):self.run_apply()
    def test_missing_unit_and_unknown_language_map_rejected(self):
        bad=copy.deepcopy(self.bundle);del bad['translations']['en']['basis']
        with self.assertRaisesRegex(ValueError,'unit'):self.run_apply(bad)
        bad=copy.deepcopy(self.bundle);bad['translations']['fr']=bad['translations']['en']
        with self.assertRaises(ValueError):self.run_apply(bad)
    def test_numeric_tokens_and_quarter_semantics_are_preserved(self):
        bad=copy.deepcopy(self.bundle);bad['translations']['en']['basis']='Same basis with 100 samples'
        with self.assertRaisesRegex(ValueError,'Numeric'):self.run_apply(bad)
    def test_alias_collision_and_long_fixed_canvas_title_rejected(self):
        bad=copy.deepcopy(self.bundle);bad['translations']['en']['period:1']='January'
        with self.assertRaisesRegex(ValueError,'collide'):self.run_apply(bad)
        bad=copy.deepcopy(self.bundle);bad['translations']['en']['title']='x'*49
        with self.assertRaisesRegex(ValueError,'48'):self.run_apply(bad)
        self.assertFalse((self.base/'localized').exists())
    def test_no_overwrite_and_confirmed_terms_required(self):
        self.run_apply()
        with self.assertRaises(FileExistsError):self.run_apply()
        with self.assertRaisesRegex(ValueError,'terminology'):extract(self.source,{'confirmed':False,'terms':{}},self.base/'unconfirmed')
    def test_numeric_month_wording_needs_exact_confirmed_period_equivalence(self):
        self.bundle['translations']['ko']['period:0']='1월'
        with self.assertRaisesRegex(ValueError,'Numeric'):self.run_apply(lang='ko')
        self.terms['terms']['一月']={'en':'January','ko':'1월'};self.request=extract(self.source,self.terms,self.base/'new-request');self.request_path=self.base/'new-request/request.json';self.bundle['request_sha256']=digest(self.request_path)
        self.assertTrue(self.run_apply(lang='ko')['numeric_summary_unchanged'])

if __name__=='__main__':unittest.main()
