"""Shared exact-approved-candidate gate; no engine/scene import or default-route change."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/workflow'))
from state import StateConflict,fingerprint,intake_context


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(state):
    return {"mode": state["mode"], "goal": state["goal"], "audience": state["audience"], "sources": state["sources"],
            "selection": state["selection"], "content": state["confirmations"].get("content", {}).get("data"),
            "design": state["confirmations"].get("design", {}).get("data"), **intake_context(state)}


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


def generate(store, state, run_id, *, compose, snapshot_fn=snapshot,
             prepare_capability="pptxgenjs:prepare", generate_capability="pptxgenjs:generate"):
    validate_run_id(run_id)
    compose(state)  # Revalidate confirmed bindings and every live resource fingerprint.
    directory = store.directory(state["task_id"])
    store.verify_materials(directory,state)
    preview = state["confirmations"].get("preview", {}).get("data", {})
    if set(preview) != {"manifest_path", "manifest_sha256", "candidate_sha256"}:
        raise ValueError("Confirm the exact prepared manifest and candidate after reviewing all real slides")
    manifest_path = (directory / preview["manifest_path"]).resolve()
    if not manifest_path.is_relative_to((directory / "preview").resolve()) or not manifest_path.is_file() or digest(manifest_path) != preview["manifest_sha256"]:
        raise StateConflict("Prepared manifest changed or is outside this task preview")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    prepared = state["runs"].get(manifest.get("run_id"), {})
    registered_manifest = output_entry(directory, manifest_path)
    if (prepared.get("status") != "passed" or prepared.get("capability") != prepare_capability
            or registered_manifest not in prepared.get("outputs", [])):
        raise StateConflict("Manifest is not bound to a successful recorded prepare run")
    store.verify_outputs(directory, prepared["outputs"])
    if manifest["task_id"] != state["task_id"] or manifest["input_hash"] != fingerprint(snapshot_fn(state)) or manifest["render_status"] != "passed":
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
        if previous["input_hash"] != input_hash or previous["capability"] != generate_capability:
            raise StateConflict("Run ID is bound to another final output")
        store.verify_outputs(directory, previous["outputs"])
        return {"stage": "generate", "status": "passed", "reused": True, "task": state, "output": str(output)}
    if not previous:
        state = store.mutate(state["task_id"], state["revision"], "advance", {"stage": "generation"})
    receipt = {"run_id": run_id, "capability": generate_capability, "input_hash": input_hash, "status": "running", "outputs": []}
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
