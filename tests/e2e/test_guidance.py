"""Replay public guidance journeys through the real CLI; no model or WorkBuddy claim."""

from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "tests/e2e/output" / ("guidance-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
WORKSPACE = OUTPUT / "tasks"


class GuidanceJourney(unittest.TestCase):
    def setUp(self):
        OUTPUT.mkdir(parents=True, exist_ok=True)
        self.sequence = 0

    def call(self, action, payload=None, mode="create", expect=0):
        command = [sys.executable, str(ROOT / "scripts/workflow/state.py"), "--workspace", str(WORKSPACE),
                   action, "--task-id", self.task_id]
        if action == "create":
            command += ["--goal", "公开产品培训", "--mode", mode]
        if payload is not None:
            path = OUTPUT / f"{self.task_id}-{self.sequence}.json"
            self.sequence += 1
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            command += ["--data", str(path), "--expected-revision", str(self.state["revision"])]
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, expect, result.stdout + result.stderr)
        response = json.loads(result.stdout)
        if "task" in response:
            self.state = response["task"]
        return response

    def guide(self, payload):
        self.call("guide", payload)
        return next(event["guidance"] for event in reversed(self.state["history"]) if event["event"] == "guidance")

    def test_four_entry_journeys(self):
        for intent, mode, route in (("theme", "create", "coauthor"), ("materials", "create", "content_review"),
                                    ("edit", "edit", "native_inspect"), ("translate", "translate", "localization")):
            with self.subTest(intent=intent):
                self.task_id = self._testMethodName + "-" + intent
                self.call("create", mode=mode)
                result = self.guide({"intent": intent})
                self.assertEqual(result["route"], route)
                self.assertLessEqual(len(result["questions"]), 1)
                self.assertEqual(self.state["confirmations"], {})
                self.call("resume")
                self.assertEqual(self.state["history"][-2]["guidance"], result)
                again = self.guide({})
                self.assertFalse(set(item["id"] for item in result["questions"]) & set(item["id"] for item in again["questions"]))
                self.assertLessEqual(len(again["questions"]), 1)
                self.assertEqual(again["options"], [])

    def test_declined_choice_is_not_repeated_but_explicit_request_reopens(self):
        self.task_id = self._testMethodName
        self.call("create")
        result = self.guide({"intent": "theme", "choices": {"translation": "declined", "reuse": "skipped"}})
        self.assertNotIn("translation", [item["id"] for item in result["options"]])
        self.call("resume")
        self.call("advance", {"stage": "qa"})
        self.assertEqual(self.guide({})["options"], [])
        result = self.guide({"requested_features": ["translation"]})
        self.assertEqual([item["id"] for item in result["options"]], ["translation"])
        self.assertEqual(result["decisions"]["translation"], "declined")

    def test_known_context_is_reused_without_false_confirmation(self):
        self.task_id = self._testMethodName
        self.call("create")
        self.call("update", {"audience": "新员工"})
        result = self.guide({"intent": "materials", "answers": {"purpose": "学会流程", "desired_action": "独立操作", "evidence": "公开说明书"},
                             "choices": {"brainstorm": "accepted", "gallery": "accepted"}})
        self.assertEqual(result["questions"], [])
        self.assertEqual(result["missing_answers"], [])
        self.assertEqual(self.state["confirmations"], {})
        self.call("advance", {"stage": "generation"}, expect=1)

    def test_audience_change_invalidates_confirmations_without_losing_preferences(self):
        self.task_id = self._testMethodName
        self.call("create")
        self.guide({"choices": {"translation": "declined"}})
        for section in ("content", "design", "preview"):
            self.call("confirm", {"section": section, "evidence": "测试操作者明确确认", "data": {"version": 1}})
        self.call("update", {"audience": "管理人员"})
        result = self.guide({})
        self.assertNotIn("audience", [item["id"] for item in result["questions"]])
        self.assertEqual(self.state["confirmations"], {})
        self.assertEqual(result["decisions"]["translation"], "declined")

    def test_invalid_route_answers_and_choices_leave_state_unchanged(self):
        self.task_id = self._testMethodName
        self.call("create")
        path = WORKSPACE / self.task_id / "state.json"
        before = path.read_bytes()
        for payload in ({"intent": "translate"}, {"answers": {"fake_statistic": "50%"}},
                        {"choices": {"translation": "automatically_confirmed"}}, {"requested_features": ["fake"]}):
            self.call("guide", payload, expect=1)
            self.assertEqual(path.read_bytes(), before)

    def test_user_can_skip_questions_without_fabricating_answers(self):
        self.task_id = self._testMethodName
        self.call("create")
        result = self.guide({"skip_questions": True})
        self.assertEqual(result["questions"], [])
        self.assertTrue(result["missing_answers"])
        self.assertEqual(result["answers"], {})
        self.call("resume")
        self.assertEqual(self.guide({})["questions"], [])
        self.assertTrue(self.guide({"skip_questions": False})["questions"])

    def test_content_discussion_is_explicit_reuses_context_and_never_confirms_or_generates(self):
        self.task_id=self._testMethodName;self.call('create');self.call('update',{'audience':'内部培训者'})
        self.guide({'intent':'theme','answers':{'purpose':'先讨论培训结构','evidence':'已有两种案例但来源需核实','desired_action':'比较结构取舍'},'choices':{'gallery':'declined','modular_ui':'accepted'}})
        result=self.guide({'intent':'discuss'});self.assertEqual(result['route'],'coauthor');self.assertEqual(result['execution_policy'],'content_only_no_generation');self.assertEqual(result['questions'],[]);self.assertEqual(result['options'],[]);self.assertNotIn('modular',result)
        self.call('resume');again=self.guide({});self.assertEqual(again['execution_policy'],'content_only_no_generation');self.assertEqual(again['answers'],result['answers']);self.assertEqual(self.state['confirmations'],{});self.assertEqual(self.state['runs'],{});self.assertFalse(list((WORKSPACE/self.task_id).rglob('*.pptx')))
        production=self.guide({'intent':'materials'});self.assertNotIn('execution_policy',production);self.assertEqual(production['questions'],[]);self.assertNotIn('gallery',[o['id'] for o in production['options']]);self.assertIn('modular',production)

    def test_discussion_does_not_retype_an_existing_protected_edit_task(self):
        self.task_id=self._testMethodName;self.call('create',mode='edit');path=WORKSPACE/self.task_id/'state.json';before=path.read_bytes();self.call('guide',{'intent':'discuss'},expect=1);self.assertEqual(path.read_bytes(),before)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(GuidanceJourney))
    report = {"stage": "S04", "kind": "deterministic_cli_replay", "passed": result.wasSuccessful(), "tests_run": result.testsRun,
              "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped), "output": str(OUTPUT)}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
