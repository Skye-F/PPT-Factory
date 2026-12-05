"""Journal CLI persistence and honest exclusion of synthetic trial evidence."""
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('pilot',ROOT/'benchmarks/run.py')
pilot=importlib.util.module_from_spec(spec);spec.loader.exec_module(pilot)
OUTPUT=ROOT/'tests/e2e/output'/('benchmarks-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))


class PilotJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        cls.data=OUTPUT/'inputs';pilot.prepare(cls.data)
        cls.records=OUTPUT/'records';cls.records.mkdir()
        cls.review=OUTPUT/'review-fixture.json'
        pilot.write(cls.review,{'approved':True,'reviewer':'TEST_ONLY','actual_powerpoint':True,'visual_review':True,
             'semantic_review':True,'protected_unchanged':True,'data_errors':0,'term_errors':0,'major_layout_errors':0,'rating':4},new=True)

    def cli(self,*args,expect=0):
        result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'benchmarks/run.py'),*map(str,args)],capture_output=True,text=True,encoding='utf-8',timeout=30)
        self.assertEqual(result.returncode,expect,result.stdout+result.stderr)
        return json.loads(result.stdout)

    def begin(self,name,case='new_deck'):
        path=self.records/(name+'.json')
        self.cli('start','--dataset',self.data,'--record',path,'--case',case,'--arm','ppt_factory_upgrade',
                 '--model','TEST_FIXTURE_NOT_MODEL','--host','CLI fixture, not WorkBuddy','--participant','TEST01','--minutes','30','--test-fixture')
        return path

    def test_01_cli_start_events_finish_readback_and_exclusion(self):
        record=self.begin('success')
        self.cli('event','--record',record,'--kind','revision')
        with self.assertRaises(ValueError):pilot.finish(record,'usable',[],self.review,0)
        self.assertEqual(pilot.load(record)['status'],'running')
        response=self.cli('finish','--record',record,'--outcome','usable','--artifact',self.data/'public-old-zh.pptx','--review',self.review,'--active-minutes','0')
        self.assertEqual(response['cost'],None)
        self.assertEqual(response['kind'],'test_fixture')
        self.assertEqual(len(response['events']),1)
        self.assertEqual(response['outputs'][0]['sha256'],pilot.sha(self.data/'public-old-zh.pptx'))
        before=record.read_bytes()
        self.cli('event','--record',record,'--kind','review',expect=1)
        self.assertEqual(record.read_bytes(),before)
        result=self.cli('summary','--dataset',self.data,'--records',self.records,'--output',OUTPUT/'summary-fixture.json')
        self.assertEqual(result['human_runs'],0);self.assertEqual(result['planned_cells'],12)
        self.assertEqual(result['improvement_claim'],'not_established')
        self.assertIn('success.json',result['excluded_records'])

    def test_02_failed_unknown_cost_duplicate_languages_and_qa_guard(self):
        record=self.begin('failed')
        result=pilot.finish(record,'failed',[],None,0)
        self.assertIsNone(result['cost']);self.assertEqual(result['outcome'],'failed')
        record=self.begin('languages','en_ko_localization')
        before=record.read_bytes()
        with self.assertRaises(ValueError):pilot.finish(record,'usable',[self.data/'public-old-zh.pptx']*2,self.review,0)
        self.assertEqual(before,record.read_bytes())
        with self.assertRaises(ValueError):pilot.finish(record,'failed',[],None,float('nan'))
        self.assertFalse(record.with_suffix('.lock').exists())
        bad=OUTPUT/'bad-review.json';pilot.write(bad,{**pilot.load(self.review),'major_layout_errors':1},new=True)
        record=self.begin('unreviewed')
        with self.assertRaises(ValueError):pilot.finish(record,'usable',[self.data/'public-old-zh.pptx'],bad,0)
        self.assertEqual(pilot.load(record)['status'],'running')

    def test_03_dataset_change_and_running_record_are_not_success(self):
        record=self.begin('running')
        result=pilot.summary(self.data,self.records)
        self.assertEqual(result['human_runs'],0)
        source=self.data/'authoring-deck.json';before=source.read_bytes()
        source.write_bytes(before+b' ')
        try:
            with self.assertRaises(ValueError):pilot.event(record,'question')
        finally:source.write_bytes(before)
        self.assertEqual(pilot.load(record)['events'],[])
        with self.assertRaises(FileExistsError):pilot.prepare(self.data)
        with self.assertRaises(ValueError):pilot.bounded(ROOT/'projects')

    def test_04_public_reference_deck_real_powerpoint(self):
        sys.path.insert(0,str(ROOT/'scripts/preview'))
        from powerpoint import run_worker
        code,report=run_worker(self.data/'public-old-zh.pptx',OUTPUT/'reference-render')
        self.assertEqual(code,0,report);self.assertEqual(report['slide_count'],3)
        self.assertEqual(report['slides'][1]['chart_values'],[80,100,120])
        self.assertIn('120',report['slides'][1]['table_cells'])
        self.assertEqual(pilot.sha(self.data/'public-old-zh.pptx'),pilot.load(self.data/'DATASET.json')['files']['public-old-zh.pptx'])

    def test_05_pure_statistics_keep_failures_and_unknown_costs(self):
        # In-memory arithmetic fixtures only; no human_pilot journal is created.
        base={'case':'new_deck','arm':'ppt_factory_upgrade','time_limit_exceeded':False}
        rows=[{**base,'elapsed_seconds':10,'outcome':'usable','cost':None,'cost_currency':None},
              {**base,'elapsed_seconds':30,'outcome':'failed','cost':2,'cost_currency':'CNY'},
              {**base,'elapsed_seconds':20,'outcome':'usable','cost':1,'cost_currency':'USD'}]
        cell=pilot.aggregate_cells(rows,['new_deck'],['ppt_factory_upgrade'])[0]
        self.assertEqual(cell['failures'],1);self.assertEqual(cell['median_elapsed_seconds'],20)
        self.assertEqual(cell['median_time_to_usable_seconds'],15)
        self.assertEqual(cell['known_cost_by_currency'],{'CNY':2,'USD':1});self.assertEqual(cell['unknown_cost_runs'],1)
        self.assertIsNone(pilot.aggregate_cells([],['new_deck'],['workbuddy_native'])[0]['known_cost_by_currency'])


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PilotJourney))
    pilot.write(OUTPUT/'result.json',{'stage':'S13','tool_tests_passed':result.wasSuccessful(),'tests':result.testsRun,'human_trials':0,'output':str(OUTPUT)},new=True)
    print(OUTPUT)
    raise SystemExit(0 if result.wasSuccessful() else 1)
