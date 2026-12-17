"""Task matching is read-only, bounded and honest about asset capabilities."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/catalog'))
import test_assets
from assets import read, write, digest
from recommend import criteria, rank, POLICY


class RecommendationContracts(unittest.TestCase):
    setUp=test_assets.AssetContracts.setUp
    tearDown=test_assets.AssetContracts.tearDown
    add=test_assets.AssetContracts.add
    history=test_assets.AssetContracts.history

    def register_pair(self):
        native=self.add({**self.data,'scenario':['monthly_report'],'style':['corporate']})
        history=self.add(self.history())
        return native,history

    def test_old_records_described_without_changing_their_fingerprint(self):
        record=self.add();path=self.library.root/'fixture-v1.json'
        record.pop('updated_at');record['fingerprint']=digest({k:v for k,v in record.items() if k!='fingerprint'})
        write(path,record);before=path.read_bytes()
        described=self.library.describe('fixture')
        self.assertEqual(described['details']['updated_at'],record['created_at'])
        self.assertEqual(described['details']['editability']['level'],'source_objects_preserved')
        self.assertEqual(described['details']['interaction']['status'],'not_verified')
        self.assertEqual(before,path.read_bytes());self.assertEqual(record['fingerprint'],described['asset']['fingerprint'])

    def test_history_and_pdf_do_not_gain_editability(self):
        data=self.history();pdf=self.directory/'reference.pdf';pdf.write_bytes(b'%PDF-reference-only-test')
        data['source']=pdf.relative_to(ROOT).as_posix();self.add(data)
        details=self.library.describe('historical')['details']
        self.assertEqual(details['editability']['level'],'visual_reference_only')
        self.assertEqual(details['generation_route'],'reference_only')
        self.assertEqual(details['dependency_counts']['history_evidence'],1)

    def test_training_matches_history_and_never_mutates_library(self):
        native,history=self.register_pair();before={p.name:p.read_bytes() for p in self.library.root.glob('*.json')}
        result=self.library.recommend({'text':'极简培训，使用截图','output':'pptx','language':'zh'})
        self.assertEqual(result['matches'][0]['resource_id'],'historical')
        self.assertEqual(result['matches'][0]['fingerprint'],history['fingerprint'])
        self.assertTrue(any(r['value']=='training' for r in result['matches'][0]['reasons']))
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.library.root.glob('*.json')})

    def test_hard_constraints_are_not_relaxed_to_fill_results(self):
        self.register_pair()
        for request in ({'text':'培训','output':'html'},{'text':'培训','language':'ko'}, {'text':'培训','use':'native_copy'}):
            self.assertEqual(self.library.recommend(request)['matches'],[])
        native=self.library.recommend({'text':'月报','output':'pptx','use':'native_copy'})['matches']
        self.assertEqual([r['resource_id'] for r in native],['fixture'])

    def test_missing_preferences_and_negation_are_explicit(self):
        self.register_pair()
        result=self.library.recommend({'text':'科技培训'})['matches'][0]
        self.assertEqual([m['value'] for m in result['missing_preferences']],['technical'])
        self.assertEqual(self.library.recommend({'text':'不要极简，培训'})['matches'],[])
        self.assertEqual(criteria({'text':'不要科技，极简培训'})['excluded']['style'],['technical'])
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            criteria({'text':'不要科技','style':['technical']})

    def test_empty_and_unrecognized_requests_have_no_fake_default(self):
        self.register_pair()
        for text in ('','随便看看','火星船舱未登记设计'):
            result=self.library.recommend({'text':text})
            self.assertEqual(result['matches'],[]);self.assertIsNotNone(result['empty_reason'])

    def test_same_source_deduplicated_and_similar_labelled(self):
        native,history=self.register_pair()
        result=self.library.recommend({'text':'月报 培训'})
        self.assertEqual(result['matched_records'],2);self.assertEqual(result['distinct_sources'],1)
        related=self.library.similar('fixture')['matches']
        self.assertEqual(len(related),1);self.assertTrue(related[0]['same_source'])
        self.assertEqual(related[0]['resource_id'],'historical')

    def test_drifted_assets_are_reported_and_excluded(self):
        self.register_pair();before=self.library.index.read_bytes();self.evidence.write_text('Changed evidence',encoding='utf-8')
        result=self.library.recommend({'text':'培训'})
        self.assertEqual(result['matches'],[])
        self.assertEqual(result['unavailable'][0]['resource_id'],'historical')
        self.assertEqual(before,self.library.index.read_bytes())

    def test_invalid_request_fields_types_and_deprecated_assets(self):
        for request in ({'text':None},{'style':None},{'style':['unknown']},{'style':['minimal','minimal']},
                        {'limit':True},{'limit':0},{'limit':13},{'output':'pdf'},{'language':'ja'},
                        {'install':True},{'text':'a'*2001}):
            with self.assertRaises(ValueError):criteria(request)
        record=self.add();record['status']='Deprecated'
        self.assertEqual(rank([record],{'text':'培训'})['matches'],[])

    def test_describe_preserves_creation_and_uses_new_version_time(self):
        original=self.add();current=self.add({**self.data,'description':'Updated metadata only'})
        description=self.library.describe('fixture')['details']
        self.assertEqual(description['asset_created_at'],original['created_at'])
        self.assertEqual(description['updated_at'],current['updated_at'])
        self.assertEqual(self.library.resolve('fixture',1),original)

    def test_browser_and_python_results_match_including_negative_cases(self):
        self.register_pair()
        records=self.library.query()
        requests=[{},None,[],{'text':None},{'style':None},{'style':['toString']},{'limit':True},
                  {'limit':13},{'output':'pdf'},{'language':'ja'},{'unexpected':True},
                  {'text':'不要科技','style':['technical']},{'text':'月报 培训'},
                  {'text':'不要😃😃😃😃科技，培训'},{'text':'😃'*1200},
                  *[{'text':text,'output':output,'use':use}
                    for text in ('极简培训，截图','科技培训','不要极简，培训','月度趋势','没有登记的设计')
                    for output in ('','pptx','html') for use in ('reference','native_copy')]]
        expected=[]
        for request in requests:
            try:expected.append({'result':rank(records,request)})
            except ValueError as error:expected.append({'error':str(error)})
        node=shutil.which('node')
        self.assertIsNotNone(node,'Use the already installed Node runtime for parity; no installation')
        result=subprocess.run([node,str(ROOT/'tests/e2e/asset_recommendation_parity.cjs')],
            input=json.dumps({'records':records,'requests':requests,'policy':POLICY},ensure_ascii=False).encode('utf-8'),
            capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr.decode('utf-8',errors='replace'))
        actual=json.loads(result.stdout)
        self.assertEqual(len(actual),45)
        for request,wanted,got in zip(requests,expected,actual):
            with self.subTest(request=request):self.assertEqual(wanted,got)


if __name__=='__main__':unittest.main()
