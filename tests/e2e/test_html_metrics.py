"""Typed amount/ratio semantics and real file-to-CLI analysis regression."""
import copy,json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from html_reports.metrics import analyze,run

def fixture(kind='amount'):
    metric={'kind':kind,'unit':'元' if kind=='amount' else '%','decimals':2,'target':'0.20' if kind=='amount' else '80.00','direction':'at_least','target_scope':'record','basis':'原创合成数据；相同口径，记录期间/样本互不重叠'}
    rows=[{'period':'一月','group':'东区',**({'value':'0.10'} if kind=='amount' else {'numerator':1,'denominator':2})},{'period':'二月','group':'东区',**({'value':'0.20'} if kind=='amount' else {'numerator':9,'denominator':10})}]
    return {'title':'合成口径回归','metric':metric,'rows':rows}

class TypedMetrics(unittest.TestCase):
    def test_decimal_money_sums_without_binary_float_error(self):
        data=fixture();original=copy.deepcopy(data);result=analyze(data)
        self.assertEqual(result['summary']['total_amount'],'0.30');self.assertEqual(result['summary']['met_records'],1);self.assertEqual(data,original)

    def test_percent_uses_weighted_counts_not_mean_of_percentages(self):
        result=analyze(fixture('ratio'))
        self.assertEqual(result['summary']['weighted_percent'],'83.33');self.assertEqual(result['summary']['numerator'],10);self.assertEqual(result['summary']['denominator'],12)
        self.assertEqual([r['display_value'] for r in result['rows']],['50.00','90.00'])

    def test_zero_denominator_is_undefined_and_not_zero_or_failed(self):
        data=fixture('ratio');data['rows'][0].update(numerator=0,denominator=0);result=analyze(data)
        self.assertIsNone(result['rows'][0]['met']);self.assertIsNone(result['rows'][0]['display_value'])
        self.assertEqual((result['summary']['comparable_records'],result['summary']['undefined_records'],result['summary']['met_records']),(1,1,1))
        for row in data['rows']:row.update(numerator=0,denominator=0)
        self.assertIsNone(analyze(data)['summary']['weighted_percent'])

    def test_lower_is_better_and_unrounded_target_comparison(self):
        data=fixture('ratio');data['metric'].update(direction='at_most',target='50.00')
        self.assertEqual([r['met'] for r in analyze(data)['rows']],[True,False])
        data['rows'][0].update(numerator=66665,denominator=100000);data['metric'].update(direction='at_least',target='66.67')
        result=analyze(data)['rows'][0];self.assertEqual(result['display_value'],'66.67');self.assertEqual(result['met'],False)

    def test_unknown_fields_invalid_numbers_duplicates_and_bad_counts_rejected(self):
        cases=[]
        for value in [0.1,'-0.10','1e3','NaN','0.123']:
            data=fixture();data['rows'][0]['value']=value;cases.append(data)
        data=fixture();data['brand']='must not discard';cases.append(data)
        data=fixture();data['rows'].append(copy.deepcopy(data['rows'][0]));cases.append(data)
        for numerator,denominator in [(3,2),(True,2),(1,0),(-1,2)]:
            data=fixture('ratio');data['rows'][0].update(numerator=numerator,denominator=denominator);cases.append(data)
        for data in cases:
            with self.subTest(data=data),self.assertRaises(ValueError):analyze(data)

    def test_actual_cli_writes_readable_receipt_and_preserves_existing_output(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'projects',prefix='test-metric-') as folder:
            folder=Path(folder);source=folder/'input.json';source.write_text(json.dumps(fixture('ratio'),ensure_ascii=False),encoding='utf-8');output=folder/'result.json'
            command=[sys.executable,'-X','utf8','-m','scripts.html_reports.metrics','--input',str(source),'--output',str(output)]
            result=subprocess.run(command,cwd=ROOT,capture_output=True,encoding='utf-8',timeout=10)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr);self.assertEqual(json.loads(output.read_text(encoding='utf-8'))['analysis']['summary']['weighted_percent'],'83.33')
            before=output.read_bytes();retry=subprocess.run(command,cwd=ROOT,capture_output=True,timeout=10);self.assertEqual(retry.returncode,1);self.assertEqual(before,output.read_bytes())
            source.write_text('{"unsupported":true}',encoding='utf-8')
            with self.assertRaises(ValueError):run(source,folder/'invalid.json')
            self.assertFalse((folder/'invalid.json').exists())

if __name__=='__main__':unittest.main()
