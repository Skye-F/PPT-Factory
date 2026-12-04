"""Preserve dependencies of unchanged generated pages, rejecting ambiguous remapping."""

import os
from pathlib import Path
import posixpath
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile


def dependencies(parts, part):
    found, pending = set(), [part]
    while pending:
        current = pending.pop()
        if current in found:
            continue
        if current not in parts:
            raise ValueError("Missing package dependency: " + current)
        found.add(current)
        folder, name = posixpath.split(current)
        rels = posixpath.join(folder, "_rels", name + ".rels")
        if rels in parts:
            found.add(rels)
            for relationship in ET.fromstring(parts[rels]):
                if relationship.get("TargetMode") == "External":
                    continue
                target = relationship.get("Target", "")
                resolved = posixpath.normpath(posixpath.join(folder, target)) if not target.startswith("/") else target.lstrip("/")
                if resolved.startswith("../") or resolved == "..":
                    raise ValueError("Package dependency escapes the archive")
                pending.append(resolved)
    return found


def preserve(base_file, candidate, old_scene, new_scene):
    if [page["id"] for page in old_scene["slides"]] != [page["id"] for page in new_scene["slides"]]:
        raise ValueError("Local revision requires stable page order and IDs")
    unchanged = [index for index, (old, new) in enumerate(zip(old_scene["slides"], new_scene["slides"])) if old == new]
    with ZipFile(base_file) as archive:
        old_parts = {name: archive.read(name) for name in archive.namelist()}
    with ZipFile(candidate) as archive:
        info = archive.infolist()
        new_parts = {name: archive.read(name) for name in archive.namelist()}
    protected = set()
    for index in unchanged:
        part = f"ppt/slides/slide{index+1}.xml"
        old_paths, new_paths = dependencies(old_parts, part), dependencies(new_parts, part)
        if old_paths != new_paths:
            raise ValueError("Unchanged page dependencies were renumbered; review the whole new deck")
        for name in old_paths:
            if name.endswith((".xml", ".rels")) and old_parts[name] != new_parts[name]:
                raise ValueError("Unchanged page XML changed: " + name)
        protected.update(old_paths)
    with tempfile.NamedTemporaryFile(dir=candidate.parent, suffix=".pptx", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with ZipFile(temporary, "w") as archive:
            for item in info:
                archive.writestr(item, old_parts[item.filename] if item.filename in protected else new_parts[item.filename])
        os.replace(temporary, candidate)
    finally:
        temporary.unlink(missing_ok=True)
    return {"unchanged_pages": [index+1 for index in unchanged], "preserved_parts": sorted(protected)}
