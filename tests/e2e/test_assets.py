"""Asset revision, history protection and failure recovery; separate from real host QA."""
import copy
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/catalog'))
import assets
from assets import Library, TaskStore, read, sha, write


class AssetContracts(unittest.TestCase):
    def setUp(self):
        output=ROOT/'tests/e2e/output'
        output.mkdir(parents=True,exist_ok=True)
        self.temporary=tempfile.TemporaryDirectory(prefix='assets-',dir=output)
        self.directory=Path(self.temporary.name)
        self.library=Library(self.directory/'library')
        self.library.create('Deterministic regression fixtures')
        self.source=self.directory/'fixture.pptx'
        from pptx import Presentation
        deck=Presentation();deck.slides.add_slide(deck.slide_layouts[6]);deck.save(self.source)
        from PIL import Image
        self.image=self.directory/'preview.png'
        Image.new('RGB',(160,90),'white').save(self.image)
        self.profile=self.directory/'profile.json'
        write(self.profile,{'scope':'private_source_linked','source':{'sha256':sha(self.source)},
              'layers':{'page_roles_and_narrative':[{'render':{'sha256':sha(self.image)}}]}},exclusive=True)
        self.evidence=self.directory/'saved-record.md';self.evidence.write_text('Saved template reference; fixture, not user acceptance.',encoding='utf-8')
        rel=lambda p:p.relative_to(ROOT).as_posix()
        self.data={'id':'fixture','name':'Fixture','type':'deck_template','description':'Regression metadata',
            'style':['minimal'],'industry':['general'],'scenario':['training'],'content_relation':['evidence'],
            'page_function':['cover'],'density':'low','outputs':['pptx'],'languages':['zh'],'author':'Test',
            'origin':'Original synthetic test','license':'MIT','attribution':'Test fixture','redistribution':'private_only',
            'reuse_approval':'Deterministic test, not a real user confirmation','source':rel(self.source),
            'profile':rel(self.profile),'previews':[rel(self.image)],'input_schema':{},'rules':['Preserve input'],
            'limitations':['Metadata regression only; no host claim'],'links':[]}

    def tearDown(self):
        self.temporary.cleanup()

    def add(self,data=None):
        return self.library.add(read(self.library.index)['revision'],data or self.data)

    def history(self):
        data=copy.deepcopy(self.data)
        data.update(id='historical',type='user_template',profile=None,
                    history={'evidence':[self.evidence.relative_to(ROOT).as_posix()],
                             'confirmation':'Saved historical fixture','purpose':'Private work reference'})
        return data

    def test_drift_rejected_before_copy_changes_task(self):
        record=self.add()
        store=TaskStore(self.directory/'tasks')
        state=store.create('copy','Copy reviewed test template','Tests')
        selection={'resource_id':record['id'],'version':record['version'],'fingerprint':record['fingerprint']}
        state=self.library.select(store.workspace,'copy',state['revision'],selection)
        self.image.write_bytes(b'changed preview')
        output=store.directory('copy')/'pptx/new.pptx'
        with self.assertRaisesRegex(ValueError,'source changed'):
            self.library.copy(store.workspace,'copy',state['revision'],selection,output)
        self.assertEqual(state,store.read('copy'));self.assertFalse(output.exists())

    def test_rollback_checks_every_saved_dependency(self):
        record=self.add()
        for target in (self.source,self.profile,self.image):
            original=target.read_bytes();target.write_bytes(b'changed')
            before=read(self.library.index)
            with self.assertRaisesRegex(ValueError,'source changed'):
                self.library.activate(before['revision'],record['id'],1)
            self.assertEqual(before,read(self.library.index));target.write_bytes(original)

    def test_interrupted_index_write_can_recover_same_version(self):
        real_write=assets.write
        def fail_index(path,data,exclusive=False):
            if path==self.library.index:raise OSError('Simulated index write interruption')
            return real_write(path,data,exclusive)
        with patch.object(assets,'write',side_effect=fail_index):
            with self.assertRaises(OSError):self.add()
        orphan=read(self.library.root/'fixture-v1.json')
        self.assertEqual(read(self.library.index)['revision'],0)
        recovered=self.add()
        self.assertEqual(orphan,recovered);self.assertEqual(recovered,self.library.resolve('fixture',1))
        self.assertEqual(read(self.library.index)['revision'],1)

    def test_different_orphan_preserved_and_not_replaced(self):
        real_write=assets.write
        def fail_index(path,data,exclusive=False):
            if path==self.library.index:raise OSError('Interrupted')
            return real_write(path,data,exclusive)
        with patch.object(assets,'write',side_effect=fail_index):
            with self.assertRaises(OSError):self.add()
        path=self.library.root/'fixture-v1.json';before=path.read_bytes()
        changed={**self.data,'name':'Different content'}
        with self.assertRaisesRegex(ValueError,'different inputs'):self.add(changed)
        self.assertEqual(before,path.read_bytes());self.assertEqual(read(self.library.index)['revision'],0)

    def test_history_is_selectable_without_confirming_or_copying(self):
        record=self.add(self.history())
        self.assertEqual(record['status'],'Reference');self.assertIsNone(record['profile'])
        store=TaskStore(self.directory/'tasks');task=store.create('history','Choose historical reference','Tests')
        selection={'resource_id':record['id'],'version':1,'fingerprint':record['fingerprint']}
        task=self.library.select(store.workspace,'history',task['revision'],selection)
        self.assertEqual(task['selection'],selection);self.assertEqual(task['confirmations'],{})
        with self.assertRaisesRegex(ValueError,'no verified'):
            self.library.copy(store.workspace,'history',task['revision'],selection,store.directory('history')/'pptx/no.pptx')

    def test_history_requires_evidence_and_stays_private(self):
        for change in ({'redistribution':'allowed_with_attribution'}, {'type':'deck_template'}, {'profile':self.data['profile']}, {'history':None}):
            with self.assertRaises(ValueError):self.add({**self.history(),**change})
        record=self.add(self.history());self.evidence.write_text('Changed saved approval',encoding='utf-8')
        before=read(self.library.index)
        with self.assertRaisesRegex(ValueError,'source changed'):
            self.library.activate(before['revision'],record['id'],1)
        store=TaskStore(self.directory/'tasks');task=store.create('stale','Choose historical reference','Tests')
        selection={'resource_id':record['id'],'version':1,'fingerprint':record['fingerprint']}
        with self.assertRaisesRegex(ValueError,'source changed'):
            self.library.select(store.workspace,'stale',task['revision'],selection)
        self.assertEqual(task,store.read('stale'))

    def test_stale_revisions_and_modified_record_are_rejected(self):
        record=self.add()
        with self.assertRaisesRegex(ValueError,'Stale'):self.library.add(0,self.data)
        path=self.library.root/'fixture-v1.json';changed=read(path);changed['name']='Tampered';write(path,changed)
        with self.assertRaisesRegex(ValueError,'fingerprint'):self.library.resolve('fixture',1)

    def test_gallery_fails_closed_on_historical_evidence_drift(self):
        self.add(self.history())
        spec=importlib.util.spec_from_file_location('tested_asset_gallery',ROOT/'scripts/catalog/asset_gallery.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        output=self.directory/'gallery.html'
        module.build(self.library.root,output)
        self.assertIn('历史保存预览',output.read_text(encoding='utf-8'))
        with self.assertRaises(FileExistsError):module.build(self.library.root,output)
        self.evidence.write_text('Changed',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'source changed'):module.build(self.library.root,self.directory/'new.html')
        self.assertFalse((self.directory/'new.html').exists())


if __name__=='__main__':unittest.main()
