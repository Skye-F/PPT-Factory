"""Exercise real content selection, exact preview approval, local revision and PowerPoint."""

import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[2]
for directory in ("scripts", "scripts/catalog", "scripts/workflow", "scripts/adapters/pptxgenjs", "scripts/preview"):
    sys.path.insert(0, str(ROOT / directory))
from doctor import inspect_environment
from state import TaskStore
from scene import compose, default_nodes, CatalogScanner
from preserve import dependencies
from powerpoint import run_worker
from run import prepare, generate, digest, write_json

OUTPUT = ROOT / "tests/e2e/output" / ("authoring-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
WORKSPACE = OUTPUT / "tasks"


class AuthoringJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        cls.environment = inspect_environment()
        cls.deck = json.loads((ROOT / "tests/fixtures/public/authoring-deck.json").read_text(encoding="utf-8"))
        cls.run_cli(["scripts/catalog/build_gallery.py", "--output", str(OUTPUT / "gallery.html")])
        cls.browser("select", OUTPUT / "gallery.html")
        cls.selection = json.loads((OUTPUT / "selection.json").read_text(encoding="utf-8"))

    @classmethod
    def run_cli(cls, arguments, expect=0, timeout=90):
        process = subprocess.run([sys.executable, "-X", "utf8", *arguments], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
        if process.returncode != expect:
            raise AssertionError(process.stdout+process.stderr)
        return json.loads(process.stdout)

    @classmethod
    def browser(cls, mode, file):
        browser = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        path = ROOT / "config/runtime-paths.json"
        if path.is_file():
            value = json.loads(path.read_text(encoding="utf-8")).get("browser", browser)
            browser = value["executable"] if isinstance(value, dict) else value
        result = subprocess.run([cls.environment["node"]["executable"], str(ROOT / "tests/e2e/authoring_browser.cjs"), cls.environment["node"]["packages"]["playwright"]["path"], browser, mode, str(file), str(OUTPUT)], capture_output=True, text=True, encoding="utf-8", timeout=40)
        if result.returncode:
            raise AssertionError(result.stdout+result.stderr)

    def setUp(self):
        self.store = TaskStore(WORKSPACE)
        self.task_id = self._testMethodName
        self.state = self.store.create(self.task_id, "公开三页稿", "普通办公同事")
        self.state = self.store.mutate(self.task_id, self.state["revision"], "select", {key:value for key,value in self.selection.items() if key != "schema_version"})
        self.spec = {"mode":"parameter_sample", "layout":"editorial", "references":[{"resource_id":self.selection["resource_id"],"fingerprint":self.selection["fingerprint"],"role":"primary"}]}
        self.confirm("content", {"deck":self.deck})
        self.confirm("design", {"spec":self.spec})

    def confirm(self, section, data):
        self.state = self.store.mutate(self.task_id,self.state["revision"],"confirm",{"section":section,"data":data,"evidence":"公开夹具操作者明确确认此版本"})

    def command(self, action, run_id, extra=None, expect=0):
        result = self.run_cli(["scripts/adapters/pptxgenjs/run.py",action,"--workspace",str(WORKSPACE),"--task-id",self.task_id,"--expected-revision",str(self.state["revision"]),"--run-id",run_id,*(extra or [])], expect=expect, timeout=120)
        self.state = self.store.read(self.task_id)
        return result

    def approved_fixture(self):
        prepared = self.command("prepare", "fixed-approval", ["--html-only"])
        directory = self.store.directory(self.task_id)
        manifest_path = directory / prepared["manifest"]["path"]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        # Deterministic gate regression only; real rendering is covered by the journey.
        manifest["render_status"] = "passed"
        write_json(manifest_path, manifest)
        manifest_entry = {"path": prepared["manifest"]["path"], "sha256": digest(manifest_path)}
        self.state["runs"]["fixed-approval"]["outputs"][-1] = manifest_entry
        self.state["confirmations"]["preview"] = {"data": {"manifest_path": manifest_entry["path"],
            "manifest_sha256": manifest_entry["sha256"], "candidate_sha256": manifest["candidate"]["sha256"]}}
        return directory, manifest_path, manifest

    def test_copy_race_rejects_mutated_candidate_against_approved_sha(self):
        directory, _, manifest = self.approved_fixture()
        candidate = directory / manifest["candidate"]["path"]
        import shutil
        original_copy = shutil.copyfile
        def racing_copy(source, destination):
            candidate.write_bytes(b"changed during copy")
            return original_copy(source, destination)
        # Avoid persisting the synthetic preview confirmation into the real task store.
        with patch.object(self.store, "mutate", return_value=self.state), patch("run.shutil.copyfile", side_effect=racing_copy):
            with self.assertRaisesRegex(ValueError, "Copied candidate"):
                generate(self.store, self.state, "race")
        self.assertFalse((directory / "pptx/race.pptx").exists())

    def test_manifest_requires_exact_successful_prepare_receipt(self):
        _, path, manifest = self.approved_fixture()
        for variant in ("missing", "failed", "capability", "run-id", "hash"):
            state = copy.deepcopy(self.state)
            receipt = state["runs"]["fixed-approval"]
            if variant == "missing": del state["runs"]["fixed-approval"]
            elif variant == "failed": receipt["status"] = "failed"
            elif variant == "capability": receipt["capability"] = "pptxgenjs:generate"
            elif variant == "hash": receipt["outputs"][-1]["sha256"] = "0"*64
            else:
                altered = {**manifest, "run_id": "unrecorded"}
                write_json(path, altered)
                state["confirmations"]["preview"]["data"]["manifest_sha256"] = digest(path)
            with self.subTest(variant=variant), self.assertRaisesRegex(ValueError, "prepare run"):
                generate(self.store, state, "reject-forgery")
            write_json(path, manifest)

    def test_renderer_rejects_roots_and_all_nonempty_directories_before_launch(self):
        for root in (ROOT / "projects", ROOT / "tests/e2e/output"):
            with patch("powerpoint.subprocess.run") as launch:
                with self.assertRaises(ValueError): run_worker("unused.pptx", root)
                launch.assert_not_called()
        directory = OUTPUT / "stale-worker"
        directory.mkdir()
        sentinel = directory / "worker-state.json"
        sentinel.write_text('{"owned":true,"powerpoint_pid":1234,"start_ticks":42}', encoding="utf-8")
        before = sentinel.read_bytes()
        with patch("powerpoint.subprocess.run") as launch:
            with self.assertRaises(FileExistsError): run_worker("unused.pptx", directory)
            launch.assert_not_called()
        self.assertEqual(before, sentinel.read_bytes())
        sentinel.unlink()
        (directory / ".hidden").write_text("keep", encoding="utf-8")
        with patch("powerpoint.subprocess.run") as launch:
            with self.assertRaises(FileExistsError): run_worker("unused.pptx", directory)
            launch.assert_not_called()

    def test_two_resource_parameter_fusion_keeps_provenance_and_content(self):
        resources = CatalogScanner(ROOT).scan()["resources"]
        other = next(item for item in resources if item["kind"] == "style"
                     and item["id"] != self.selection["resource_id"])
        state = copy.deepcopy(self.state)
        spec = state["confirmations"]["design"]["data"]["spec"]
        spec["references"].append({"resource_id": other["id"], "fingerprint": other["fingerprint"], "role": "palette"})
        spec["layout"] = "poster"
        scene = compose(state)
        self.assertEqual(scene["references"], spec["references"])
        self.assertEqual(len(scene["slides"]), 3)
        self.assertTrue(all(any(node.get("bind") == "brand" for node in page["elements"]) for page in scene["slides"]))

    def test_custom_layout_cannot_omit_confirmed_brand(self):
        state = copy.deepcopy(self.state)
        spec = state["confirmations"]["design"]["data"]["spec"]
        spec["mode"] = "custom_layout"
        spec["layouts"] = {slide["id"]: default_nodes(slide, spec) for slide in self.deck["slides"]}
        spec["layouts"]["workflow"] = [node for node in spec["layouts"]["workflow"] if node.get("bind") != "brand"]
        with self.assertRaisesRegex(ValueError, "omits confirmed content"): compose(state)

    def test_real_user_preview_generate_local_revision_and_reopen(self):
        prepared = self.command("prepare","preview-one")
        directory = self.store.directory(self.task_id)
        manifest_path = directory / prepared["manifest"]["path"]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.browser("first",manifest_path.with_name("actual.html"))
        self.confirm("preview",prepared["preview_confirmation"])
        generated = self.command("generate","release-one")
        first = Path(generated["output"])
        self.assertEqual(hashlib.sha256(first.read_bytes()).hexdigest(),manifest["candidate"]["sha256"])
        before = first.read_bytes()
        self.assertTrue(self.command("generate","release-one")["reused"])
        self.assertEqual(first.read_bytes(),before)
        for path in (manifest_path, directory / manifest["candidate"]["path"], manifest_path.with_name("approximate.html")):
            original = path.read_bytes()
            path.write_bytes(original + b" altered after approval")
            self.command("generate","tampered-output",expect=1)
            self.assertFalse((directory / "pptx/tampered-output.pptx").exists())
            path.write_bytes(original)
        deck = copy.deepcopy(self.deck)
        deck["slides"][1]["body"] = "只更新正文页的这一句，其余页面保持原有内容。"
        self.confirm("content",{"deck":deck})
        self.assertNotIn("preview",self.state["confirmations"])
        self.command("generate","blocked-old-preview",expect=1)
        self.confirm("design",{"spec":self.spec})
        revised = self.command("prepare","preview-two",["--base-manifest",prepared["manifest"]["path"]])
        new_manifest_path = directory / revised["manifest"]["path"]
        new_manifest = json.loads(new_manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(new_manifest["preservation"]["unchanged_pages"],[1,3])
        self.confirm("preview",revised["preview_confirmation"])
        second = Path(self.command("generate","release-two")["output"])
        self.browser("revised",new_manifest_path.with_name("actual.html"))
        with ZipFile(first) as archive:
            old_parts={name:archive.read(name) for name in archive.namelist()}
        with ZipFile(second) as archive:
            new_parts={name:archive.read(name) for name in archive.namelist()}
        for index in (1,3):
            for name in dependencies(old_parts,f"ppt/slides/slide{index}.xml"):
                self.assertEqual(old_parts[name],new_parts[name],name)
        self.assertNotEqual(old_parts["ppt/slides/slide2.xml"],new_parts["ppt/slides/slide2.xml"])
        readbacks=[]
        for index, source in enumerate((first,second)):
            code, report = run_worker(source,OUTPUT / f"final-render-{index}")
            self.assertEqual(code,0,json.dumps(report,ensure_ascii=False))
            self.assertEqual(report["slide_count"],3)
            self.assertEqual(report["slides"][2]["chart_values"],[80,100,120])
            self.assertEqual(report["slides"][2]["table_cells"],["项目","本期","测试数量","120"])
            self.assertIn(deck["slides"][2]["notes"],"\n".join(report["slides"][2]["notes"]))
            readbacks.append(report)
            ppt = Presentation(source)
            self.assertEqual(len(ppt.slides),3)
            self.assertEqual(sum(shape.has_chart for shape in ppt.slides[2].shapes),1)
            self.assertFalse(any(shape.shape_type == 13 for slide in ppt.slides for shape in slide.shapes))
        self.assertIn(self.deck["slides"][1]["body"],readbacks[0]["slides"][1]["texts"])
        self.assertIn(deck["slides"][1]["body"],readbacks[1]["slides"][1]["texts"])
        for index in (1,3):
            old_image=next((OUTPUT / "final-render-0").glob(f"*{index}.PNG"))
            new_image=next((OUTPUT / "final-render-1").glob(f"*{index}.PNG"))
            with Image.open(old_image) as a, Image.open(new_image) as b:
                self.assertEqual(a.tobytes(),b.tobytes(),f"unchanged slide {index} pixels")
        write = {"first":str(first),"revised":str(second),"manifests":[str(manifest_path),str(new_manifest_path)],"unchanged_pages":[1,3],"final_sha256":hashlib.sha256(second.read_bytes()).hexdigest(),"visual_review":"pending_independent_agent"}
        (OUTPUT / "journey.json").write_text(json.dumps(write,ensure_ascii=False,indent=2),encoding="utf-8")

    def test_html_only_preview_cannot_authorize_final_file(self):
        prepared=self.command("prepare","html-only",["--html-only"])
        reused=self.command("prepare","html-only",["--html-only"])
        self.assertTrue(reused["reused"])
        self.assertEqual(prepared["preview_confirmation"], reused["preview_confirmation"])
        self.confirm("preview",prepared["preview_confirmation"])
        self.command("generate","must-not-exist",expect=1)
        self.assertFalse((self.store.directory(self.task_id)/"pptx/must-not-exist.pptx").exists())
        revision = self.state["revision"]
        self.command("prepare","html-only",expect=1)
        self.assertEqual(self.state["revision"],revision)

    def test_failed_native_generation_can_retry_without_losing_confirmations(self):
        confirmations=copy.deepcopy(self.state["confirmations"])
        failure=subprocess.CompletedProcess([],1,"","public simulated renderer failure")
        with patch("run.inspect_environment",return_value=self.environment),patch("run.subprocess.run",return_value=failure):
            with self.assertRaises(RuntimeError):prepare(self.store,self.state,"recoverable",True)
        self.state=self.store.read(self.task_id)
        self.assertEqual(self.state["status"],"failed")
        self.assertEqual(self.state["confirmations"],confirmations)
        self.command("prepare","recoverable",["--html-only"])
        self.assertEqual(self.state["runs"]["recoverable"]["attempt"],2)
        self.assertEqual(self.state["status"],"ready")

    def test_invalid_scene_and_changed_resource_are_rejected(self):
        for key,value in (("palette",{"bg":"FFFFFF","ink":"FFFFFF","accent":"123456"}),
                          ("references",[{**self.spec["references"][0],"fingerprint":"0"*64}])):
            state=copy.deepcopy(self.state)
            state["confirmations"]["design"]["data"]["spec"][key]=value
            with self.assertRaises(ValueError):compose(state)
        state=copy.deepcopy(self.state)
        state["confirmations"]["content"]["data"]["deck"]["slides"][0]["title"]="过长内容"*400
        with self.assertRaises(ValueError):compose(state)

    def test_custom_native_geometry_preserves_bindings_and_rejects_omissions(self):
        state=copy.deepcopy(self.state)
        spec=state["confirmations"]["design"]["data"]["spec"]
        spec["mode"]="custom_layout"
        spec["layouts"]={slide["id"]:default_nodes(slide,spec) for slide in self.deck["slides"]}
        spec["layouts"]["workflow"][1].update(x=1.5,w=10)
        scene=compose(state)
        self.assertEqual(scene["slides"][1]["elements"][1]["x"],1.5)
        del spec["layouts"]["workflow"][2]
        with self.assertRaises(ValueError):compose(state)


if __name__ == "__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AuthoringJourney))
    report={"stage":"S06","passed":result.wasSuccessful(),"tests_run":result.testsRun,"failures":len(result.failures),"errors":len(result.errors),"skipped":len(result.skipped),"output":str(OUTPUT)}
    OUTPUT.mkdir(parents=True,exist_ok=True)
    (OUTPUT / "result.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
