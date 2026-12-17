import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.html_reports import adapter
class BrowserDiscovery(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=ROOT/'projects',prefix='test-browser-probe-');self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);(self.root/'config').mkdir()
        self.stack=__import__('contextlib').ExitStack();self.addCleanup(self.stack.close);self.stack.enter_context(patch.object(adapter,'ROOT',self.root));self.stack.enter_context(patch.dict(os.environ,{'ProgramFiles(x86)':str(self.root/'pf86'),'ProgramFiles':str(self.root/'pf')},clear=True))
    def test_installed_edge_discovered_without_user_specific_runtime_config(self):
        path=self.root/'pf86/Microsoft/Edge/Application/msedge.exe';path.parent.mkdir(parents=True);path.write_text('fixture')
        self.assertEqual(adapter.existing_browser(),str(path))
    def test_explicit_environment_and_config_win_without_silent_fallback(self):
        (self.root/'config/runtime-paths.json').write_text(json.dumps({'browser':'configured-edge'}),encoding='utf-8');self.assertEqual(adapter.existing_browser(),'configured-edge')
        with patch.dict(os.environ,{'PPT_FACTORY_BROWSER':'explicit-edge'}):self.assertEqual(adapter.existing_browser(),'explicit-edge')
    def test_no_installed_browser_does_not_install_anything(self):self.assertIsNone(adapter.existing_browser())
if __name__=='__main__':unittest.main()
