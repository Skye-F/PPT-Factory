"""Component reuse remains scoped, source-bound and distinct from deck recommendation."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/catalog'))
import test_assets
from assets import TaskStore, read, sha
from recommend import rank, criteria, POLICY


class ComponentAssetContracts(unittest.TestCase):
    setUp=test_assets.AssetContracts.setUp
    tearDown=test_assets.AssetContracts.tearDown
    add=test_assets.AssetContracts.add

    def metadata(self,kind='chart_component'):
        return {**self.data,'id':'component-'+kind,'type':kind,'style':['modular'],
                'scenario':['monthly_report'],'content_relation':['trend','comparison']}

    def test_each_component_category_can_copy_only_bound_native_source(self):
        for kind in ('page_layout','chart_component','diagram_component'):
            record=self.add(self.metadata(kind))
            self.assertEqual(record['engine'],'native_exact_copy')
            self.assertEqual(record['status'],'Adapted')
            note=self.library.describe(record['id'])['details']['editability']['note']
            self.assertIn('不自动填入新数据',note)

    def test_component_selection_does_not_approve_and_copy_requires_confirmations(self):
        record=self.add(self.metadata())
        store=TaskStore(self.directory/'tasks');task=store.create('component','Reuse component','Tests')
        selection={key:record[value] for key,value in [('resource_id','id'),('version','version'),('fingerprint','fingerprint')]}
        task=self.library.select(store.workspace,task['task_id'],task['revision'],selection)
        self.assertEqual(task['confirmations'],{})
        out=store.directory(task['task_id'])/'pptx/component.pptx'
        with self.assertRaisesRegex(ValueError,'Confirm'):
            self.library.copy(store.workspace,task['task_id'],task['revision'],selection,out)
        expected={**selection,'source_sha256':record['source']['sha256']}
        for section,data in [('content',{'test':'synthetic copy'}),('design',selection),('preview',expected)]:
            task=store.mutate(task['task_id'],task['revision'],'confirm',{'section':section,'evidence':'Deterministic test, not user approval','data':data})
        self.library.copy(store.workspace,task['task_id'],task['revision'],selection,out)
        self.assertEqual(sha(out),sha(self.source))
        state=store.read(task['task_id'])
        self.assertEqual(next(iter(state['runs'].values()))['status'],'passed')
        with self.assertRaises(FileExistsError):
            self.library.copy(store.workspace,task['task_id'],state['revision'],selection,out)

    def test_component_without_live_profile_or_real_bound_preview_is_rejected(self):
        for changes in ({'profile':None},{'previews':[]},{'source':'../outside.pptx'}):
            with self.assertRaises((OSError,ValueError,TypeError)):
                self.add({**self.metadata(),**changes})
        self.image.write_bytes(b'preview changed')
        with self.assertRaisesRegex(ValueError,'real rendered page'):self.add(self.metadata())

    def test_scope_is_explicit_and_default_recommendations_stay_decks(self):
        deck=self.add({**self.data,'scenario':['monthly_report']})
        component=self.add(self.metadata())
        templates=self.library.recommend({'text':'月报 趋势'})['matches']
        self.assertEqual([r['resource_id'] for r in templates],[deck['id']])
        components=self.library.recommend({'text':'月报 趋势','scope':'components','use':'native_copy'})['matches']
        self.assertEqual([r['resource_id'] for r in components],[component['id']])
        self.assertIn('新数据需重新生成',components[0]['warning'])
        self.assertEqual(self.library.recommend({'text':'趋势','scope':'components','output':'html'})['matches'],[])

    def test_similar_components_do_not_recommend_full_decks(self):
        self.add({**self.data,'scenario':['monthly_report']})
        chart=self.add(self.metadata())
        diagram=self.add(self.metadata('diagram_component'))
        matches=self.library.similar(chart['id'])['matches']
        self.assertEqual([r['resource_id'] for r in matches],[diagram['id']])
        self.assertTrue(matches[0]['same_source'])

    def test_scope_parity_and_invalid_scope(self):
        self.add(self.data);self.add(self.metadata())
        requests=[{'text':'月报 趋势','scope':scope,'use':use,'output':output}
            for scope in ('templates','components') for use in ('reference','native_copy') for output in ('','pptx','html')]
        requests += [{'text':'趋势','scope':scope} for scope in (None,{},[],'all',True,'__proto__')]
        records=self.library.query();expected=[]
        for request in requests:
            try:expected.append({'result':rank(records,request)})
            except ValueError as error:expected.append({'error':str(error)})
        node=shutil.which('node');self.assertIsNotNone(node)
        result=subprocess.run([node,str(ROOT/'tests/e2e/asset_recommendation_parity.cjs')],
            input=json.dumps({'records':records,'requests':requests,'policy':POLICY},ensure_ascii=False).encode(),capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(expected,json.loads(result.stdout))
        self.assertEqual(len(expected),18)


if __name__=='__main__':unittest.main()
