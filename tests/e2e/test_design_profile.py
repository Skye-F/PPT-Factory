"""Profile approval and exact-copy boundaries without starting PowerPoint."""
import importlib.util,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pptx import Presentation
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('tested_design_profile',ROOT/'scripts/native/design_profile.py');profile=importlib.util.module_from_spec(spec);spec.loader.exec_module(profile)
class DesignProfileBoundaries(unittest.TestCase):
    def setUp(self):
        root=ROOT/'tests/e2e/output';root.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=root);self.root=Path(self.temp.name);self.source=self.root/'source.pptx';p=Presentation();p.slides.add_slide(p.slide_layouts[6]);p.save(self.source);self.hash=profile.inspector.sha(self.source);self.p=self.root/'profile.json';self.p.write_text(json.dumps({'scope':'private_source_linked','source':{'sha256':self.hash}}),encoding='utf-8');self.approved=profile.inspector.sha(self.p)
    def tearDown(self):self.temp.cleanup()
    def test_actual_copy_preserves_every_source_byte(self):
        out=self.root/'copy.pptx';r=profile.exact_copy(self.source,self.p,self.approved,out);self.assertEqual(r['sha256'],self.hash);self.assertEqual(out.read_bytes(),self.source.read_bytes())
    def test_changed_source_or_approval_cannot_create_output(self):
        out=self.root/'refused.pptx'
        with self.assertRaisesRegex(ValueError,'after approval'):profile.exact_copy(self.source,self.p,'0'*64,out)
        self.source.write_bytes(self.source.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'no longer matches'):profile.exact_copy(self.source,self.p,self.approved,out)
        self.assertFalse(out.exists())
    def test_existing_output_is_not_replaced(self):
        out=self.root/'existing.pptx';out.write_bytes(b'user file')
        with self.assertRaises(ValueError):profile.exact_copy(self.source,self.p,self.approved,out)
        self.assertEqual(out.read_bytes(),b'user file')
    def test_competing_writer_wins_without_being_clobbered(self):
        out=self.root/'race.pptx';link=profile.os.link
        def race(staged,target):Path(target).write_bytes(b'concurrent file');return link(staged,target)
        with patch.object(profile.os,'link',side_effect=race),self.assertRaises(FileExistsError):profile.exact_copy(self.source,self.p,self.approved,out)
        self.assertEqual(out.read_bytes(),b'concurrent file');self.assertEqual(profile.inspector.sha(self.source),self.hash)
    def test_structure_only_is_not_real_render_evidence(self):
        report=profile.inspector.inspect(self.source);report['render']={'status':'not_run','files':[]};rp=self.root/'report.json';rp.write_text(json.dumps(report),encoding='utf-8');review={'confirmed':True,'source_sha256':self.hash,'report_sha256':profile.inspector.sha(rp),'reuse_basis':'Engineering fixture only','pages':[]};rv=self.root/'review.json';rv.write_text(json.dumps(review),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'real rendered'):profile.build(self.source,rp,rv,self.root/'not-built.json')
        self.assertFalse((self.root/'not-built.json').exists())
if __name__=='__main__':unittest.main()
