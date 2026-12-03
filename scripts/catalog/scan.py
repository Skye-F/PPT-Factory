"""Discover the installed presentation resources without executing upstream code."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import os

from jsonschema import validate, ValidationError


ROOT = Path(__file__).resolve().parents[2]


def bounded_path(root, path):
    path = Path(path)
    if not path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError(f"Path outside catalog root: {path}")
    return path


def read_object(root, path):
    data = json.loads(bounded_path(root, path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return data


def capability_inventory(root):
    root = Path(root).resolve()
    configuration = read_object(root, root / "config/capabilities.json")
    validate(configuration, read_object(root, root / "schemas/catalog.capabilities.schema.json"))
    lock = {item["name"]: item for item in json.loads(bounded_path(root, root / configuration["sources_lock"]).read_text(encoding="utf-8"))}
    providers = []
    capabilities = []
    issues = []
    identities = set()
    for skill in configuration["skills"]:
        source = lock[skill["id"]]
        directory = bounded_path(root, root / ".agents/skills" / skill["id"])
        covered = set()
        for name, entry, description in skill["capabilities"]:
            identity = f"{skill['id']}:{name}"
            path = bounded_path(root, directory / entry)
            if identity in identities:
                issues.append({"code": "duplicate_id", "path": entry, "detail": identity})
                continue
            identities.add(identity)
            covered.add(entry)
            exists = path.is_file()
            if not exists:
                issues.append({"code": "missing_entrypoint", "path": str(path.relative_to(root)), "detail": identity})
            capabilities.append({
                "id": identity, "skill": skill["id"], "description": description,
                "entry": path.relative_to(root).as_posix(),
                "fingerprint": hashlib.sha256(path.read_bytes()).hexdigest() if exists else None,
                "source": {"repo": source["repo"], "commit": source["commit"], "license": source["license"]},
                "input": skill["input"], "output": skill["output"],
                "prerequisites": skill["prerequisites"], "permissions": skill["permissions"],
                "fallback": skill["fallback"], "overlap": skill["overlap"],
                "integration": skill.get("conditional_status", {}).get(name, configuration["default_integration"]),
                "verification": configuration["default_verification"],
            })
        workflow_files = sorted((directory / "workflows").rglob("*.md"))
        providers.append({"id": skill["id"], "entry": (directory / "SKILL.md").relative_to(root).as_posix(),
                          "limitations": skill.get("limitations", []),
                          "additional_workflows": [{"entry": path.relative_to(root).as_posix(), "integration": "review_pending"}
                              for path in workflow_files if path.relative_to(directory).as_posix() not in covered]})
    if set(lock) != {item["id"] for item in providers}:
        issues.append({"code": "provider_coverage_mismatch", "path": "config/skills-lock.json", "detail": "Skill lock and capability provider IDs differ"})
    return {"schema_version": 1, "skills": providers, "capabilities": capabilities,
            "conflicts": configuration["conflicts"], "issues": issues,
            "summary": {"skill_count": len(providers), "capability_count": len(capabilities),
                        "additional_workflow_count": sum(len(item["additional_workflows"]) for item in providers)}}


class CatalogScanner:
    def __init__(self, root, expand_assets=False):
        self.root = Path(root).resolve()
        self.config = read_object(self.root, self.root / "config/resources.json")
        self.skills_root = bounded_path(self.root, self.root / self.config["skills_root"])
        self.lock = {item["name"]: item for item in json.loads(bounded_path(self.root, self.root / self.config["sources_lock"]).read_text(encoding="utf-8"))}
        self.resources = []
        self.issues = []
        self.ids = set()
        self.expand_assets = expand_assets

    def issue(self, code, path, detail):
        self.issues.append({"code": code, "path": str(path), "detail": detail})

    def read_json(self, path, schema=None):
        try:
            data = read_object(self.root, path)
            if schema:
                validate(data, schema)
            return data
        except (OSError, ValueError, ValidationError) as error:
            self.issue("invalid_index", path, str(error))
            return None

    def add(self, skill, kind, slug, name, path, metadata=None, license_name=None):
        source = self.lock[skill]
        path = Path(path)
        try:
            bounded_path(self.root, path)
        except ValueError as error:
            self.issue("path_outside_root", path, str(error))
            return
        identity = f"{skill}:{kind}:{slug}"
        if identity in self.ids:
            self.issue("duplicate_id", path.relative_to(self.root), identity)
            return
        self.ids.add(identity)
        exists = path.is_file()
        fingerprint = hashlib.sha256(path.read_bytes()).hexdigest() if exists else None
        if not exists:
            self.issue("missing_resource", path.relative_to(self.root), identity)
        self.resources.append({
            "id": identity, "kind": kind, "name": name,
            "source": {"skill": skill, "repo": source["repo"], "commit": source["commit"]},
            "path": path.relative_to(self.root).as_posix(), "fingerprint": fingerprint,
            "availability": "local" if exists else "missing",
            "verification": "discovered" if exists else "missing",
            "license": license_name or source["license"],
            "engines": ["html"] if skill != "ppt-master" else ["ppt-master"],
            "metadata": metadata or {},
        })

    def frontend(self, source):
        skill = source["skill"]
        directory = self.skills_root / skill
        presets = directory / source["presets"]
        try:
            text = bounded_path(self.root, presets).read_text(encoding="utf-8")
            for match in re.finditer(r"^### \d+\. (.+)$", text, re.MULTILINE):
                name = match.group(1).strip()
                slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
                end = text.find("\n### ", match.end())
                section = text[match.end():end if end >= 0 else len(text)]
                colors = list(dict.fromkeys(re.findall(r"#[0-9a-fA-F]{6}\b", section)))
                self.add(skill, "style", "preset-" + slug, name, presets,
                         {"section": name, "palette": colors[:8], "family": "preset"})
        except (OSError, ValueError) as error:
            self.issue("invalid_index", presets, str(error))
        index = self.read_json(directory / source["index"])
        if index is not None:
            validate(index, {"type": "object", "required": ["templates"], "properties": {"templates": {
                "type": "array", "items": {"type": "object", "required": ["slug", "name", "design_md", "preview_md"]}}}})
            for entry in index.get("templates", []):
                preview = bounded_path(self.root, directory / entry["preview_md"])
                if not preview.is_file():
                    self.issue("missing_resource", preview.relative_to(self.root), "preview")
                self.add(skill, "style", "bold-" + entry["slug"], entry["name"], directory / entry["design_md"],
                         {**entry, "family": "bold", "upstream_repo": index.get("source_repo"), "preview_source": preview.relative_to(self.root).as_posix()})

    def html_styles(self, source):
        for entry in source["styles"]:
            self.add(source["skill"], "style", entry["id"], entry["name"],
                     self.skills_root / source["skill"] / entry["path"])

    def master(self, source):
        skill = source["skill"]
        directory = bounded_path(self.root, self.skills_root / skill / source["templates"])
        kinds = {"brands": "brand", "styles": "method", "layouts": "layout_set", "decks": "deck"}
        for family, kind in kinds.items():
            index = self.read_json(directory / family / f"{family}_index.json",
                                   {"type": "object", "additionalProperties": {"type": "object"}})
            if index is None:
                continue
            for slug, entry in index.items():
                workspace = bounded_path(self.root, directory / family / slug)
                self.add(skill, kind, slug, slug, workspace / "templates/design_spec.md", entry)
                if family in ("layouts", "decks"):
                    for svg in sorted((workspace / "templates").glob("*.svg")):
                        self.add(skill, "layout", f"{family}/{slug}/{svg.stem}", svg.stem, svg, {"parent": f"{skill}:{kind}:{slug}"})
        for family, kind in (("charts", "chart"), ("tables", "table")):
            index = self.read_json(directory / family / f"{family}_index.json")
            if index is not None:
                validate(index, {"type": "object", "required": [family], "properties": {family: {"type": "object"}}})
                for slug, entry in index.get(family, {}).items():
                    self.add(skill, kind, slug, slug, directory / family / f"{slug}.svg", entry)
        icon_licenses = {"chunk-filled": "CC-BY-4.0", "tabler-filled": "MIT", "tabler-outline": "MIT",
                         "phosphor-duotone": "MIT", "simple-icons": "CC0-1.0; individual-brand-rights-require-review"}
        for library, license_name in icon_licenses.items():
            library_path = bounded_path(self.root, directory / "icons" / library)
            files = sorted(library_path.glob("*.svg"))
            if not files:
                self.issue("missing_collection", library_path.relative_to(self.root), library)
            self.add(skill, "icon_collection", library, library, directory / "icons/THIRD_PARTY_NOTICES.md",
                     {"directory": (directory / "icons" / library).relative_to(self.root).as_posix(), "count": len(files)}, license_name)
            if self.expand_assets:
                for file in files:
                    self.add(skill, "icon", f"{library}/{file.stem}", file.stem, file, {"collection": library}, license_name)
        sounds = self.read_json(directory / "sounds/sounds_index.json", {
            "type": "object", "required": ["sources", "sounds"], "properties": {
                "sources": {"type": "object", "additionalProperties": {
                    "type": "object", "required": ["title", "license"],
                    "properties": {"title": {"type": "string"}, "license": {"type": "string"}}}},
                "sounds": {"type": "array", "items": {"type": "object", "required": ["id", "file", "label"],
                    "properties": {"id": {"type": "string"}, "file": {"type": "string"}, "label": {"type": "string"}}}}
            }
        })
        if sounds is not None:
            for entry in sounds.get("sounds", []):
                sound_path = bounded_path(self.root, directory / "sounds" / entry["file"])
                if not sound_path.is_file():
                    self.issue("missing_resource", sound_path.relative_to(self.root), entry["id"])
            for library, entry in sounds.get("sources", {}).items():
                files = [item for item in sounds.get("sounds", []) if item["file"].startswith(library + "/")]
                self.add(skill, "sound_collection", library, entry["title"], directory / "sounds/sounds_index.json",
                         {"count": len(files), "directory": (directory / "sounds" / library).relative_to(self.root).as_posix()}, entry["license"])
            if self.expand_assets:
                for entry in sounds.get("sounds", []):
                    library = entry["file"].split("/")[0]
                    self.add(skill, "sound", entry["id"], entry["label"], directory / "sounds" / entry["file"], entry,
                             sounds["sources"][library]["license"])

    def scan(self):
        parsers = {"frontend": self.frontend, "html_styles": self.html_styles, "master": self.master}
        for source in self.config["sources"]:
            if source["skill"] not in self.lock:
                self.issue("unknown_skill", "config/resources.json", source["skill"])
                continue
            try:
                parsers[source["parser"]](source)
            except (KeyError, TypeError, ValueError, OSError, ValidationError) as error:
                self.issue("invalid_source", source["skill"], str(error))
        self.resources.sort(key=lambda entry: entry["id"])
        report = {"schema_version": 1, "resources": self.resources, "issues": self.issues,
                  "summary": {"resource_count": len(self.resources), "by_kind": dict(sorted(Counter(item["kind"] for item in self.resources).items())),
                              "expanded_assets": self.expand_assets}}
        validate(report, read_object(self.root, self.root / "schemas/catalog.schema.json"))
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--kind")
    parser.add_argument("--expand-assets", action="store_true")
    parser.add_argument("--capabilities", action="store_true", help="Inspect sub-capabilities and project conflict rules")
    parser.add_argument("--list", action="store_true", help="Print all resource summaries instead of only counts")
    args = parser.parse_args()
    try:
        report = capability_inventory(args.root) if args.capabilities else CatalogScanner(args.root, args.expand_assets).scan()
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, suffix=".tmp", delete=False) as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
                temporary = Path(stream.name)
            try:
                if json.loads(temporary.read_text(encoding="utf-8")) != report:
                    raise ValueError("Catalog write verification failed")
                os.replace(temporary, args.output)
            finally:
                temporary.unlink(missing_ok=True)
        result = {"stage": "capability_inventory" if args.capabilities else "catalog_scan", "status": "passed" if not report["issues"] else "failed", **report["summary"], "issues": report["issues"]}
        if args.list:
            if args.capabilities:
                result.update(skills=report["skills"], capabilities=report["capabilities"], conflicts=report["conflicts"])
            else:
                result["resources"] = [item for item in report["resources"] if not args.kind or item["kind"] == args.kind]
        print(json.dumps(result, ensure_ascii=False))
        return 0 if not report["issues"] else 1
    except (OSError, ValueError, KeyError, TypeError, ValidationError) as error:
        print(json.dumps({"stage": "catalog_scan", "status": "failed", "error_type": type(error).__name__, "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
