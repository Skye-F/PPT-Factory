"""Exercise task state from independent CLI processes and verify durable receipts."""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/workflow"))
from state import TaskStore, StateCommitUnverified

OUTPUT = ROOT / "tests/e2e/output" / ("workflow-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
WORKSPACE = OUTPUT / "tasks"


class WorkflowJourney(unittest.TestCase):
    def setUp(self):
        OUTPUT.mkdir(parents=True, exist_ok=True)
        self.task_id = self._testMethodName
        self.state = self.call("create", ["--goal", "公开状态测试", "--audience", "员工"])["task"]

    def call(self, action, extra=None, payload=None, expect=0, revision=None):
        command = [sys.executable, str(ROOT / "scripts/workflow/state.py"), "--workspace", str(WORKSPACE), action, "--task-id", self.task_id]
        if extra:
            command += extra
        if payload is not None:
            path = OUTPUT / f"payload-{self.task_id}-{len(list(OUTPUT.glob('payload-*')))}.json"
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            command += ["--data", str(path), "--expected-revision", str(self.state["revision"] if revision is None else revision)]
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, expect, result.stdout + result.stderr)
        response = json.loads(result.stdout)
        if "task" in response:
            self.state = response["task"]
        return response

    def confirm_all(self):
        for section in ("content", "design", "preview"):
            self.call("confirm", payload={"section": section, "evidence": "公开测试操作者明确同意", "data": {"version": 1}})

    def output(self, name, content="public output"):
        path = WORKSPACE / self.task_id / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return {"path": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    def receipt(self, run_id, outputs, gate="execution", status="passed"):
        result = {"run_id": run_id, "capability": "public-fixture:" + gate, "input_hash": "a" * 64,
                  "status": status, "outputs": outputs, "gate": gate}
        if status == "failed":
            result["error"] = "Public fixture failure"
        return result

    def test_user_failure_resume_retry_and_delivery(self):
        self.confirm_all()
        self.call("advance", payload={"stage": "generation"})
        failed = self.receipt("generate-1", [], status="failed")
        self.call("record-run", payload=failed)
        self.assertEqual(self.state["status"], "failed")
        confirmations = self.state["confirmations"]
        self.call("resume")
        self.assertEqual(self.state["confirmations"], confirmations)
        self.call("advance", payload={"stage": "qa"}, expect=1)
        generated = self.receipt("generate-1", [self.output("content/result.txt")])
        self.call("record-run", payload=generated)
        self.assertEqual(self.state["runs"]["generate-1"]["attempt"], 2)
        self.assertTrue(any(item["event"] == "run_replaced" and item["previous"]["status"] == "failed" for item in self.state["history"]))
        self.call("advance", payload={"stage": "qa"})
        qa = self.receipt("qa-1", [self.output("qa/report.json", '{"result":"fixture"}')], gate="qa")
        self.call("record-run", payload=qa)
        self.call("advance", payload={"stage": "delivery"})
        self.assertEqual(self.state["status"], "complete")

    def test_success_receipt_is_idempotent_and_cannot_be_overwritten(self):
        receipt = self.receipt("stable", [self.output("content/result.txt")])
        self.call("record-run", payload=receipt)
        revision = self.state["revision"]
        before = (WORKSPACE / self.task_id / "state.json").read_bytes()
        self.call("record-run", payload=receipt)
        self.assertEqual(self.state["revision"], revision)
        self.assertEqual((WORKSPACE / self.task_id / "state.json").read_bytes(), before)
        self.call("record-run", payload={**receipt, "status": "failed", "error": "wrong overwrite"}, expect=1)
        self.assertEqual((WORKSPACE / self.task_id / "state.json").read_bytes(), before)

    def test_stale_revision_and_parallel_writers(self):
        paths = []
        for value in ("A", "B"):
            path = OUTPUT / (self.task_id + value + ".json")
            path.write_text(json.dumps({"audience": value}), encoding="utf-8")
            paths.append(path)
        commands = [[sys.executable, str(ROOT / "scripts/workflow/state.py"), "--workspace", str(WORKSPACE),
                     "update", "--task-id", self.task_id, "--expected-revision", "0", "--data", str(path)] for path in paths]
        processes = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for command in commands]
        results = [(process.communicate(timeout=15), process.returncode) for process in processes]
        self.assertEqual(sorted(code for _, code in results), [0, 1])
        self.call("resume")
        self.assertEqual(self.state["revision"], 1)
        before = (WORKSPACE / self.task_id / "state.json").read_bytes()
        self.call("update", payload={"audience": "stale"}, revision=0, expect=1)
        self.assertEqual((WORKSPACE / self.task_id / "state.json").read_bytes(), before)

    def test_constraint_and_selection_changes_invalidate_confirmations(self):
        self.confirm_all()
        self.call("select", payload={"resource_id": "frontend-slides:style:preset-paper-ink"})
        self.assertIn("content", self.state["confirmations"])
        self.assertNotIn("design", self.state["confirmations"])
        self.call("update", payload={"audience": "新的受众"})
        self.assertEqual(self.state["confirmations"], {})
        self.assertIsNone(self.state["selection"])
        self.assertTrue(any(item["event"] == "confirmations_invalidated" for item in self.state["history"]))

    def test_delivery_rechecks_artifacts_and_qa_manifest(self):
        self.confirm_all()
        self.call("record-run", payload=self.receipt("generate", [self.output("content/v1.txt")]))
        self.call("record-run", payload=self.receipt("qa", [self.output("qa/report.json")], gate="qa"))
        self.call("record-run", payload=self.receipt("new-generation", [self.output("content/v2.txt")]))
        self.call("advance", payload={"stage": "delivery"}, expect=1)
        self.call("record-run", payload=self.receipt("qa-new", [self.output("qa/report-new.json")], gate="qa"))
        self.call("advance", payload={"stage": "delivery"})
        (WORKSPACE / self.task_id / "content/v2.txt").write_text("changed after QA", encoding="utf-8")
        self.call("advance", payload={"stage": "delivery"}, expect=1)

    def test_invalid_hash_path_and_missing_qa_do_not_mutate_state(self):
        before = (WORKSPACE / self.task_id / "state.json").read_bytes()
        receipt = self.receipt("bad", [{"path": "../outside.txt", "sha256": "a" * 64}])
        self.call("record-run", payload=receipt, expect=1)
        receipt = self.receipt("bad", [self.output("content/file.txt")])
        receipt["outputs"][0]["sha256"] = "0" * 64
        self.call("record-run", payload=receipt, expect=1)
        self.call("advance", payload={"stage": "delivery"}, expect=1)
        self.assertEqual((WORKSPACE / self.task_id / "state.json").read_bytes(), before)

    def test_same_path_regeneration_replaces_current_manifest(self):
        self.confirm_all()
        self.call("record-run", payload=self.receipt("new", [], status="failed"))
        self.call("record-run", payload=self.receipt("old", [self.output("pptx/result.pptx", "old")]))
        self.call("record-run", payload=self.receipt("qa-old", [self.output("qa/old.json")], gate="qa"))
        self.call("record-run", payload=self.receipt("new", [self.output("pptx/result.pptx", "new")]))
        self.call("advance", payload={"stage": "delivery"}, expect=1)
        self.call("record-run", payload=self.receipt("qa-new", [self.output("qa/new.json")], gate="qa"))
        self.call("advance", payload={"stage": "delivery"})
        self.assertEqual(self.state["status"], "complete")
        self.assertIn("old", self.state["runs"])

    def test_unrelated_success_cannot_mask_running_or_failed_work(self):
        self.confirm_all()
        self.call("record-run", payload=self.receipt("base", [self.output("pptx/base.pptx")]))
        self.call("record-run", payload=self.receipt("qa", [self.output("qa/base.json")], gate="qa"))
        for status in ("running", "failed"):
            self.call("record-run", payload=self.receipt("pending", [], status=status))
            self.call("record-run", payload=self.receipt("unrelated-" + status, []))
            self.assertEqual(self.state["status"], status)
            self.call("advance", payload={"stage": "delivery"}, expect=1)
        self.call("record-run", payload=self.receipt("pending", [self.output("pptx/base.pptx", "retry")]))
        self.call("record-run", payload=self.receipt("qa-new", [self.output("qa/new.json")], gate="qa"))
        self.call("advance", payload={"stage": "delivery"})

    def test_first_additional_confirmation_revokes_complete(self):
        self.confirm_all()
        self.call("record-run", payload=self.receipt("base", [self.output("pptx/base.pptx")]))
        self.call("record-run", payload=self.receipt("qa", [self.output("qa/base.json")], gate="qa"))
        self.call("advance", payload={"stage": "delivery"})
        self.call("confirm", payload={"section": "terminology", "evidence": "同意新增术语", "data": {"AI": "AI"}})
        self.assertNotEqual(self.state["status"], "complete")
        self.call("advance", payload={"stage": "delivery"}, expect=1)

    def test_serious_issues_cannot_be_accepted_as_resolved(self):
        self.confirm_all()
        self.call("record-run", payload=self.receipt("generate", [self.output("content/file.txt")]))
        self.call("record-run", payload=self.receipt("qa", [self.output("qa/report.json")], gate="qa"))
        self.call("update", payload={"issues": [{"severity": "P1", "status": "accepted", "message": "unresolved fixture defect"}]})
        self.call("advance", payload={"stage": "delivery"}, expect=1)

    def test_issue_changes_invalidate_previous_qa_and_complete_status(self):
        self.confirm_all()
        self.call("record-run", payload=self.receipt("generate", [self.output("content/file.txt")]))
        self.call("record-run", payload=self.receipt("qa", [self.output("qa/report.json")], gate="qa"))
        self.call("advance", payload={"stage": "delivery"})
        self.call("update", payload={"issues": [{"severity": "P2", "status": "open", "message": "needs review"}]})
        self.assertEqual(self.state["status"], "failed")
        self.assertEqual(self.state["stage"], "qa")
        self.call("update", payload={"issues": [{"severity": "P2", "status": "resolved", "message": "needs review"}]})
        self.call("advance", payload={"stage": "delivery"}, expect=1)
        self.call("record-run", payload=self.receipt("qa-new", [self.output("qa/report-new.json")], gate="qa"))
        self.call("advance", payload={"stage": "delivery"})

    def test_confirmation_change_invalidates_downstream_and_replay_is_noop(self):
        self.confirm_all()
        before = self.state["revision"]
        self.call("confirm", payload={"section": "preview", "evidence": "公开测试操作者明确同意", "data": {"version": 1}})
        self.assertEqual(self.state["revision"], before)
        self.call("confirm", payload={"section": "content", "evidence": "公开测试操作者调整内容", "data": {"version": 2}})
        self.assertNotIn("design", self.state["confirmations"])
        self.assertNotIn("preview", self.state["confirmations"])
        self.call("advance", payload={"stage": "generation"}, expect=1)

    def test_legacy_read_is_nondestructive_and_future_version_rejected(self):
        path = WORKSPACE / self.task_id / "state.json"
        path.write_text(json.dumps({"title": "旧任务", "revision": 0}, ensure_ascii=False), encoding="utf-8")
        before = path.read_bytes()
        self.call("resume")
        self.assertEqual(self.state["schema_version"], 1)
        self.assertEqual(self.state["confirmations"], {})
        self.assertEqual(path.read_bytes(), before)
        self.call("update", payload={"audience": "新受众"})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["schema_version"], 1)
        current = json.loads(path.read_text(encoding="utf-8"))
        current["schema_version"] = 2
        path.write_text(json.dumps(current), encoding="utf-8")
        self.call("resume", expect=1)

    def test_corrupt_state_is_rejected_without_replacement(self):
        path = WORKSPACE / self.task_id / "state.json"
        for content in ('{partial', '[]', '{"schema_version":1}'):
            path.write_text(content, encoding="utf-8")
            before = path.read_bytes()
            self.call("resume", expect=1)
            self.call("update", payload={"audience": "不得覆盖坏状态"}, expect=1)
            self.assertEqual(path.read_bytes(), before)

    def test_crashed_process_releases_lock_and_preserves_old_state(self):
        directory = WORKSPACE / self.task_id
        before = (directory / "state.json").read_bytes()
        script = (
            "import sys,os; from pathlib import Path; "
            f"sys.path.insert(0,{str(ROOT / 'scripts/workflow')!r}); from state import task_lock; "
            f"directory=Path({str(directory)!r}); "
            "lock=task_lock(directory); lock.__enter__(); "
            "(directory/'.state-crashed.tmp').write_text('{partial'); os._exit(17)"
        )
        process = subprocess.run([sys.executable, "-c", script], capture_output=True, timeout=10)
        self.assertEqual(process.returncode, 17)
        self.assertEqual((directory / "state.json").read_bytes(), before)
        self.call("update", payload={"audience": "恢复执行"})
        self.assertEqual(self.state["revision"], 1)

    def test_post_replace_failure_reports_committed_uncertainty(self):
        store = TaskStore(WORKSPACE)
        original = Path.read_text
        state_path = WORKSPACE / self.task_id / "state.json"
        calls = 0

        def read(path, *args, **kwargs):
            nonlocal calls
            if path == state_path:
                calls += 1
                if calls == 2:
                    raise OSError("public simulated read-back failure")
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            with self.assertRaises(StateCommitUnverified):
                store.mutate(self.task_id, 0, "update", {"audience": "committed"})
        self.call("resume")
        self.assertEqual(self.state["revision"], 1)
        self.assertEqual(self.state["audience"], "committed")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(WorkflowJourney)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"stage": "S03", "passed": result.wasSuccessful(), "tests_run": result.testsRun,
              "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped), "output": str(OUTPUT)}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
