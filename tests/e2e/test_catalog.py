"""User journeys for complete resource discovery and invalid source diagnostics."""

from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "tests/e2e/output" / ("catalog-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))


class CatalogJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUTPUT.mkdir(parents=True)
        cls.catalog_path = OUTPUT / "resources.json"
        cls.command = [sys.executable, str(ROOT / "scripts/catalog/scan.py")]
        result = subprocess.run(cls.command + ["--output", str(cls.catalog_path)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        cls.catalog = json.loads(cls.catalog_path.read_text(encoding="utf-8"))

    def test_full_design_inventory_matches_installed_resources(self):
        counts = self.catalog["summary"]["by_kind"]
        self.assertEqual(counts["style"], 12 + 34 + 2)
        base = ROOT / ".agents/skills/ppt-master/templates"
        self.assertEqual(counts["layout"], len(list((base / "layouts").rglob("*.svg"))) + len(list((base / "decks").rglob("*.svg"))))
        self.assertEqual(counts["chart"], len(list((base / "charts").glob("*.svg"))))
        self.assertEqual(counts["table"], len(list((base / "tables").glob("*.svg"))))
        for kind, family in (("brand", "brands"), ("method", "styles"), ("layout_set", "layouts"), ("deck", "decks")):
            expected = json.loads((base / family / f"{family}_index.json").read_text(encoding="utf-8"))
            self.assertEqual(counts[kind], len(expected))
        self.assertEqual(len({item["id"] for item in self.catalog["resources"]}), len(self.catalog["resources"]))

    def test_every_design_entry_resolves_and_fingerprint_matches(self):
        for item in self.catalog["resources"]:
            path = ROOT / item["path"]
            self.assertTrue(path.is_file(), item["id"])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item["fingerprint"])
            self.assertEqual(item["verification"], "discovered")

    def test_user_can_list_all_styles_and_repeat_scan(self):
        result = subprocess.run(self.command + ["--list", "--kind", "style"], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(len(json.loads(result.stdout)["resources"]), 48)
        repeated = OUTPUT / "repeated.json"
        result = subprocess.run(self.command + ["--output", str(repeated)], capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(repeated.read_text(encoding="utf-8")), self.catalog)

    def test_user_can_expand_all_icon_and_sound_collections(self):
        path = OUTPUT / "expanded.json"
        result = subprocess.run(self.command + ["--expand-assets", "--output", str(path)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout)
        expanded = json.loads(path.read_text(encoding="utf-8"))
        base = ROOT / ".agents/skills/ppt-master/templates"
        self.assertEqual(expanded["summary"]["by_kind"]["icon"], len(list((base / "icons").rglob("*.svg"))))
        self.assertEqual(expanded["summary"]["by_kind"]["sound"], len(list((base / "sounds").rglob("*.wav"))))
        self.assertEqual(len({item["id"] for item in expanded["resources"]}), len(expanded["resources"]))

    def create_invalid_root(self, name):
        root = OUTPUT / name
        (root / "config").mkdir(parents=True)
        (root / "schemas").mkdir()
        shutil.copyfile(ROOT / "schemas/catalog.schema.json", root / "schemas/catalog.schema.json")
        (root / ".agents/skills/guizang-ppt-skill").mkdir(parents=True)
        (root / "config/skills-lock.json").write_text(json.dumps([{"name": "guizang-ppt-skill", "repo": "public-test", "commit": "fixture", "license": "AGPL-3.0"}]), encoding="utf-8")
        config = {"schema_version": 1, "skills_root": ".agents/skills", "sources_lock": "config/skills-lock.json", "sources": [
            {"skill": "guizang-ppt-skill", "parser": "html_styles", "styles": [
                {"id": "same", "name": "Public fixture", "path": "missing.html"},
                {"id": "same", "name": "Duplicate fixture", "path": "missing.html"}
            ]}
        ]}
        (root / "config/resources.json").write_text(json.dumps(config), encoding="utf-8")
        return root

    def test_missing_resource_and_duplicate_id_are_reported(self):
        root = self.create_invalid_root("invalid-resources")
        result = subprocess.run(self.command + ["--root", str(root)], capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 1)
        issues = json.loads(result.stdout)["issues"]
        self.assertEqual({item["code"] for item in issues}, {"missing_resource", "duplicate_id"})

    def test_corrupt_configuration_is_structured_failure(self):
        root = self.create_invalid_root("corrupt-index")
        (root / "config/resources.json").write_text("{broken", encoding="utf-8")
        result = subprocess.run(self.command + ["--root", str(root)], capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report["stage"], "catalog_scan")
        self.assertEqual(report["error_type"], "JSONDecodeError")

    def test_subcapabilities_cover_all_locked_skills_and_resolve_entries(self):
        destination = OUTPUT / "capabilities.json"
        result = subprocess.run(self.command + ["--capabilities", "--output", str(destination)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout)
        inventory = json.loads(destination.read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "config/skills-lock.json").read_text(encoding="utf-8"))
        self.assertEqual({item["id"] for item in inventory["skills"]}, {item["name"] for item in lock})
        self.assertEqual(len({item["id"] for item in inventory["capabilities"]}), len(inventory["capabilities"]))
        self.assertEqual(len(inventory["conflicts"]), 12)
        for item in inventory["capabilities"]:
            path = ROOT / item["entry"]
            self.assertTrue(path.is_file(), item["id"])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item["fingerprint"])
            self.assertEqual(item["verification"], "local_documented_not_run")
            self.assertTrue(item["fallback"])
            self.assertTrue(item["permissions"])

    def create_frontend_root(self, name, index_value):
        root = self.create_invalid_root(name)
        directory = root / ".agents/skills/frontend-slides"
        directory.mkdir()
        (directory / "STYLE_PRESETS.md").write_text("### 1. Public Style\n", encoding="utf-8")
        (directory / "index.json").write_text(json.dumps(index_value), encoding="utf-8")
        lock = [{"name": "frontend-slides", "repo": "public-test", "commit": "fixture", "license": "MIT"}]
        (root / "config/skills-lock.json").write_text(json.dumps(lock), encoding="utf-8")
        config = {"skills_root": ".agents/skills", "sources_lock": "config/skills-lock.json", "sources": [
            {"skill": "frontend-slides", "parser": "frontend", "presets": "STYLE_PRESETS.md", "index": "index.json"}
        ]}
        (root / "config/resources.json").write_text(json.dumps(config), encoding="utf-8")
        return root, config

    def test_valid_json_with_wrong_index_structure_has_diagnostic(self):
        root, _ = self.create_frontend_root("wrong-index-shape", [])
        result = subprocess.run(self.command + ["--root", str(root)], capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid_index", {item["code"] for item in json.loads(result.stdout)["issues"]})

    def test_index_and_preset_cannot_read_outside_selected_root(self):
        sentinel = OUTPUT / "outside-index.json"
        sentinel.write_text('{"templates": []}', encoding="utf-8")
        for field in ("index", "presets"):
            root, config = self.create_frontend_root("outside-" + field, {"templates": []})
            config["sources"][0][field] = str(sentinel)
            (root / "config/resources.json").write_text(json.dumps(config), encoding="utf-8")
            result = subprocess.run(self.command + ["--root", str(root)], capture_output=True, text=True, encoding="utf-8", timeout=20)
            self.assertEqual(result.returncode, 1)
            self.assertTrue(any("Path outside catalog root" in item["detail"] for item in json.loads(result.stdout)["issues"]))

    def test_wrong_nested_sound_structure_is_reported(self):
        root = self.create_invalid_root("wrong-sound-shape")
        (root / "config/skills-lock.json").write_text(json.dumps([{"name": "ppt-master", "repo": "public-test", "commit": "fixture", "license": "MIT"}]), encoding="utf-8")
        configuration = {"skills_root": ".agents/skills", "sources_lock": "config/skills-lock.json", "sources": [
            {"skill": "ppt-master", "parser": "master", "templates": "templates"}
        ]}
        (root / "config/resources.json").write_text(json.dumps(configuration), encoding="utf-8")
        sound_root = root / ".agents/skills/ppt-master/templates/sounds"
        sound_root.mkdir(parents=True)
        (sound_root / "sounds_index.json").write_text('{"sources": [], "sounds": []}', encoding="utf-8")
        result = subprocess.run(self.command + ["--root", str(root)], capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 1)
        issues = json.loads(result.stdout)["issues"]
        self.assertTrue(any(item["code"] == "invalid_index" and "sounds_index.json" in item["path"] for item in issues))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CatalogJourney)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report = {"stage": "S02", "passed": result.wasSuccessful(), "tests_run": result.testsRun,
              "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped), "output": str(OUTPUT)}
    (OUTPUT / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
