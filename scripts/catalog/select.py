"""Validate an exported gallery selection against installed resources and task revision."""

import argparse
import json
from pathlib import Path
import sys

from scan import CatalogScanner, ROOT
sys.path.insert(0, str(ROOT / "scripts/workflow"))
from state import TaskStore


def select(workspace, task_id, revision, path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or set(payload) != {"schema_version", "resource_id", "fingerprint"} or payload["schema_version"] != 1:
        raise ValueError("Unsupported selection format; export again from the gallery")
    catalog = CatalogScanner(ROOT).scan()
    if catalog["issues"]:
        raise ValueError("Catalog needs repair before applying a selection")
    entry = next((item for item in catalog["resources"] if item["id"] == payload["resource_id"]), None)
    if entry is None or entry["availability"] != "local":
        raise ValueError("Resource ID is no longer available; rebuild the gallery and choose again")
    if entry["fingerprint"] != payload["fingerprint"]:
        raise ValueError("Resource changed; rebuild the gallery and review the new preview")
    state = TaskStore(workspace).mutate(task_id, revision, "select", {"resource_id": entry["id"], "fingerprint": entry["fingerprint"]})
    return {"stage": "gallery_select", "status": "passed", "task": state}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=ROOT / "projects")
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--expected-revision", type=int, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(select(args.workspace, args.task_id, args.expected_revision, args.selection), ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"stage": "gallery_select", "status": "failed", "error_type": type(error).__name__, "error": str(error)}, ensure_ascii=False))
        raise SystemExit(1)
