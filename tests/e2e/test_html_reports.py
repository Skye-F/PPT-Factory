"""Canonical operational data, escaped content and no-clobber output contracts."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from html_reports.build import build,render,summarize,validate

class OperationalViews(unittest.TestCase):
    def setUp(self):
        self.data={'title':'运营月报 · 服务达成','unit':'件','target':50,'rows':[{'period':p,'group':g,'value':v} for p,g,v in [('一月','东区',42),('一月','西区',38),('二月','东区',55),('二月','西区',46),('三月','东区',61),('三月','西区',52)]]}

    def test_matched_dataset_totals_and_denominators(self):
        before=copy.deepcopy(self.data);s=summarize(self.data)
        self.assertEqual((s['total'],s['met'],s['records']),(294,3,6));self.assertEqual(s['period_totals'],{'一月':80,'二月':101,'三月':113});self.assertEqual(s['group_totals'],{'东区':158,'西区':136});self.assertEqual(s['change_percent'],41.25);self.assertEqual(before,self.data)

    def test_zero_and_missing_data_not_filled_or_divided_by_zero(self):
        self.data['rows']=[{'period':'一月','group':'东区','value':0},{'period':'三月','group':'西区','value':5}];s=summarize(self.data)
        self.assertIsNone(s['change_percent']);self.assertEqual(s['records'],2);self.assertEqual(s['total'],5)

    def test_all_views_keep_exact_input_and_escape_script_looking_text(self):
        self.data['title']='__DATA__ </title><script>alert(1)</script>'
        for kind in ('deck','analysis','report'):
            text=render(self.data,kind,synthetic=True);payload=json.JSONDecoder().raw_decode(text.split('const PAYLOAD=',1)[1])[0]
            self.assertEqual(payload['data'],self.data);self.assertEqual(payload['provenance']['kind'],kind)
            self.assertNotIn('<script>alert(1)</script>',text);self.assertNotIn('https://fonts.',text)

    def test_unknown_confirmed_fields_and_duplicates_are_rejected(self):
        self.data['brand']='must not discard'
        with self.assertRaises(ValueError):validate(self.data)
        del self.data['brand'];self.data['rows'].append(copy.deepcopy(self.data['rows'][0]))
        with self.assertRaises(ValueError):validate(self.data)

    def test_nonfinite_boolean_fractional_and_negative_counts_rejected(self):
        for value in [True,1.5,-1,float('nan'),float('inf')]:
            self.data['rows'][0]['value']=value
            with self.assertRaises(ValueError):validate(self.data)

    def test_output_is_private_no_clobber_and_manifest_readback_matches(self):
        base=ROOT/'tests/e2e/output';base.mkdir(parents=True,exist_ok=True)
        # A public/general output directory must be rejected before any write.
        with self.assertRaises(ValueError):build(ROOT/'README.md',ROOT/'unapproved-public-output')
        parent=ROOT/'projects';parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='html-report-contract-',dir=parent) as directory:
            root=Path(directory);source=root/'input.json';source.write_text(json.dumps(self.data,ensure_ascii=False),encoding='utf-8');output=root/'preview'
            receipt=build(source,output,synthetic=True);self.assertEqual(len(receipt['files']),3);self.assertEqual(json.loads((output/'manifest.json').read_text(encoding='utf-8')),receipt)
            with self.assertRaises(FileExistsError):build(source,output,synthetic=True)
            self.assertEqual(json.loads(source.read_text(encoding='utf-8')),self.data)

if __name__=='__main__':unittest.main()
