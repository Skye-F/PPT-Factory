"""Portable directory/ZIP, exact source hashes and explicit private-material boundaries."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
from PIL import Image
from pptx import Presentation

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('employee_builder',ROOT/'scripts/employee_portal/build.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)


class EmployeePortal(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='test-employee-',dir=ROOT/'projects');self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);prs=Presentation();prs.slides.add_slide(prs.slide_layouts[6]);prs.save(self.base/'source.pptx')
        Image.new('RGB',(320,180),'#557799').save(self.base/'preview.png')
        (self.base/'review.json').write_text('{"synthetic":true}',encoding='utf-8')
        def f(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':builder.sha(p)}
        self.spec={'schema_version':1,'title':'工程夹具','tool_package':None,'licenses':[f(ROOT/'LICENSE')],'assets':[{
            'id':'synthetic','name':'合成模板','kind':'pptx','description':'只作工程测试','styles':['测试'],'industries':['通用'],'scenarios':['工程'],
            'license':'MIT','attribution':'PPT-Factory','redistribution':'allowed_with_attribution','private':False,'status':'synthetic_not_host_accepted','source_url':None,
            'total_pages':1,'variants':[{'id':'original','label':'原版','color':'#557799','file':f(self.base/'source.pptx'),
            'previews':[f(self.base/'preview.png')],'page_labels':['第1页']}],'evidence':f(self.base/'review.json')}]}
        self.manifest=self.base/'manifest.json'

    def build(self,name='output'):
        self.manifest.write_text(json.dumps(self.spec,ensure_ascii=False),encoding='utf-8')
        return builder.build(self.manifest,self.base/name)

    def test_movable_archive_registered_files_and_exact_download_bytes(self):
        result=self.build();out=Path(result['output'])
        self.assertEqual(result['ppt_families'],1);self.assertEqual(result['ppt_colorway_files'],1)
        self.assertFalse(result['host_acceptance'])
        metadata=json.loads((out/'PACKAGE.json').read_bytes())
        for name,wanted in metadata['files'].items():self.assertEqual(builder.sha(out/name),wanted)
        self.assertEqual(builder.sha(out/'assets/synthetic/original/template.pptx'),self.spec['assets'][0]['variants'][0]['file']['sha256'])
        moved=self.base/'moved'
        with ZipFile(result['zip']) as archive:archive.extractall(moved)
        home=moved/out.name/'开始使用.html';self.assertTrue(home.is_file())
        self.assertNotIn(str(ROOT),home.read_text(encoding='utf-8'))
        self.assertFalse((out/'projects').exists())

    def test_private_and_restricted_resources_rejected_before_output(self):
        for key,value in [('private',True),('redistribution','private_only')]:
            with self.subTest(key=key):
                old=self.spec['assets'][0][key];self.spec['assets'][0][key]=value
                with self.assertRaises(ValueError):self.build(key)
                self.assertFalse((self.base/key).exists());self.spec['assets'][0][key]=old

    def test_source_drift_and_unknown_metadata_rejected(self):
        raw=(self.base/'source.pptx').read_bytes();(self.base/'source.pptx').write_bytes(raw+b'changed')
        with self.assertRaises(ValueError):self.build('drift')
        (self.base/'source.pptx').write_bytes(raw);self.spec['assets'][0]['unconfirmed']='unexpected'
        with self.assertRaises(ValueError):self.build('unknown')

    def test_duplicate_colorway_and_family_cannot_inflate_counts(self):
        variant=copy.deepcopy(self.spec['assets'][0]['variants'][0]);variant['id']='second'
        self.spec['assets'][0]['variants'].append(variant)
        with self.assertRaisesRegex(ValueError,'colorway'):self.build('same-way')
        self.spec['assets'][0]['variants'].pop();second=copy.deepcopy(self.spec['assets'][0]);second['id']='second';self.spec['assets'].append(second)
        with self.assertRaisesRegex(ValueError,'inflate'):self.build('same-family')

    def test_reference_cannot_masquerade_as_downloadable_template(self):
        self.spec['assets'][0]['kind']='reference'
        with self.assertRaisesRegex(ValueError,'reference'):self.build()

    def test_page_count_and_existing_output_preserved(self):
        self.spec['assets'][0]['total_pages']=2
        with self.assertRaisesRegex(ValueError,'page count'):self.build('wrong-pages')
        self.spec['assets'][0]['total_pages']=1;self.build('safe')
        raw=(self.base/'safe/开始使用.html').read_bytes()
        with self.assertRaises(ValueError):self.build('safe')
        self.assertEqual(raw,(self.base/'safe/开始使用.html').read_bytes())

    def test_html_injection_label_is_escaped_in_bootstrap_data(self):
        self.spec['assets'][0]['name']='合成</script><script>window.INJECTED=true</script>'
        result=self.build();text=(Path(result['output'])/'开始使用.html').read_text(encoding='utf-8')
        self.assertNotIn('</script><script>window.INJECTED',text)
        self.assertIn('\\u003c/script>',text)

    def test_traversal_source_and_javascript_source_url_refused(self):
        old=self.spec['assets'][0]['variants'][0]['file']['path'];self.spec['assets'][0]['variants'][0]['file']['path']='../outside'
        with self.assertRaises(ValueError):self.build('unsafe-path')
        self.spec['assets'][0]['variants'][0]['file']['path']=old;self.spec['assets'][0]['source_url']='javascript:alert(1)'
        with self.assertRaises(ValueError):self.build('unsafe-link')

    def test_html_bundle_preserves_sibling_navigation_and_license(self):
        base=copy.deepcopy(self.spec['assets'][0]);self.spec['assets']=[]
        for name,target in [('deck','analysis'),('analysis','report'),('report','deck')]:
            source=self.base/(name+'.html');source.write_text('<!doctype html><a href="'+target+'.html">next</a>',encoding='utf-8')
            asset=copy.deepcopy(base);asset.update(id=name,kind='html',bundle='example')
            asset['variants'][0]['file']={'path':source.relative_to(ROOT).as_posix(),'sha256':builder.sha(source)}
            self.spec['assets'].append(asset)
        result=self.build();output=Path(result['output'])
        for name in ('deck','analysis','report'):self.assertTrue((output/'html/example'/(name+'.html')).is_file())
        with ZipFile(output/'html/example.zip') as archive:
            self.assertTrue({'deck.html','analysis.html','report.html','licenses/1-LICENSE.txt'}<=set(archive.namelist()))

    def test_source_archive_count_and_boundary_are_checked(self):
        archive=self.base/'sources.zip'
        with ZipFile(archive,'w') as out:
            out.writestr('first/template.html','<!doctype html><p>example</p>')
            out.writestr('LICENSE.txt','MIT fixture')
        library={'id':'example-source','name':'原始库','kind':'html','license':'MIT','attribution':'fixture',
                 'count':1,'commit':'a'*40,'source_url':'https://example.test/source',
                 'status':'原始源码待适配','archive':{'path':archive.relative_to(ROOT).as_posix(),'sha256':builder.sha(archive)}}
        self.spec['source_libraries']=[library]
        result=self.build('with-library');out=Path(result['output'])
        self.assertEqual(builder.sha(out/'开源原始库/example-source.zip'),library['archive']['sha256'])
        self.assertEqual(result['raw_source_libraries'],1)
        library['count']=2
        with self.assertRaisesRegex(ValueError,'count'):self.build('incorrect-count')
        library['count']=1
        with ZipFile(archive,'a') as out:out.writestr('../escape.html','bad')
        library['archive']['sha256']=builder.sha(archive)
        with self.assertRaisesRegex(ValueError,'Unsafe'):self.build('unsafe-source')

    def test_picture_only_ppt_cannot_be_called_editable(self):
        prs=Presentation();slide=prs.slides.add_slide(prs.slide_layouts[6])
        slide.shapes.add_picture(str(self.base/'preview.png'),0,0,width=prs.slide_width,height=prs.slide_height)
        prs.save(self.base/'flattened.pptx')
        self.spec['assets'][0]['variants'][0]['file']={'path':(self.base/'flattened.pptx').relative_to(ROOT).as_posix(),'sha256':builder.sha(self.base/'flattened.pptx')}
        with self.assertRaisesRegex(ValueError,'Flattened'):self.build('flat')
        self.spec['assets'][0].update(kind='ppt_reference',status='整页图片，仅作视觉参考')
        self.spec['assets'][0]['variants'][0]['file']=None
        self.assertEqual(self.build('reference-only')['ppt_families'],0)

    def test_dotted_version_preserves_previous_package(self):
        first=self.build('employee-v4');before=Path(first['zip']).read_bytes()
        second=self.build('employee-v4.1')
        self.assertEqual(Path(second['zip']).name,'employee-v4.1.zip')
        self.assertEqual(Path(first['zip']).read_bytes(),before)

    def test_original_preview_allowlist_and_duplicate_page_rejection(self):
        image = self.spec['assets'][0]['variants'][0]['previews'][0]
        preview = {'license':'MIT','license_url':'https://example.test/license',
                   'source_url':'https://example.test/preview','credit':'fixture',
                   'pages':[image,image],'labels':['首页','内容页']}
        self.spec['include_official_examples'] = True
        self.spec['official_previews'] = {'sg-business':preview}
        with self.assertRaisesRegex(ValueError,'not cleared'):
            self.build('restricted-original')
        self.assertFalse((self.base/'restricted-original').exists())
        self.spec['official_previews'] = {'reveal-themes':preview}
        with self.assertRaisesRegex(ValueError,'must be distinct'):
            self.build('duplicate-original')
        self.assertFalse((self.base/'duplicate-original').exists())


if __name__=='__main__':unittest.main()
