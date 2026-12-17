"""Explicit colorway versions, drift protection and private faceted presentation."""
import base64,copy,hashlib,json,sys,unittest
from pathlib import Path
from PIL import Image
from pptx import Presentation
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts/catalog'));sys.path.insert(0,str(ROOT/'tests/e2e'))
import test_assets
from assets import sha,write,read
from faceted_gallery import build,collect

class FacetedGallery(unittest.TestCase):
    setUp=test_assets.AssetContracts.setUp
    tearDown=test_assets.AssetContracts.tearDown
    add=test_assets.AssetContracts.add
    def family(self):
        a=self.add();source=self.directory/'second.pptx';deck=Presentation();deck.slides.add_slide(deck.slide_layouts[6]);deck.core_properties.title='Second synthetic variant';deck.save(source)
        image=self.directory/'second.png';Image.new('RGB',(160,90),'#cc2233').save(image);profile=self.directory/'second-profile.json';write(profile,{'scope':'private_source_linked','source':{'sha256':sha(source)},'layers':{'page_roles_and_narrative':[{'render':{'sha256':sha(image)}}]}},exclusive=True)
        b=self.add({**self.data,'id':'second','name':'Second','source':source.relative_to(ROOT).as_posix(),'profile':profile.relative_to(ROOT).as_posix(),'previews':[image.relative_to(ROOT).as_posix()]})
        proof=self.directory/'proof.json';write(proof,{'purpose':'Synthetic metadata fixture, not actual colorway visual approval'},exclusive=True)
        def member(r,key,color):return {'resource_id':r['id'],'version':r['version'],'fingerprint':r['fingerprint'],'key':key,'label':key,'primary_color':'#123456' if color=='blue' else '#cc2233','color':color}
        spec={'schema_version':1,'groups':[{'id':'family','name':'Color family','evidence':{'path':proof.relative_to(ROOT).as_posix(),'sha256':sha(proof)},'members':[member(a,'navy','blue'),member(b,'wine','red')]}]};file=self.directory/'families.json';write(file,spec,exclusive=True);return file,spec,a,b
    def test_actual_versions_and_selection_are_not_image_color_swatches(self):
        f,_,a,b=self.family();out=self.directory/'gallery.html';before=self.library.index.read_bytes();result=build(self.library.root,out,families=f);self.assertEqual(result['assets'],1);self.assertEqual(result['colorways'],2)
        c=collect(self.library.root,out,f);ways=c['assets'][0]['colorways'];self.assertEqual(c['assets'][0]['colors'],['blue','red']);self.assertNotEqual(ways[0]['source_sha256'],ways[1]['source_sha256']);self.assertEqual([w['selection']['resource_id'] for w in ways],[a['id'],b['id']]);self.assertEqual(self.library.index.read_bytes(),before)
    def test_no_family_does_not_invent_color_models(self):
        self.add();c=collect(self.library.root,self.directory/'unused.html');self.assertEqual(c['assets'][0]['colors'],[]);self.assertEqual(c['assets'][0]['colorways'],[]);self.assertEqual(c['assets'][0]['aspect'],'4:3')
    def test_pdf_reference_does_not_claim_ppt_canvas_or_download(self):
        data=test_assets.AssetContracts.history(self);pdf=self.directory/'reference.pdf';pdf.write_bytes(b'%PDF-synthetic metadata fixture');data['source']=pdf.relative_to(ROOT).as_posix();self.add(data);a=collect(self.library.root,self.directory/'unused.html')['assets'][0];self.assertEqual(a['aspect_label'],'代表图比例');self.assertIsNone(a['dimensions']);self.assertIsNone(a['total_pages']);self.assertIsNone(a['download_base64']);self.assertEqual(a['selection_label'],'选作本次参考')
    def test_source_and_preview_drift_block_new_output(self):
        f,_,_,_=self.family();original=self.image.read_bytes();self.image.write_bytes(b'changed');out=self.directory/'no.html'
        with self.assertRaisesRegex(ValueError,'source changed'):build(self.library.root,out,families=f)
        self.assertFalse(out.exists());self.image.write_bytes(original)
    def test_wrong_version_fingerprint_and_unknown_fields_are_rejected(self):
        f,s,_,_=self.family();s['groups'][0]['members'][0]['fingerprint']='0'*64;write(f,s)
        with self.assertRaisesRegex(ValueError,'selection changed'):build(self.library.root,self.directory/'no.html',families=f)
        s['groups'][0]['unknown']='confirmed brand';write(f,s)
        with self.assertRaisesRegex(ValueError,'fields'):build(self.library.root,self.directory/'no.html',families=f)
    def test_duplicate_source_is_not_a_second_colorway(self):
        f,s,_,_=self.family();s['groups'][0]['members'][1]={**s['groups'][0]['members'][0],'key':'other'};write(f,s)
        with self.assertRaises(ValueError):build(self.library.root,self.directory/'no.html',families=f)
    def test_proof_drift_and_existing_gallery_preserved(self):
        f,s,_,_=self.family();out=self.directory/'kept.html';build(self.library.root,out,families=f);before=out.read_bytes()
        with self.assertRaises(FileExistsError):build(self.library.root,out,families=f)
        self.assertEqual(out.read_bytes(),before);(ROOT/s['groups'][0]['evidence']['path']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'source changed'):build(self.library.root,self.directory/'no.html',families=f)
    def test_no_private_source_paths_in_reusable_template(self):
        template=(ROOT/'web/catalog/faceted.html').read_text(encoding='utf-8');self.assertEqual(template.count('__CATALOG__'),1);self.assertNotIn('projects/2026',template);self.assertNotIn('模板来源书签V4',template)
    def test_download_snapshot_remains_bound_if_live_source_changes_later(self):
        f,_,a,_=self.family();c=collect(self.library.root,self.directory/'private.html',f);way=c['assets'][0]['colorways'][0];self.source.write_bytes(b'new live source after snapshot');self.assertEqual(hashlib.sha256(base64.b64decode(way['download_base64'])).hexdigest(),a['source']['sha256'])
    def test_unrelated_layout_cannot_masquerade_as_a_colorway(self):
        f,s,_,_=self.family();rec=self.library.resolve('second');source=self.directory/'different-layout.pptx';deck=Presentation(ROOT/rec['source']['path']);deck.slides[0].shapes.add_textbox(1,1,100,100).text='extra layout';deck.save(source)
        profile=self.directory/'different-profile.json';write(profile,{'scope':'private_source_linked','source':{'sha256':sha(source)},'layers':{'page_roles_and_narrative':[{'render':{'sha256':rec['previews'][0]['sha256']}}]}},exclusive=True)
        new=self.add({**self.data,'id':'second','source':source.relative_to(ROOT).as_posix(),'profile':profile.relative_to(ROOT).as_posix(),'previews':[rec['previews'][0]['path']]});s['groups'][0]['members'][1].update(version=new['version'],fingerprint=new['fingerprint']);write(f,s)
        with self.assertRaisesRegex(ValueError,'matching canvas'):build(self.library.root,self.directory/'no.html',families=f)
    def test_metadata_only_file_changes_are_not_new_colorway_visuals(self):
        f,s,_,_=self.family();rec=self.library.resolve('second');profile=self.directory/'same-image-profile.json';write(profile,{'scope':'private_source_linked','source':{'sha256':rec['source']['sha256']},'layers':{'page_roles_and_narrative':[{'render':{'sha256':sha(self.image)}}]}},exclusive=True)
        new=self.add({**self.data,'id':'second','source':rec['source']['path'],'profile':profile.relative_to(ROOT).as_posix(),'previews':[self.image.relative_to(ROOT).as_posix()]});s['groups'][0]['members'][1].update(version=new['version'],fingerprint=new['fingerprint']);write(f,s)
        with self.assertRaisesRegex(ValueError,'preview pixels'):build(self.library.root,self.directory/'no.html',families=f)
if __name__=='__main__':unittest.main()
