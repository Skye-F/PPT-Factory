"""A downloaded source can inform two different drafts without approving either one."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
from catalog.ppt_creation import creation_draft, import_template


class PptCreation(unittest.TestCase):
    def test_manual_only_provider_is_rejected_before_creating_a_workspace(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'projects') as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, 'choose a template permitted'):
                import_template(root/'unread.pptx', root/'inputs', 'sg-timeline')
            self.assertEqual(list(root.iterdir()), [])

    def test_same_template_supports_distinct_content_and_native_media_choices(self):
        deck = json.loads((ROOT/'examples/modular-ui/showcase/content.json').read_bytes())['deck']
        chart = copy.deepcopy(next(slide for slide in deck['slides'] if slide['id'] == 'data-chart-bar'))
        software = copy.deepcopy(next(slide for slide in deck['slides'] if slide['id'] == 'interface-annotation-pins'))
        for slide in (chart, software):
            slide.pop('variant', None)
            slide.pop('logic', None)
        with tempfile.TemporaryDirectory(dir=ROOT/'projects') as temp:
            root = Path(temp)
            source = root/'original.pptx'
            presentation = Presentation()
            presentation.slides.add_slide(presentation.slide_layouts[0]).shapes.title.text = 'Original template sample text'
            presentation.save(source)
            before = source.read_bytes()
            item = import_template(source, root/'inputs', 'sc-roadmap')
            self.assertEqual(item['pages'], 1)
            self.assertEqual(before, (root/'inputs/source.pptx').read_bytes())
            spec = {'path': item['template'], 'sha256': item['sha256'], 'theme': item['themes'][0],
                    'roles': {'ink':'dk1','paper':'lt1','surface':'lt1','knowledge':'accent1','execution':'accent2','notice':'accent3'}}
            structured = {'title':'Test', 'brand':'Test', 'slides':[chart, software]}
            result = creation_draft(structured, spec)
            self.assertFalse(result['approval'])
            self.assertEqual([row['component'] for row in result['decisions']], ['data-chart','interface-annotation'])
            self.assertEqual(result['content']['deck']['slides'][0]['data']['values'], chart['data']['values'])
            self.assertEqual(len(result['design']['spec']['asset_bindings']), 1)
            self.assertNotIn('Original template sample text', json.dumps(result))
            with self.assertRaises(FileExistsError):
                import_template(source, root/'inputs', 'sc-roadmap')
            with (root/'inputs/source.pptx').open('ab') as stream:
                stream.write(b'changed')
            with self.assertRaisesRegex(ValueError, 'changed'):
                creation_draft(structured, spec)
            self.assertEqual(source.read_bytes(), before)

    def test_freestyle_and_missing_media(self):
        deck = json.loads((ROOT/'examples/modular-ui/showcase/content.json').read_bytes())['deck']
        slide = copy.deepcopy(next(slide for slide in deck['slides'] if slide['id'] == 'interface-annotation-pins'))
        slide['data']['image'] = None
        result = creation_draft({'title':'Test','brand':'Test','slides':[slide]}, palette={'knowledge':'#216045'})
        self.assertEqual(result['colors']['knowledge'], '#216045')
        self.assertEqual(result['missing_media'][0]['status'], 'explicit_placeholder')
        self.assertNotIn('template', result['design']['spec'])


if __name__ == '__main__':
    unittest.main()
