"""Reject ambiguous native identities without modifying the generated candidate."""
from datetime import datetime
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from modular_ui.identities import normalize
import hashlib
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/'tests/e2e/output'/('native-identities-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f'))


class Identities(unittest.TestCase):
    def fixture(self,name,kind='video',extra='',duplicate_name=False):
        directory=RUN/name;directory.mkdir(parents=True,exist_ok=False);path=directory/'candidate.pptx'
        xml=('<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree>'
             '<p:cNvPr id="1" name="group"/><p:cNvPr id="2" name="header"/><p:cNvPr id="2" name="media"/>'
             +('<p:cNvPr id="9" name="media"/>' if duplicate_name else '')+extra+'</p:spTree></p:cSld></p:sld>')
        with ZipFile(path,'w') as archive:archive.writestr('ppt/slides/slide1.xml',xml)
        return path,{'slides':[{'elements':[{'type':'text','id':'header'},{'type':kind,'id':'media'}]}]}

    def test_generated_table_and_video_collision_and_idempotency(self):
        for kind in ('video','table'):
            path,scene=self.fixture(kind,kind);report=normalize(path,scene)
            self.assertEqual(report['changes'],[{'page':1,'object_name':'media','old_id':'2','new_id':'3'}]);sha=digest(path)
            self.assertEqual(normalize(path,scene)['changes'],[]);self.assertEqual(digest(path),sha)

    def test_ambiguous_references_names_and_occupied_target_preserve_bytes(self):
        for name,extra,duplicate in [('reference','<p:spTgt spid="2"/>',False),('occupied','<p:cNvPr id="3" name="other"/>',False),('names','',True)]:
            path,scene=self.fixture(name,extra=extra,duplicate_name=duplicate);sha=digest(path)
            with self.assertRaises(ValueError):normalize(path,scene)
            self.assertEqual(digest(path),sha)


if __name__=='__main__':unittest.main(verbosity=2)
