"""Exercise fixture generation and optional real PowerPoint rendering from user entry points."""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from pptx import Presentation
from powerpoint_worker import run_worker


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/public"
OUTPUT = ROOT / "tests/e2e/output" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")


class EnvironmentJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        cls.content = json.loads((FIXTURE / "deck.json").read_text(encoding="utf-8"))
        cls.fixture_hash = hashlib.sha256((FIXTURE / "deck.json").read_bytes()).hexdigest()
        cls.doctor = subprocess.run(
            [sys.executable, str(ROOT / "scripts/doctor.py"), "--output", str(OUTPUT / "doctor.json")],
            text=True, encoding="utf-8", capture_output=True, timeout=30,
        )
        cls.environment = json.loads(cls.doctor.stdout)
        if not cls.environment.get("checks", {}).get("pptxgenjs"):
            raise RuntimeError("PptxGenJS missing: " + cls.doctor.stdout)
        cls.decks = []
        for number in range(2):
            deck = OUTPUT / f"fixture-{number}.pptx"
            subprocess.run(
                [cls.environment["node"]["executable"], str(FIXTURE / "create_deck.cjs"), "--output", str(deck),
                 "--pptxgenjs", cls.environment["node"]["packages"]["pptxgenjs"]["path"]],
                capture_output=True, text=True, encoding="utf-8", check=True, timeout=45,
            )
            cls.decks.append(deck)

    def test_environment_report_readback(self):
        self.assertEqual(self.doctor.returncode, 0, self.doctor.stdout)
        self.assertEqual(json.loads((OUTPUT / "doctor.json").read_text(encoding="utf-8")), self.environment)
        self.assertFalse(self.environment["powerpoint"]["com_verified"])

    def test_missing_powerpoint_has_diagnostic(self):
        environment = dict(os.environ, PPT_FACTORY_POWERPOINT=str(OUTPUT / "missing-powerpoint.exe"))
        result = subprocess.run([sys.executable, str(ROOT / "scripts/doctor.py")], env=environment,
                                capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 1)
        self.assertIn({"component": "powerpoint", "reason": "not_found"}, json.loads(result.stdout)["issues"])

    def test_repeatable_native_content_and_source_protection(self):
        for file in self.decks:
            deck = Presentation(file)
            self.assertEqual(len(deck.slides), 3)
            for slide, expected in zip(deck.slides, self.content["slides"]):
                texts = [shape.text for shape in slide.shapes if shape.has_text_frame]
                self.assertIn(expected["title"], texts)
                self.assertIn(self.content["brand"], texts)
                self.assertIn(expected["notes"], slide.notes_slide.notes_text_frame.text)
            second = deck.slides[1]
            table = next(shape.table for shape in second.shapes if shape.has_table)
            chart = next(shape.chart for shape in second.shapes if shape.has_chart)
            self.assertEqual(table.cell(1, 1).text, "120")
            self.assertEqual(list(chart.series[0].values), [80.0, 100.0, 120.0])
            with ZipFile(file) as archive:
                self.assertEqual(len([name for name in archive.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml")]), 3)
        self.assertEqual(hashlib.sha256((FIXTURE / "deck.json").read_bytes()).hexdigest(), self.fixture_hash)

    def test_invalid_input_is_rejected_before_powerpoint(self):
        source = FIXTURE / "invalid-presentation.txt"
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        destination = OUTPUT / "invalid-input"
        result = subprocess.run(
            ["powershell", "-NoProfile", "-File", str(ROOT / "tests/e2e/render_powerpoint.ps1"),
             "-Source", str(source), "-OutputDir", str(destination)],
            capture_output=True, timeout=20,
        )
        self.assertEqual(result.returncode, 1)
        report = json.loads((destination / "readback.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(report["stage"], "validate_input")
        self.assertEqual(report["status"], "failed")
        self.assertNotIn("powerpoint_pid", report)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), source_hash)

    def test_worker_timeout_records_failure(self):
        code, report = run_worker("unused.pptx", OUTPUT / "timeout", timeout=0.1,
                                  command=[sys.executable, "-c", "import time; time.sleep(5)"])
        self.assertEqual(code, 124)
        self.assertEqual(report["stage"], "powerpoint_timeout")
        self.assertEqual(report["cleanup"], "manual_review_required")
        self.assertEqual(json.loads((OUTPUT / "timeout/readback.json").read_text(encoding="utf-8")), report)

    def test_cleanup_timeout_keeps_original_failure_report(self):
        destination = OUTPUT / "cleanup-timeout"
        destination.mkdir()
        (destination / "worker-state.json").write_text(json.dumps({"owned": True, "powerpoint_pid": 1234, "start_ticks": 42}), encoding="utf-8")
        with patch("powerpoint_worker.subprocess.run", side_effect=[
            subprocess.TimeoutExpired("worker", 0.1), subprocess.TimeoutExpired("cleanup", 15),
        ]):
            code, report = run_worker("unused.pptx", destination, timeout=0.1)
        self.assertEqual(code, 124)
        self.assertEqual(report["stage"], "powerpoint_timeout")
        self.assertEqual(report["cleanup"], "manual_review_required")
        self.assertIn("TimeoutExpired", report["cleanup_error"])
        self.assertEqual(json.loads((destination / "readback.json").read_text(encoding="utf-8")), report)

    @unittest.skipUnless(os.environ.get("PPT_FACTORY_E2E_POWERPOINT") == "1", "Set PPT_FACTORY_E2E_POWERPOINT=1 for desktop verification")
    def test_real_powerpoint_open_render_readback_twice(self):
        from PIL import Image
        for number, source in enumerate(self.decks):
            destination = OUTPUT / f"render-{number}"
            source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
            code, report = run_worker(source, destination)
            self.assertEqual(code, 0, json.dumps(report, ensure_ascii=False))
            self.assertEqual(report["slide_count"], 3)
            self.assertEqual(report["png_count"], 3)
            self.assertEqual(report["slides"][1]["tables"], 1)
            self.assertEqual(report["slides"][1]["charts"], 1)
            self.assertIn("120", report["slides"][1]["table_cells"])
            self.assertEqual(report["slides"][1]["table_cells"], ["项目", "本期", "测试数量", "120"])
            self.assertEqual(report["slides"][1]["chart_values"], [80, 100, 120])
            self.assertEqual(report["slides"][1]["chart_labels"], ["一月", "二月", "三月"])
            for slide, expected in zip(report["slides"], self.content["slides"]):
                self.assertIn(expected["title"], slide["texts"])
                self.assertIn(expected["body"], slide["texts"])
                self.assertGreaterEqual(slide["shapes"], 5)
                self.assertIn(expected["notes"], "\n".join(slide["notes"]))
            for png in destination.glob("*.PNG"):
                with Image.open(png) as image:
                    self.assertEqual(image.size, (1600, 900))
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), source_hash)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(EnvironmentJourney)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"stage": "S01", "passed": result.wasSuccessful(), "tests_run": result.testsRun,
              "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped), "output": str(OUTPUT)}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
