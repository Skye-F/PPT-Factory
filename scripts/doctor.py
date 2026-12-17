"""Inspect the local presentation toolchain without installing dependencies."""

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone


ROOT = Path(__file__).resolve().parents[1]


def inspect_environment():
    configured = {}
    config_path = ROOT / "config/runtime-paths.json"
    if config_path.is_file():
        configured = json.loads(config_path.read_text(encoding="utf-8"))
    node = shutil.which("node")
    package_roots = [str(ROOT)]
    for candidate in (
        os.environ.get("PPT_FACTORY_NODE_MODULES"),
        configured.get("bundled_node_modules"),
    ):
        if candidate:
            package_roots.append(str(Path(candidate).resolve()))
    packages = {}
    node_version = None
    if node:
        probe = """
const roots = JSON.parse(process.argv[1]);
const fs = require('node:fs');
const path = require('node:path');
const packages = {};
for (const name of ['pptxgenjs', 'playwright']) {
  try {
    const resolved = require.resolve(name, {paths: roots});
    let directory = path.dirname(resolved);
    let version = null;
    while (directory !== path.dirname(directory)) {
      const manifestPath = path.join(directory, 'package.json');
      if (fs.existsSync(manifestPath)) {
        const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
        if (manifest.name === name) { version = manifest.version; break; }
      }
      directory = path.dirname(directory);
    }
    packages[name] = {available: true, path: resolved, version};
  }
  catch { packages[name] = {available: false, path: null}; }
}
process.stdout.write(JSON.stringify({version: process.version, packages}));
"""
        result = subprocess.run(
            [node, "-e", probe, json.dumps(package_roots)],
            capture_output=True, text=True, encoding="utf-8", timeout=20, check=True,
        )
        node_data = json.loads(result.stdout)
        packages = node_data["packages"]
        node_version = node_data["version"]
    python_packages = {}
    for name in ("python-pptx", "Pillow", "jsonschema", "lxml", "openpyxl", "tzdata"):
        try:
            python_packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            python_packages[name] = None
    office_candidates = [
        Path(os.environ.get("ProgramFiles", "C:/Program Files"))
        / "Microsoft Office/root/Office16/POWERPNT.EXE",
        Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
        / "Microsoft Office/root/Office16/POWERPNT.EXE",
    ]
    override = os.environ.get("PPT_FACTORY_POWERPOINT")
    if override:
        office_candidates = [Path(override)]
    powerpoint = next((str(path) for path in office_candidates if path.is_file()), None)
    checks = {
        "python_pptx": bool(python_packages["python-pptx"]),
        "node": bool(node),
        "pptxgenjs": packages.get("pptxgenjs", {}).get("available", False),
        "powerpoint": bool(powerpoint),
    }
    checks.update({name: bool(python_packages[name]) for name in ('Pillow', 'jsonschema', 'lxml', 'openpyxl', 'tzdata')})
    checks['playwright'] = packages.get('playwright', {}).get('available', False)
    checks['python_supported'] = (3, 13) <= sys.version_info[:2] < (3, 15)
    return {
        # Diagnostics must still work before tzdata (needed by production workflows) exists.
        "stage": "environment", "timestamp": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "status": "ready" if all(checks.values()) else "incomplete",
        "python": {"executable": sys.executable, "version": sys.version.split()[0], "packages": python_packages},
        "node": {"executable": node, "version": node_version, "packages": packages},
        "powerpoint": {"executable": powerpoint, "com_verified": False},
        "checks": checks,
        "issues": [{"component": name, "reason": "unsupported_python_version" if name == 'python_supported' else "not_found"} for name, ok in checks.items() if not ok],
        "scope": "existence_only_not_real_render_or_host_acceptance",
        "changes": [],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = inspect_environment()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        report = {"stage": "environment", "status": "failed", "error_type": type(error).__name__, "error": str(error)}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if json.loads(args.output.read_text(encoding="utf-8")) != report:
            raise RuntimeError("Environment report read-back failed")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
