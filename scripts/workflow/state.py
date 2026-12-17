"""Persist presentation tasks with revision checks, process locks and artifact receipts."""

import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

from jsonschema import validate, ValidationError
from intake import changed_materials, material_ledger, require_updated_claims, validate_plan


ROOT = Path(__file__).resolve().parents[2]
TASK_SCHEMA = json.loads((ROOT / "schemas/task.schema.json").read_text(encoding="utf-8"))
ADAPTER_SCHEMA = json.loads((ROOT / "schemas/adapter.schema.json").read_text(encoding="utf-8"))
SECTIONS = ("content", "design", "preview", "mapping", "protection", "terminology")
STAGES = ("intake", "content", "design", "preview", "generation", "localization", "qa", "delivery")


class StateConflict(ValueError):
    pass


class StateCommitUnverified(RuntimeError):
    def __init__(self, revision):
        self.revision = revision
        super().__init__(f"State was replaced at revision {revision}; read actual state before retrying")


def now():
    return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def intake_context(state):
    return {key: state[key] for key in ('work_plan', 'material_ledger') if key in state}


def context_hash(state):
    data = {key: state[key] for key in ("mode", "goal", "audience", "sources", "selection")}
    data.update(intake_context(state))
    data["confirmations"] = {key: value["data"] for key, value in state["confirmations"].items()}
    return fingerprint(data)


def artifacts(state):
    current = {}
    runs = sorted(state["runs"].values(), key=lambda run: run.get("recorded_revision", 0))
    for run in runs:
        if (run["status"] == "passed" and run.get("gate", "execution") == "execution"
                and run["context_hash"] == context_hash(state)):
            for item in run["outputs"]:
                current[os.path.normcase(os.path.normpath(item["path"]))] = item
    return sorted(current.values(), key=lambda item: item["path"])


def pending_runs(state):
    return [run for run in state["runs"].values()
            if run["context_hash"] == context_hash(state) and run["status"] != "passed"]


def blocking_issues(state):
    return [issue for issue in state["issues"] if
            (issue["severity"] in ("P0", "P1") and issue["status"] != "resolved")
            or (issue["severity"] == "P2" and (issue["status"] == "open"
                or (issue["status"] == "accepted" and not issue.get("acceptance_evidence", "").strip())))]


@contextmanager
def task_lock(directory, timeout=3):
    path = directory / ".state.lock"
    if not path.resolve().is_relative_to(directory.resolve()):
        raise ValueError("Lock file escapes the task directory")
    with path.open("a+b") as stream:
        if path.stat().st_size == 0:
            stream.write(b"\0")
            stream.flush()
        deadline = time.monotonic() + timeout
        while True:
            stream.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise StateConflict("Task is busy in another process")
                time.sleep(0.02)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_UN)


def new_state(task_id, goal, audience="", mode="create"):
    timestamp = now()
    return {"schema_version": 1, "task_id": task_id, "revision": 0, "mode": mode,
            "goal": goal, "audience": audience, "stage": "intake", "status": "draft",
            "sources": [], "confirmations": {}, "selection": None, "runs": {}, "issues": [],
            "history": [], "created_at": timestamp, "updated_at": timestamp}


