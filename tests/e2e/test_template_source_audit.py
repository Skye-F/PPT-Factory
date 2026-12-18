"""Reject flattened/active sources and keep cover/color variants out of layout diversity."""
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('source_audit',ROOT/'scripts/employee_portal/source_audit.py')
audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)


def native(second_width=3, cover_width=4, word='example'):
    deck=Presentation()
    for width in (cover_width,second_width):
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,Inches(1),Inches(1),Inches(width),Inches(1))
        shape.text=word
    stream=io.BytesIO();deck.save(stream);return stream.getvalue()


class SourceAudit(unittest.TestCase):
    def test_cover_and_text_changes_do_not_inflate_inner_structure(self):
        a=audit.inspect_pptx(native())
        b=audit.inspect_pptx(native(cover_width=8,word='other business content'))
        self.assertEqual(a['inner_structure_sha256'],b['inner_structure_sha256'])
        self.assertEqual(audit.inner_similarity(a,b),1)
        self.assertEqual(len(audit.select_diverse([a,b],12)),1)
        self.assertEqual(a['render_status'],'not_verified')

    def test_actual_inner_geometry_is_selected(self):
        a=audit.inspect_pptx(native());b=audit.inspect_pptx(native(second_width=7))
        self.assertEqual(audit.inner_similarity(a,b),0)
        self.assertEqual(len(audit.select_diverse([a,b])),2)

    def test_flattened_picture_deck_is_not_native(self):
        deck=Presentation();slide=deck.slides.add_slide(deck.slide_layouts[6])
        image=io.BytesIO();Image.new('RGB',(100,100),'red').save(image,format='PNG');image.seek(0)
        slide.shapes.add_picture(image,0,0,width=deck.slide_width,height=deck.slide_height)
        stream=io.BytesIO();deck.save(stream);result=audit.inspect_pptx(stream.getvalue())
        self.assertEqual(result['image_only_pages'],1)
        self.assertFalse(result['native_editable_candidate'])

    def test_macro_and_external_images_are_rejected_before_render(self):
        for name,value in [('ppt/vbaProject.bin',b'payload'),
                           ('ppt/slides/_rels/external.rels',b'<Relationships><Relationship TargetMode="External" Type="http://example/image" Target="https://example.test/private"/></Relationships>')]:
            stream=io.BytesIO(native())
            with ZipFile(stream,'a') as archive:archive.writestr(name,value)
            with self.assertRaises(ValueError):audit.inspect_pptx(stream.getvalue())

    def test_empty_embedding_directory_is_not_an_active_payload(self):
        stream=io.BytesIO(native())
        with ZipFile(stream,'a') as archive:archive.writestr('ppt/embeddings/',b'')
        self.assertTrue(audit.inspect_pptx(stream.getvalue())['native_editable_candidate'])


if __name__=='__main__':unittest.main()
