"""Real native bundle plus isolated mutations; comparison does not imply host acceptance."""
import copy,io,json,sys,unittest,subprocess
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.reports.joint_adapter import build
from scripts.reports.compare_joint import compare,sha
from tests.e2e.test_budget_story import dataset
OUTPUT=ROOT/'projects'/('test-compare-joint-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
def zip_bytes(members):
    out=io.BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        for n,v in members.items():z.writestr(n,v)
    return out.getvalue()

class Comparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True);source=OUTPUT/'source.json';source.write_text(json.dumps(dataset(),ensure_ascii=False),encoding='utf-8');build(source,OUTPUT/'views',synthetic=True,variant='budget-story-v1')
        cls.members={p.name:p.read_bytes() for p in (OUTPUT/'views').iterdir() if p.is_file()};cls.reference=OUTPUT/'reference.zip';cls.reference.write_bytes(zip_bytes(cls.members))
        build(source,OUTPUT/'other',synthetic=True,design={'brand':'另一个已确认品牌'},variant='budget-story-v1');cls.different=OUTPUT/'different.zip';cls.different.write_bytes(zip_bytes({f.name:f.read_bytes() for f in (OUTPUT/'other').iterdir() if f.is_file()}))
    def bundle(self,changes):
        members={**self.members,**changes};path=OUTPUT/(self._testMethodName+'.zip');path.write_bytes(zip_bytes(members));return path
    def test_identical_actual_generated_bundle(self):self.assertEqual(compare(self.reference,self.reference)['status'],'equivalent')
    def test_metadata_change_does_not_claim_visual_difference(self):
        with ZipFile(io.BytesIO(self.members['presentation.pptx'])) as z:p={n:z.read(n) for n in z.namelist()}
        p['docProps/core.xml']=p['docProps/core.xml'].replace(b'</cp:coreProperties>',b'<!--comparison fixture--></cp:coreProperties>');native=zip_bytes(p);manifest=json.loads(self.members['manifest.json'])
        for f in manifest['files']:
            if f['path']=='presentation.pptx':f['sha256']=sha(native)
        r=compare(self.reference,self.bundle({'presentation.pptx':native,'manifest.json':json.dumps(manifest).encode()}));self.assertEqual(r['status'],'equivalent');self.assertFalse(r['identical_zip_bytes'])
    def test_unindexed_html_mutation_is_invalid(self):
        with self.assertRaisesRegex(ValueError,'hash mismatch'):compare(self.reference,self.bundle({'report.html':b'changed'}))
    def test_missing_file_is_invalid(self):
        m=copy.deepcopy(self.members);m.pop('source.json');p=OUTPUT/'missing.zip';p.write_bytes(zip_bytes(m))
        with self.assertRaisesRegex(ValueError,'missing'):compare(self.reference,p)
    def test_rehashed_false_source_binding_is_invalid(self):
        data=json.loads(self.members['source.json']);data['rows'][0]['value']='1.00';raw=json.dumps(data).encode();manifest=json.loads(self.members['manifest.json'])
        for f in manifest['files']:
            if f['path']=='source.json':f['sha256']=sha(raw)
        with self.assertRaisesRegex(ValueError,'binding changed'):compare(self.reference,self.bundle({'source.json':raw,'manifest.json':json.dumps(manifest).encode()}))
    def test_actual_brand_change_requires_review(self):
        r=compare(self.reference,self.different);self.assertEqual(r['status'],'differences_require_review');self.assertFalse(r['checks']['design'])
    def test_cli_reports_same_different_and_invalid_without_writing_inputs(self):
        invalid=OUTPUT/'invalid.zip';invalid.write_bytes(b'not a zip');before=self.reference.read_bytes()
        for candidate,code,status in [(self.reference,0,'equivalent'),(OUTPUT/'different.zip',2,'differences_require_review'),(invalid,1,'invalid_bundle')]:
            p=subprocess.run([sys.executable,'-X','utf8','-m','scripts.reports.compare_joint','--reference',str(self.reference),'--candidate',str(candidate)],cwd=ROOT,capture_output=True,encoding='utf-8',timeout=20)
            self.assertEqual(p.returncode,code,p.stdout+p.stderr);self.assertEqual(json.loads(p.stdout)['status'],status)
        self.assertEqual(before,self.reference.read_bytes())
if __name__=='__main__':unittest.main()
