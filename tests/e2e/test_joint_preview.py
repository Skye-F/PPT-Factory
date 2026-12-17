import copy,hashlib,io,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests/e2e'))
from scripts.reports.metric_plan import make_plan
from scripts.reports.metric_pptx import new_output,inspect
from scripts.reports.joint_preview import build,verify
from test_html_metrics import fixture

class JointPreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=ROOT/'projects',prefix='test-joint-');cls.base=Path(cls.temp.name)
        cls.packages={}
        for kind in ('amount','ratio'):
            source=cls.base/(kind+'.json');source.write_text(json.dumps(fixture(kind)),encoding='utf-8')
            folder=cls.base/(kind+'-out');result=build(source,folder,synthetic=True,design={'palette':'forest-sand','brand':'测试品牌'})
            cls.packages[kind]=folder
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def altered(self,changes,name='tampered',rehash=False):
        original=self.packages['ratio']/'joint-preview.zip'
        with ZipFile(original) as archive:parts={n:archive.read(n) for n in archive.namelist()}
        for key,value in changes.items():parts[key]=value
        if rehash:
            m=json.loads(parts['manifest.json'])
            for key in changes:
                if key!='manifest.json' and key in m['files']:m['files'][key]=hashlib.sha256(parts[key]).hexdigest()
            parts['manifest.json']=json.dumps(m).encode()
        path=self.base/(name+'.zip')
        with ZipFile(path,'w',compression=ZIP_DEFLATED) as archive:
            for key,value in parts.items():archive.writestr(key,value)
        return path

    def test_real_candidates_exact_tables_native_objects_and_three_htmls(self):
        for kind,folder in self.packages.items():
            receipt=verify(folder/'joint-preview.zip');self.assertEqual(receipt['status'],'passed');self.assertFalse(receipt['approval'])
            plan=json.loads((folder/'plan.json').read_bytes());self.assertEqual(plan['analysis'],make_plan(fixture(kind))['analysis'])
            structure=inspect(folder/'native/presentation.pptx',plan)
            self.assertTrue(all(s['images']==0 and s['notes'] for s in structure['slides']))
            self.assertEqual(sum(s['tables'] for s in structure['slides']),1)
            self.assertEqual(json.loads((folder/'manifest.json').read_bytes())['checks']['powerpoint'],'pending')
            self.assertEqual(plan['design']['brand'],'测试品牌')

    def test_48_records_and_600_character_basis_are_not_silently_dropped(self):
        data=fixture('ratio');data['metric']['basis']='同口径且样本不重复。'*60
        data['metric']['basis']=data['metric']['basis'][:600];data['rows']=[{'period':f'第{i}期','group':f'分区{j}','numerator':1,'denominator':3} for i in range(12) for j in range(4)]
        plan=make_plan(data);pages=[p for p in plan['slides'] if p['role']=='records']
        self.assertEqual(len(pages),8);self.assertEqual(sum(len(p['table']) for p in pages),48)
        self.assertEqual(''.join(p['body'][0] for p in plan['slides'] if p['role']=='basis'),data['metric']['basis'])
        self.assertTrue(all(data['metric']['basis'] in p['notes'] for p in plan['slides']))

    def test_ratio_is_weighted_and_zero_denominators_remain_undefined(self):
        data=fixture('ratio');data['rows'] += [{'period':p,'group':'东区','numerator':0,'denominator':0} for p in ('三月','四月')]
        p=make_plan(data);self.assertEqual(p['analysis']['summary']['weighted_percent'],'83.33')
        rows=[r for slide in p['slides'] if slide['role']=='records' for r in slide['table']]
        self.assertEqual(sum(row[-2]=='未定义' and row[-1]=='未判定' for row in rows),2)

    def test_existing_output_root_and_unknown_confirmed_design_rejected(self):
        source=self.base/'amount.json';existing=self.packages['amount'];before=hashlib.sha256((existing/'joint-preview.zip').read_bytes()).hexdigest()
        with self.assertRaises(FileExistsError):build(source,existing)
        with self.assertRaises(ValueError):new_output(ROOT/'projects')
        with self.assertRaises(ValueError):build(source,self.base/'unknown',design={'brand':'品牌','unexpected':'must preserve'})
        self.assertFalse((self.base/'unknown').exists());self.assertEqual(before,hashlib.sha256((existing/'joint-preview.zip').read_bytes()).hexdigest())

    def test_changed_member_fails_hash_verification(self):
        with self.assertRaisesRegex(ValueError,'hash mismatch'):verify(self.altered({'html/report.html':b'wrong'}))

    def test_even_reindexed_html_source_drift_fails_cross_format_verification(self):
        text=(self.packages['ratio']/'html/report.html').read_text(encoding='utf-8');text=text.replace('83.33','83.34')
        with self.assertRaisesRegex(ValueError,'does not match'):verify(self.altered({'html/report.html':text.encode()},rehash=True))

    def test_candidate_cannot_claim_formal_approval(self):
        m=json.loads((self.packages['ratio']/'manifest.json').read_bytes());m['approval']=True
        with self.assertRaisesRegex(ValueError,'formal approval'):verify(self.altered({'manifest.json':json.dumps(m).encode()}))

    def test_extra_member_and_missing_member_rejected(self):
        with self.assertRaisesRegex(ValueError,'member'):verify(self.altered({'../outside.txt':b'no'}))
        path=self.base/'missing.zip'
        with ZipFile(self.packages['ratio']/'joint-preview.zip') as original,ZipFile(path,'w') as changed:
            for name in original.namelist():
                if name!='presentation.pptx':changed.writestr(name,original.read(name))
        with self.assertRaisesRegex(ValueError,'member'):verify(path)

    def test_invalid_table_anchor_rejected_before_structure_pass(self):
        original=self.packages['ratio']/'native/presentation.pptx';stream=io.BytesIO()
        with ZipFile(original) as before,ZipFile(stream,'w') as after:
            for name in before.namelist():
                blob=before.read(name)
                if name=='ppt/slides/slide6.xml':blob=blob.replace(b'anchor="ctr"',b'anchor="mid"')
                after.writestr(name,blob)
        stream.seek(0);plan=json.loads((self.packages['ratio']/'plan.json').read_bytes())
        with self.assertRaisesRegex(ValueError,'anchoring'):inspect(stream,plan)

    def test_actual_cli_verify_reads_written_zip(self):
        result=subprocess.run([sys.executable,'-X','utf8','-m','scripts.reports.joint_preview','--verify',str(self.packages['amount']/'joint-preview.zip')],cwd=ROOT,capture_output=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'));self.assertEqual(json.loads(result.stdout)['status'],'passed')

if __name__=='__main__':unittest.main()
