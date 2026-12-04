"""Prepare, confirm and copy an exact native candidate through the shared task contract."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

from scene import ROOT, compose
from preserve import preserve
sys.path.insert(0, str(ROOT / "scripts/workflow"))
sys.path.insert(0, str(ROOT / "scripts/preview"))
sys.path.insert(0, str(ROOT / "scripts"))
from state import TaskStore, StateConflict, fingerprint
from doctor import inspect_environment
from powerpoint import run_worker
from html_scene import scene_html, rendered_html


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(state):
    return {"mode": state["mode"], "goal": state["goal"], "audience": state["audience"], "sources": state["sources"],
            "selection": state["selection"], "content": state["confirmations"].get("content", {}).get("data"),
            "design": state["confirmations"].get("design", {}).get("data")}


def output_entry(directory, path):
    path = path.resolve()
    if not path.is_relative_to(directory.resolve()):
        raise ValueError("Output escapes the task directory")
    return {"path": path.relative_to(directory.resolve()).as_posix(), "sha256": digest(path)}


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    if json.loads(path.read_text(encoding="utf-8")) != data:
        raise ValueError("JSON read-back mismatch")


def validate_run_id(run_id):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", run_id):
        raise ValueError("Run ID must use letters, digits, underscores or dashes")


def prepare(store, state, run_id, html_only=False, base_manifest=None):
    validate_run_id(run_id)
    scene = compose(state)
    directory = store.directory(state["task_id"])
    input_hash = fingerprint(snapshot(state))
    request_hash = fingerprint({"inputs": input_hash, "html_only": html_only, "base_manifest": base_manifest})
    previous = state["runs"].get(run_id)
    if previous and previous["status"] == "passed":
        if previous["input_hash"] != request_hash or previous["capability"] != "pptxgenjs:prepare":
            raise StateConflict("Run ID is bound to another input")
        store.verify_outputs(directory, previous["outputs"])
        manifest_entry = next(item for item in previous["outputs"] if item["path"].endswith("/manifest.json"))
        saved = json.loads((directory / manifest_entry["path"]).read_text(encoding="utf-8"))
        return {"stage": "prepare", "status": "passed", "reused": True, "task": state,
                "manifest": manifest_entry,
                "preview_confirmation": {"manifest_path": manifest_entry["path"],
                    "manifest_sha256": manifest_entry["sha256"], "candidate_sha256": saved["candidate"]["sha256"]}}
    if not previous:
        state = store.mutate(state["task_id"], state["revision"], "advance", {"stage": "preview"})
    receipt = {"run_id": run_id, "capability": "pptxgenjs:prepare", "input_hash": request_hash, "status": "running", "outputs": []}
    state = store.mutate(state["task_id"], state["revision"], "record-run", receipt)
    job = directory / "preview" / (run_id + "-" + uuid4().hex[:8])
    if not job.resolve().is_relative_to(directory.resolve() / "preview"):
        raise ValueError("Preview path escapes the task directory")
    try:
        job.mkdir(parents=True)
        scene_path, candidate, html_path = job / "scene.json", job / "candidate.pptx", job / "approximate.html"
        write_json(scene_path, scene)
        html_path.write_text(scene_html(scene), encoding="utf-8")
        environment = inspect_environment()
        package = environment["node"]["packages"].get("pptxgenjs", {})
        if not package.get("available"):
            raise RuntimeError("PptxGenJS is not available; run environment diagnosis")
        rendered = subprocess.run([environment["node"]["executable"], str(Path(__file__).with_name("render.cjs")), package["path"], str(scene_path), str(candidate)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if rendered.returncode:
            raise RuntimeError("native_render: " + rendered.stderr[-2000:])
        preservation = None
        if base_manifest:
            baseline = (directory / base_manifest).resolve()
            if not baseline.is_relative_to(directory.resolve() / "preview") or not baseline.is_file():
                raise ValueError("Revision baseline must be inside this task preview")
            baseline_entry = output_entry(directory, baseline)
            if not any(run["status"] == "passed" and run["capability"] == "pptxgenjs:prepare" and baseline_entry in run["outputs"] for run in state["runs"].values()):
                raise ValueError("Revision baseline is not a recorded successful preparation")
            base = json.loads(baseline.read_text(encoding="utf-8"))
            store.verify_outputs(directory, base["files"])
            old_scene_path = next(directory / item["path"] for item in base["files"] if item["path"].endswith("/scene.json"))
            preservation = preserve(directory / base["candidate"]["path"], candidate, json.loads(old_scene_path.read_text(encoding="utf-8")), scene)
        paths = [scene_path, candidate, html_path]
        render_status = "not_run"
        if not html_only:
            code, report = run_worker(candidate, job / "render")
            if code or report.get("status") != "passed" or report.get("slide_count") != len(scene["slides"]):
                raise RuntimeError("powerpoint_render: " + json.dumps(report, ensure_ascii=False))
            images = sorted((job / "render").glob("*.PNG"), key=lambda path: int(re.search(r"(\d+)\.PNG$", path.name, re.I).group(1)))
            if len(images) != len(scene["slides"]):
                raise RuntimeError("Rendered page count does not match the scene")
            paths += images + [job / "render/readback.json"]
            actual = job / "actual.html"
            actual.write_text(rendered_html(images), encoding="utf-8")
            paths.append(actual)
            render_status = "passed"
        manifest = {"schema_version": 1, "task_id": state["task_id"], "run_id": run_id, "input_hash": input_hash,
                    "inputs": snapshot(state), "scene_hash": digest(scene_path), "candidate": output_entry(directory, candidate),
                    "render_status": render_status, "slide_count": len(scene["slides"]), "mode": scene["mode"],
                    "preservation": preservation,
                    "engine": {"name": "PptxGenJS", "version": package["version"]},
                    "files": [output_entry(directory, path) for path in paths]}
        manifest_path = job / "manifest.json"
        write_json(manifest_path, manifest)
        receipt.update(status="passed", outputs=[output_entry(directory, path) for path in paths + [manifest_path]])
        state = store.mutate(state["task_id"], state["revision"], "record-run", receipt)
        return {"stage": "prepare", "status": "passed", "task": state, "manifest": output_entry(directory, manifest_path),
                "preview_confirmation": {"manifest_path": manifest_path.relative_to(directory).as_posix(), "manifest_sha256": digest(manifest_path), "candidate_sha256": digest(candidate)}}
    except Exception as error:
        receipt.update(status="failed", outputs=[], error=type(error).__name__+": "+str(error))
        try:
            store.mutate(state["task_id"], state["revision"], "record-run", receipt)
        except StateConflict:
            pass
        raise


def generate(store, state, run_id):
    validate_run_id(run_id)
    compose(state)  # Revalidate confirmed bindings and every live resource fingerprint.
    directory = store.directory(state["task_id"])
    preview = state["confirmations"].get("preview", {}).get("data", {})
    if set(preview) != {"manifest_path", "manifest_sha256", "candidate_sha256"}:
        raise ValueError("Confirm the exact prepared manifest and candidate after reviewing all real slides")
    manifest_path = (directory / preview["manifest_path"]).resolve()
    if not manifest_path.is_relative_to((directory / "preview").resolve()) or not manifest_path.is_file() or digest(manifest_path) != preview["manifest_sha256"]:
        raise StateConflict("Prepared manifest changed or is outside this task preview")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    prepared = state["runs"].get(manifest.get("run_id"), {})
    registered_manifest = output_entry(directory, manifest_path)
    if (prepared.get("status") != "passed" or prepared.get("capability") != "pptxgenjs:prepare"
            or registered_manifest not in prepared.get("outputs", [])):
        raise StateConflict("Manifest is not bound to a successful recorded prepare run")
    store.verify_outputs(directory, prepared["outputs"])
    if manifest["task_id"] != state["task_id"] or manifest["input_hash"] != fingerprint(snapshot(state)) or manifest["render_status"] != "passed":
        raise StateConflict("Content/design changed or a real PowerPoint preview is missing")
    store.verify_outputs(directory, manifest["files"])
    candidate = directory / manifest["candidate"]["path"]
    store.verify_outputs(directory, [manifest["candidate"]])
    if digest(candidate) != preview["candidate_sha256"]:
        raise StateConflict("Candidate changed after preview confirmation")
    approved_sha = preview["candidate_sha256"]
    input_hash = fingerprint({"manifest_sha256": digest(manifest_path), "input_hash": manifest["input_hash"]})
    output = directory / "pptx" / (run_id + ".pptx")
    if not output.resolve().is_relative_to(directory.resolve() / "pptx"):
        raise ValueError("Final output escapes task PPTX directory")
    previous = state["runs"].get(run_id)
    if previous and previous["status"] == "passed":
        if previous["input_hash"] != input_hash or previous["capability"] != "pptxgenjs:generate":
            raise StateConflict("Run ID is bound to another final output")
        store.verify_outputs(directory, previous["outputs"])
        return {"stage": "generate", "status": "passed", "reused": True, "task": state, "output": str(output)}
    if not previous:
        state = store.mutate(state["task_id"], state["revision"], "advance", {"stage": "generation"})
    receipt = {"run_id": run_id, "capability": "pptxgenjs:generate", "input_hash": input_hash, "status": "running", "outputs": []}
    state = store.mutate(state["task_id"], state["revision"], "record-run", receipt)
    try:
        if output.exists() and digest(output) != approved_sha:
            raise FileExistsError("A different final output already exists; preserve it and choose another run ID")
        if not output.exists():
            with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".pptx", delete=False) as stream:
                temporary = Path(stream.name)
            try:
                shutil.copyfile(candidate, temporary)
                if digest(temporary) != approved_sha:
                    raise ValueError("Copied candidate hash differs")
                os.replace(temporary, output)
            finally:
                temporary.unlink(missing_ok=True)
        if digest(output) != approved_sha:
            raise StateConflict("Final file differs from the approved candidate SHA")
        receipt.update(status="passed", outputs=[output_entry(directory, output)])
        state = store.mutate(state["task_id"], state["revision"], "record-run", receipt)
        return {"stage": "generate", "status": "passed", "task": state, "output": str(output), "sha256": digest(output), "same_as_preview": True}
    except Exception as error:
        receipt.update(status="failed", outputs=[], error=type(error).__name__+": "+str(error))
        try:
            store.mutate(state["task_id"], state["revision"], "record-run", receipt)
        except StateConflict:
            pass
        raise


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "generate"])
    parser.add_argument("--workspace", type=Path, default=ROOT / "projects")
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--expected-revision", type=int, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--html-only", action="store_true", help="Exploratory sample only; cannot approve final generation")
    parser.add_argument("--base-manifest", help="Task-relative successful preparation manifest for a local revision")
    args = parser.parse_args()
    try:
        store = TaskStore(args.workspace)
        state = store.read(args.task_id)
        if state["revision"] != args.expected_revision:
            raise StateConflict("Revision changed; resume before retrying")
        result = prepare(store, state, args.run_id, args.html_only, args.base_manifest) if args.action == "prepare" else generate(store, state, args.run_id)
        print(json.dumps(result, ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"stage": args.action, "status": "failed", "error_type": type(error).__name__, "error": str(error)}, ensure_ascii=False))
        raise SystemExit(1)
