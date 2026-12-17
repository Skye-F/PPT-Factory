"""Source-bound storytelling; boundary datasets must preserve evidence and semantics."""
import copy,json,sys,unittest
from pathlib import Path
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.reports.story_model import make_plan,make_model,chunks
from scripts.reports.story_layout import attach_scene
from scripts.reports.story_views import render
from scripts.html_reports.design import contrast

def dataset(periods=3,groups=2):
    return {'title':'预算执行与记录核查','metric':{'kind':'amount','unit':'元','decimals':2,'target':'50000.00','direction':'at_most','target_scope':'record','basis':'逐条记录与统一上限比较；本数据仅为公开合成工程夹具。'},'rows':[{'period':f'{p+1}月','group':f'区域{g+1}','value':str(48000+p*1000+g*1200)+'.10'} for p in range(periods) for g in range(groups)]}

class BudgetStory(unittest.TestCase):
    def test_positive_excess_is_not_net_overspend(self):
        d=dataset(1,2);d['rows'][0]['value']='40000.00';d['rows'][1]['value']='53500.00'
        m=make_model(d);self.assertEqual(m['positive_excess_only'],'3500.00');self.assertEqual(m['analysis']['summary']['total_amount'],'93500.00');self.assertIn('不代表整体预算超支',m['definition'])

    def test_zero_target_and_all_zero_are_defined(self):
        d=dataset(1,2);d['metric']['target']='0';d['rows'][0]['value']='0';d['rows'][1]['value']='1'
        m=make_model(d);self.assertIsNone(m['exceptions'][0]['over_percent']);self.assertEqual(m['positive_excess_only'],'1.00')
        d['rows'][1]['value']='0';p=attach_scene(make_plan(d));self.assertEqual(p['story']['exceptions'],[]);self.assertGreaterEqual(len(p['slides']),7)
        for kind in ('deck','analysis','report'):
            text=render(d,kind,p);self.assertIn('0.00',text);self.assertNotIn('六条记录',text)

    def test_48_records_four_groups_and_long_basis_are_preserved(self):
        d=dataset(12,4);d['metric']['decimals']=4;d['metric']['target']='0';d['metric']['basis']='核实口径。'*100
        for i,r in enumerate(d['rows']):r.update(group=('区域'+str(i%4)+'甲'*28),period=('期间'+str(i//4)+'乙'*27)[:32],value='999999999999.9999')
        p=attach_scene(make_plan(d));tables=[s for s in p['slides'] if s['role']=='records']
        self.assertEqual(sum(len(s['table']) for s in tables),48);self.assertEqual(len([s for s in p['slides'] if s['role']=='exceptions']),16)
        self.assertEqual(''.join(s['body'][0] for s in p['slides'] if s['role']=='basis'),d['metric']['basis'])
        self.assertEqual(p['analysis']['summary']['total_amount'],format(Decimal('999999999999.9999')*48,'f'))

    def test_missing_combinations_are_not_filled(self):
        d=dataset();d['rows'].pop(2);p=attach_scene(make_plan(d));self.assertEqual(len(p['story']['records']),5)
        trend=next(s for s in p['slides'] if s['role']=='periods');links=[n for n in trend['nodes'] if n['type']=='line' and n['width']==2]
        self.assertEqual(len(links),2)  # the other group alone has both segments

    def test_theme_changes_and_readable_labels(self):
        d=dataset(3,4)
        for palette in ('ocean-copper','forest-sand','ink-vermilion'):
            p=attach_scene(make_plan(d,{'palette':palette}));self.assertEqual(p['design']['palette'],palette)
            for s in p['slides'][1:]:
                for n in s['nodes']:
                    if n['type']=='text':self.assertGreaterEqual(contrast(n['color'],s['background']),4.5)

    def test_unsupported_semantics_and_fields_rejected(self):
        for change in ({'direction':'at_least'},{'kind':'ratio','unit':'%'}):
            d=dataset();d['metric'].update(change)
            with self.assertRaises(ValueError):make_plan(d)
        with self.assertRaises(ValueError):make_plan(dataset(),{'extra':'do not discard'})
        with self.assertRaisesRegex(ValueError,'Every confirmed group'):make_plan(dataset(1,4),{'palette':'custom','colors':{'primary':'#123456','accent':'#654321','series':['#123456','#654321']}})

    def test_html_payload_escapes_markup_and_basis_is_complete(self):
        d=dataset();d['title']='</script><img src=x>';p=attach_scene(make_plan(d,source_sha256='a'*64))
        text=render(d,'report',p);self.assertNotIn('const PAYLOAD={"data": {"title": "</script>',text);self.assertIn('\\u003c/script>',text)
        for s in p['slides']:self.assertIn(d['metric']['basis'],s['notes']);self.assertIn('a'*64,s['notes'])
        text='Long English basis. '*50;self.assertEqual(''.join(chunks(text)),text)

if __name__=='__main__':unittest.main()
