"""Palette selection is actual output, brand-safe and independently readable."""
import copy,json,re,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from html_reports.design import resolve,contrast,PALETTES
from html_reports.build import render

class PaletteProfiles(unittest.TestCase):
    def setUp(self):
        self.data={'title':'运营观察','unit':'件','target':50,'rows':[{'period':'一月','group':'东区','value':42},{'period':'一月','group':'西区','value':38}]}

    def test_three_colorways_change_actual_html_and_preserve_exact_data(self):
        outputs=[]
        for name in PALETTES:
            text=render(self.data,'analysis',design={'palette':name})
            payload=json.loads(re.search(r'const PAYLOAD=(.*?),D=PAYLOAD.data',text).group(1))
            self.assertEqual(payload['data'],self.data)
            self.assertIn('--primary:'+payload['design']['colors']['primary'],text)
            self.assertIn('const palette=PAYLOAD.design.colors.series',text)
            outputs.append(text)
        self.assertEqual(len(set(outputs)),3)

    def test_custom_light_and_dark_template_colors_derive_readable_text(self):
        for primary in ['#FFE570','#012A40','#DFE4E9','#606060','#777777']:
            profile={'palette':'custom','colors':{'primary':primary,'accent':'#F9BA23','series':['#426A95','#C36B39']},'brand':'<研发&运营>'}
            before=copy.deepcopy(profile);theme=resolve(profile)
            self.assertEqual(theme['colors']['primary'],primary)
            for metric in theme['contrast'].values():self.assertGreaterEqual(metric,4.5)
            text=render(self.data,'report',design=profile)
            self.assertNotIn('<研发&运营>',text);self.assertIn('\\u003c研发\\u0026运营>',text)
            self.assertEqual(before,profile)

    def test_unknown_fields_and_unusable_colors_are_not_dropped(self):
        for profile in [{'font':'unconfirmed'}, {'palette':'missing'}, {'palette':'ocean-copper','colors':{}},
                        {'palette':'custom','colors':{'primary':'red','accent':'#AA6644','series':['#112233','#334455']}},
                        {'brand':'a\nsecret'}, {'look':'unknown'}]:
            with self.subTest(profile=profile),self.assertRaises(ValueError):render(self.data,'deck',design=profile)

    def test_custom_palette_requires_colors_for_every_existing_group(self):
        self.data['rows'] += [{'period':'一月','group':'南区','value':40}]
        profile={'palette':'custom','colors':{'primary':'#223344','accent':'#AA6644','series':['#112233','#334455']}}
        with self.assertRaises(ValueError):render(self.data,'analysis',design=profile)

if __name__=='__main__':unittest.main()