class TaskStore:
    def __init__(self, workspace):
        self.workspace = Path(workspace).resolve()
        if not self.workspace.is_relative_to(ROOT):
            raise ValueError("Workspace must be inside the project")

    def directory(self, task_id):
        if not re.fullmatch(r"[\w.-]{1,96}", task_id) or task_id in (".", ".."):
            raise ValueError("Task ID contains unsupported path characters")
        directory = self.workspace / task_id
        if not directory.resolve().is_relative_to(self.workspace):
            raise ValueError("Task path escapes its workspace")
        return directory

    def read(self, task_id):
        directory = self.directory(task_id)
        path = directory / "state.json"
        if not path.resolve().is_relative_to(directory.resolve()):
            raise ValueError("State file escapes the task directory")
        state = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            raise ValueError("Task state must be a JSON object")
        if state.get("schema_version", 0) == 0:
            original = state
            state = new_state(task_id, original.get("goal", original.get("title", "待确认任务")), original.get("audience", ""), original.get("mode", "create"))
            state["revision"] = original.get("revision", 0)
            state["history"].append({"event": "legacy_read", "original": original})
        validate(state, TASK_SCHEMA)
        for run in state["runs"].values():
            validate({key: value for key, value in run.items() if key in ADAPTER_SCHEMA["properties"]}, ADAPTER_SCHEMA)
        if state["task_id"] != task_id:
            raise StateConflict("Stored task ID does not match the requested task")
        return state

    def write(self, directory, state):
        validate(state, TASK_SCHEMA)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, prefix=".state-", suffix=".tmp", delete=False) as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
            temporary = Path(stream.name)
        try:
            if json.loads(temporary.read_text(encoding="utf-8")) != state:
                raise ValueError("Temporary state read-back mismatch")
            os.replace(temporary, directory / "state.json")
            try:
                if json.loads((directory / "state.json").read_text(encoding="utf-8")) != state:
                    raise ValueError("Persisted state read-back mismatch")
            except (OSError, ValueError) as error:
                raise StateCommitUnverified(state["revision"]) from error
        finally:
            temporary.unlink(missing_ok=True)

    def create(self, task_id, goal, audience="", mode="create"):
        directory = self.directory(task_id)
        directory.mkdir(parents=True, exist_ok=True)
        with task_lock(directory):
            if (directory / "state.json").exists():
                raise StateConflict("Task already exists")
            state = new_state(task_id, goal, audience, mode)
            for name in ("inputs", "content", "preview", "pptx", "script", "qa"):
                (directory / name).mkdir(exist_ok=True)
            self.write(directory, state)
        return state

    def verify_outputs(self, directory, outputs):
        for item in outputs:
            if Path(item["path"]).is_absolute() or Path(item["path"]).parts[0] not in ("content", "preview", "pptx", "script", "qa"):
                raise ValueError("Artifact requires a relative path in a task output directory")
            path = (directory / item["path"]).resolve()
            if not path.is_relative_to(directory.resolve()):
                raise ValueError("Artifact path escapes the task directory")
            if path.relative_to(directory.resolve()).parts[0] not in ("content", "preview", "pptx", "script", "qa"):
                raise ValueError("Artifact cannot reference workflow metadata")
            if hashlib.sha256(path.read_bytes()).hexdigest().lower() != item["sha256"].lower():
                raise StateConflict("Artifact hash changed: " + item["path"])

    def mutate(self, task_id, expected_revision, action, payload):
        directory = self.directory(task_id)
        if not (directory / "state.json").is_file():
            raise FileNotFoundError("Task does not exist")
        with task_lock(directory):
            state = self.read(task_id)
            if state["revision"] != expected_revision:
                raise StateConflict(f"Revision mismatch: expected {expected_revision}, current {state['revision']}")
            if action in ('confirm', 'select', 'record-run', 'advance'):
                self.verify_materials(directory, state)
            if action == "guide":
                from guidance import guide
                state["history"].append({"event": "guidance", "guidance": guide(state, payload), "at": now()})
            elif action in ('plan', 'materials'):
                key = 'work_plan' if action == 'plan' else 'material_ledger'
                value = validate_plan(state['mode'], payload) if action == 'plan' else material_ledger(directory, payload)
                previous = state.get(key)
                if previous == value:
                    return state
                if action == 'materials':
                    require_updated_claims(previous or {}, value)
                state['history'].append({'event': key + '_changed', 'previous': previous,
                                         'confirmations': state['confirmations'], 'selection': state['selection'], 'at': now()})
                state.update({key: value, 'confirmations': {}, 'selection': None, 'stage': 'intake', 'status': 'draft'})
            elif action == "update":
                if set(payload) - {"goal", "audience", "sources", "issues"}:
                    raise ValueError("Unsupported task update fields")
                changed_context = any(key in payload and payload[key] != state[key] for key in ("goal", "audience", "sources"))
                if changed_context:
                    state["history"].append({"event": "confirmations_invalidated", "confirmations": state["confirmations"], "selection": state["selection"], "at": now()})
                    state.update(confirmations={}, selection=None, stage="intake", status="draft")
                if "issues" in payload and payload["issues"] != state["issues"]:
                    for run in state["runs"].values():
                        if run.get("gate") == "qa":
                            run["invalidated"] = True
                    state.update(stage="qa", status="ready")
                state.update(payload)
                if blocking_issues(state):
                    state.update(stage="qa", status="failed")
            elif action == "confirm":
                previous_context = context_hash(state)
                section = payload["section"]
                if section not in SECTIONS or not payload.get("evidence", "").strip():
                    raise ValueError("Confirmation section and user evidence are required")
                existing = state["confirmations"].get(section)
                data = payload.get("data", {})
                if existing and existing["data"] == data and existing["evidence"] == payload["evidence"]:
                    return state
                if existing and existing["data"] != data:
                    dependent = {"content": ("design", "preview"), "design": ("preview",)}.get(section, ())
                    invalidated = {key: state["confirmations"].pop(key) for key in dependent if key in state["confirmations"]}
                    state["history"].append({"event": "confirmation_changed", "section": section, "previous": existing, "invalidated": invalidated, "at": now()})
                    state.update(stage=section if section in STAGES else "intake", status="draft")
                state["confirmations"][section] = {"evidence": payload["evidence"], "data": data, "at": now()}
                if previous_context != context_hash(state) and state["status"] == "complete":
                    state.update(stage=section if section in STAGES else "intake", status="draft")
            elif action == "select":
                if not isinstance(payload.get("resource_id"), str) or not payload["resource_id"].strip():
                    raise ValueError("Selection requires a resource_id")
                if state["selection"] != payload:
                    invalidated = {key: state["confirmations"].pop(key) for key in ("design", "preview") if key in state["confirmations"]}
                    state["history"].append({"event": "selection_changed", "selection": state["selection"], "confirmations": invalidated, "at": now()})
                    state.update(selection=payload, stage="design", status="draft")
            elif action == "record-run":
                validate(payload, ADAPTER_SCHEMA)
                context = context_hash(state)
                existing = state["runs"].get(payload["run_id"])
                if existing:
                    if (existing["capability"], existing["input_hash"], existing["context_hash"]) != (payload["capability"], payload["input_hash"], context):
                        raise StateConflict("Run ID is already bound to different inputs or context")
                    if existing["status"] == "passed":
                        if all(existing.get(key) == value for key, value in payload.items()):
                            self.verify_outputs(directory, existing["outputs"])
                            return state
                        raise StateConflict("A successful run cannot be overwritten")
                if payload["status"] == "passed":
                    self.verify_outputs(directory, payload["outputs"])
                    if payload.get("gate") == "qa" and (not payload["outputs"] or not artifacts(state)):
                        raise ValueError("QA requires a report and current execution artifacts")
                attempt = (existing["attempt"] + 1) if existing and existing["status"] == "failed" else (existing["attempt"] if existing else 1)
                if existing:
                    state["history"].append({"event": "run_replaced", "previous": existing, "at": now()})
                state["runs"][payload["run_id"]] = {**payload, "context_hash": context,
                    "artifact_hash": fingerprint(artifacts(state)) if payload.get("gate") == "qa" else None,
                    "attempt": attempt, "recorded_revision": state["revision"] + 1, "at": now()}
                unresolved = pending_runs(state)
                state["status"] = "failed" if any(run["status"] == "failed" for run in unresolved) else ("running" if unresolved else "ready")
                if state["stage"] == "delivery":
                    state["stage"] = "qa"
            elif action == "advance":
                target = payload["stage"]
                if target not in STAGES:
                    raise ValueError("Unknown workflow stage")
                output = state.get('work_plan', {}).get('output')
                if ((output in ('html','both') and target == 'generation')
                        or (output in ('html', 'both') and target == 'delivery')):
                    from html_delivery import enabled as html_enabled,manifest as html_manifest,delivered as html_delivered
                    if not html_enabled(state):
                        raise StateConflict('Standalone HTML delivery is pending the M5 engine; a preview is not final delivery')
                    try:
                        html_delivered(self,state) if target=='delivery' else html_manifest(self,state)
                    except (ValueError,OSError,KeyError,TypeError) as error:
                        raise StateConflict('HTML delivery gate: '+str(error)) from error
                if pending_runs(state):
                    raise StateConflict("Finish or retry current-context runs before advancing")
                stage_requirements = {"design": ("content",), "preview": ("content", "design"), "generation": ("content", "design", "preview")}
                required = stage_requirements.get(target, ()) if state["mode"] in ("create", "html") else ()
                if target == "generation" and state["mode"] == "edit":
                    required = ("mapping", "protection")
                if target == "localization":
                    required = ("terminology", "protection")
                if any(section not in state["confirmations"] for section in required):
                    raise StateConflict("Required confirmations are missing")
                if target == "delivery":
                    required = {"create": ("content", "design", "preview"), "html": ("content", "design", "preview"),
                                "edit": ("mapping", "protection"), "translate": ("terminology", "protection")}[state["mode"]]
                    if any(section not in state["confirmations"] for section in required):
                        raise StateConflict("Required confirmations are missing")
                    if blocking_issues(state):
                        raise StateConflict("Blocking quality issues remain")
                    current_artifacts = artifacts(state)
                    qa = [run for run in state["runs"].values() if run["status"] == "passed" and run.get("gate") == "qa" and not run.get("invalidated")
                          and run["context_hash"] == context_hash(state) and run.get("artifact_hash") == fingerprint(current_artifacts)]
                    if not qa or not current_artifacts:
                        raise StateConflict("Current artifacts need a passing QA receipt")
                    self.verify_outputs(directory, current_artifacts)
                    self.verify_outputs(directory, max(qa, key=lambda run: run.get("recorded_revision", 0))["outputs"])
                state.update(stage=target, status="complete" if target == "delivery" else "ready")
            else:
                raise ValueError("Unknown task operation")
            state["revision"] += 1
            state["updated_at"] = now()
            state["history"].append({"event": action, "revision": state["revision"], "at": state["updated_at"]})
            self.write(directory, state)
            return state

    def verify_materials(self, directory, state):
        changes = changed_materials(directory, state)
        if changes:
            raise StateConflict('Material changed or is unavailable: ' + ', '.join(changes) + '; refresh the ledger and reconfirm')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=ROOT / "projects")
    parser.add_argument("action", choices=["create", "show", "resume", "update", "confirm", "select", "record-run", "advance", "guide", "plan", "materials"])
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--expected-revision", type=int)
    parser.add_argument("--goal", default="")
    parser.add_argument("--audience", default="")
    parser.add_argument("--mode", choices=["create", "edit", "translate", "html"], default="create")
    parser.add_argument("--data", type=Path)
    args = parser.parse_args()
    try:
        store = TaskStore(args.workspace)
        if args.action == "create":
            state = store.create(args.task_id, args.goal, args.audience, args.mode)
        elif args.action in ("show", "resume"):
            state = store.read(args.task_id)
        else:
            if args.expected_revision is None or args.data is None:
                raise ValueError("Mutation requires --expected-revision and --data")
            payload = json.loads(args.data.read_text(encoding="utf-8"))
            state = store.mutate(args.task_id, args.expected_revision, args.action, payload)
        result = {"stage": "workflow", "status": "passed", "task": state}
        if args.action in ('show', 'resume') and 'material_ledger' in state:
            result['changed_materials'] = changed_materials(store.directory(args.task_id), state)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as error:
        message = error.message + " at " + "/".join(map(str, error.absolute_path)) if isinstance(error, ValidationError) else str(error)
        print(json.dumps({"stage": "workflow", "status": "failed", "error_type": type(error).__name__, "error": message,
                          "commit_state": "unverified" if isinstance(error, StateCommitUnverified) else "not_committed"}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
