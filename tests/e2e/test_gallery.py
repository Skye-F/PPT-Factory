"""User browser journey, actual download, CLI import and durable state read-back."""

from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "tests/e2e/output" / ("gallery-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
sys.path.insert(0, str(ROOT / "scripts/catalog"))
from build_gallery import svg_preview


class GalleryJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        cls.html = OUTPUT / "catalog.html"
        built = subprocess.run([sys.executable, str(ROOT / "scripts/catalog/build_gallery.py"), "--output", str(cls.html)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        if built.returncode:
            raise RuntimeError(built.stdout+built.stderr)
        cls.build = json.loads(built.stdout)

    def test_browser_to_selection_to_durable_task(self):
        doctor = subprocess.run([sys.executable, str(ROOT / "scripts/doctor.py")], capture_output=True, text=True, encoding="utf-8", check=True, timeout=30)
        environment = json.loads(doctor.stdout)
        runtime_path = ROOT / "config/runtime-paths.json"
        runtime = json.loads(runtime_path.read_text(encoding="utf-8")) if runtime_path.is_file() else {}
        browser = runtime.get("browser") or r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        if isinstance(browser, dict):
            browser = browser["executable"]
        result = subprocess.run([environment["node"]["executable"], str(ROOT / "tests/e2e/catalog_browser.cjs"),
            environment["node"]["packages"]["playwright"]["path"], browser, str(self.html), str(OUTPUT)], capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertTrue(json.loads((OUTPUT / "browser.json").read_text())["passed"])
        workspace = OUTPUT / "tasks"
        created = subprocess.run([sys.executable,str(ROOT / "scripts/workflow/state.py"),"--workspace",str(workspace),"create","--task-id","browser-user","--goal","公开图库选样"],capture_output=True,text=True,encoding="utf-8",timeout=15)
        self.assertEqual(created.returncode,0,created.stdout)
        command = [sys.executable,str(ROOT / "scripts/catalog/select.py"),"--workspace",str(workspace),"--task-id","browser-user","--expected-revision","0","--selection",str(OUTPUT / "selection.json")]
        imported = subprocess.run(command,capture_output=True,text=True,encoding="utf-8",timeout=30)
        self.assertEqual(imported.returncode,0,imported.stdout+imported.stderr)
        state_path = workspace / "browser-user/state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        selection = json.loads((OUTPUT / "selection.json").read_text(encoding="utf-8"))
        self.assertEqual(state["selection"]["resource_id"],selection["resource_id"])
        self.assertEqual(state["selection"]["fingerprint"],selection["fingerprint"])
        self.assertEqual(state["confirmations"],{})
        self.assertEqual(state["stage"],"design")
        before = state_path.read_bytes()
        stale = subprocess.run(command,capture_output=True,text=True,encoding="utf-8",timeout=30)
        self.assertEqual(stale.returncode,1)
        self.assertEqual(state_path.read_bytes(),before)
        command[command.index("--expected-revision")+1] = "1"
        for payload in ({**selection,"resource_id":"removed:id"},{**selection,"fingerprint":"0"*64}):
            (OUTPUT / "selection.json").write_text(json.dumps(payload),encoding="utf-8")
            failure = subprocess.run(command,capture_output=True,text=True,encoding="utf-8",timeout=30)
            self.assertEqual(failure.returncode,1,failure.stdout)
            self.assertEqual(state_path.read_bytes(),before)
        (OUTPUT / "selection.json").write_text(json.dumps(selection),encoding="utf-8")

    def test_builder_preserves_existing_outputs_and_rejects_unsafe_target(self):
        before = self.html.read_bytes()
        for target in (self.html,ROOT / "web/catalog/must-not-be-written.html"):
            result = subprocess.run([sys.executable,str(ROOT / "scripts/catalog/build_gallery.py"),"--output",str(target)],capture_output=True,text=True,encoding="utf-8",timeout=30)
            self.assertEqual(result.returncode,1)
        self.assertEqual(self.html.read_bytes(),before)

    def test_svg_active_content_and_external_references_are_removed(self):
        import base64
        path = OUTPUT / "unsafe.svg"
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><script>alert(1)</script><foreignObject/><use href="https://invalid.example/a"/><rect width="20" height="20" fill="url(https://invalid.example/b)"/></svg>',encoding="utf-8")
        output = base64.b64decode(svg_preview(path).split(',',1)[1]).decode()
        self.assertNotIn('onload',output)
        self.assertNotIn('script',output)
        self.assertNotIn('foreignObject',output)
        self.assertNotIn('https://',output)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(GalleryJourney))
    report = {"stage":"S05","passed":result.wasSuccessful(),"tests_run":result.testsRun,"failures":len(result.failures),"errors":len(result.errors),"skipped":len(result.skipped),"output":str(OUTPUT)}
    (OUTPUT / "result.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
