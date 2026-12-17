"""Actual native generation and structural diversity; real PowerPoint QA is separate."""
import hashlib,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from zipfile import ZipFile
from lxml import etree
from pptx import Presentation
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from doctor import inspect_environment

class EmployeeTemplates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='test-native-scenarios-',dir=ROOT/'projects');cls.base=Path(cls.temp.name)
        cls.env=inspect_environment();cls.output=cls.base/'native'
        cls.command=[cls.env['node']['executable'],str(ROOT/'scripts/employee_portal/native_templates.cjs'),cls.env['node']['packages']['pptxgenjs']['path'],str(cls.output)]
        r=subprocess.run(cls.command,capture_output=True,text=True,encoding='utf-8',timeout=30)
        if r.returncode:raise RuntimeError(r.stdout+r.stderr)
        cls.manifest=json.loads((cls.output/'manifest.json').read_bytes())
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def test_four_structurally_distinct_six_page_decks(self):
        signatures=[]
        for row in self.manifest['rows']:
            prs=Presentation(self.output/row['file']);self.assertEqual(len(prs.slides),6)
            signature=[[[int(s.shape_type),s.left,s.top,s.width,s.height] for s in slide.shapes] for slide in prs.slides]
            signatures.append(hashlib.sha256(json.dumps(signature).encode()).hexdigest())
            self.assertTrue(all(slide.has_notes_slide for slide in prs.slides))
            self.assertGreater(sum(len(slide.shapes) for slide in prs.slides),70)
        self.assertEqual(len(set(signatures)),4)
    def test_no_negative_native_geometry_or_whole_page_raster(self):
        for row in self.manifest['rows']:
            p=self.output/row['file']
            with ZipFile(p) as archive:
                for name in archive.namelist():
                    if name.startswith('ppt/slides/slide') and name.endswith('.xml'):
                        tree=etree.fromstring(archive.read(name))
                        for node in tree.findall('.//{http://schemas.openxmlformats.org/drawingml/2006/main}ext'):
                            self.assertGreaterEqual(int(node.get('cx','0')),0);self.assertGreaterEqual(int(node.get('cy','0')),0)
            self.assertFalse(any(int(s.shape_type)==13 for slide in Presentation(p).slides for s in slide.shapes))
    def test_chart_has_native_data_and_synthetic_notes(self):
        prs=Presentation(self.output/'evidence-review.pptx');charts=[s.chart for slide in prs.slides for s in slide.shapes if s.has_chart]
        self.assertEqual(len(charts),1);self.assertEqual(list(charts[0].series[0].values),[18,11,6,3])
        self.assertTrue(all('合成' in slide.notes_slide.notes_text_frame.text for slide in prs.slides))
    def test_existing_output_rejected_without_overwrite(self):
        before=hashlib.sha256((self.output/'orbit-project.pptx').read_bytes()).hexdigest()
        r=subprocess.run(self.command,capture_output=True,timeout=15);self.assertNotEqual(r.returncode,0)
        self.assertEqual(before,hashlib.sha256((self.output/'orbit-project.pptx').read_bytes()).hexdigest())

if __name__=='__main__':unittest.main()
