"""Regress the public structured-content contract without manual component picking."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/catalog'))
from auto_layout import plan

class AutomaticLayout(unittest.TestCase):
    def setUp(self):
        self.deck=json.loads((ROOT/'examples/modular-ui/showcase/content.json').read_text(encoding='utf-8'))['deck']

    def test_public_content_selects_all_24_components_and_keeps_data(self):
        policy=json.loads((ROOT/'design-systems/modular-ui/layouts.json').read_text(encoding='utf-8'))['entries']
        expected={p['logic']:p['component'] for p in policy};seen=set();slides=[];components=[]
        for source in self.deck['slides']:
            identity=expected[source['logic']]
            if identity in seen:continue
            seen.add(identity);components.append(identity)
            slides.append({k:copy.deepcopy(v) for k,v in source.items() if k not in ('logic','component','variant','page_type')})
        deck={**self.deck,'slides':slides};before=copy.deepcopy(deck);result=plan(deck)
        self.assertEqual([d['component'] for d in result['decisions']],components)
        self.assertEqual(len(seen),24);self.assertEqual(deck,before);self.assertFalse(result['approval'])
        for original,planned in zip(slides,result['deck']['slides']):
            for key in ('title','data','notes','sources'):self.assertEqual(original[key],planned[key])

    def test_old_deck_is_preserved(self):
        for mode in ('edit','translate'):
            result=plan(self.deck,mode=mode);self.assertEqual(result['deck'],self.deck);self.assertEqual(result['decisions'],[])

    def test_confirmed_unknown_field_is_not_silently_dropped(self):
        self.deck['slides']=self.deck['slides'][:1];self.deck['slides'][0]['data']['brand']='must keep'
        with self.assertRaises(ValueError):plan(self.deck)

    def test_invalid_explicit_override_does_not_fall_back(self):
        self.deck['slides']=self.deck['slides'][:1];self.deck['slides'][0]['component']='video'
        with self.assertRaises(ValueError):plan(self.deck)

if __name__=='__main__':unittest.main()
