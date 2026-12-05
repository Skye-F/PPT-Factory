"""Build an offline catalog without executing templates or exposing a file server."""

import argparse
import base64
import json
from pathlib import Path
import re
import sys
import tempfile
import os
import xml.etree.ElementTree as ET

from scan import CatalogScanner, ROOT, bounded_path


SVG_TAGS = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan",
            "defs", "linearGradient", "radialGradient", "stop", "clipPath", "mask", "pattern", "marker", "title", "desc", "use"}


def svg_preview(path):
    source = path.read_text(encoding="utf-8")
    if "<!DOCTYPE" in source.upper() or "<!ENTITY" in source.upper():
        return None
    root = ET.fromstring(source)
    if root.tag.split("}")[-1] != "svg":
        return None
    for parent in list(root.iter()):
        for child in list(parent):
            if child.tag.split("}")[-1] not in SVG_TAGS:
                parent.remove(child)
        for key, value in list(parent.attrib.items()):
            name = key.split("}")[-1].lower()
            if name.startswith("on") or (name == "href" and not value.startswith("#")) or ("url(" in value.lower() and re.search(r"url\(\s*['\"]?(?!#)", value, re.I)):
                del parent.attrib[key]
    return "data:image/svg+xml;base64," + base64.b64encode(ET.tostring(root)).decode("ascii")


def build(output):
    output = Path(output).resolve()
    if not any(output.is_relative_to(directory) for directory in (ROOT / "projects", ROOT / "tests/e2e/output")):
        raise ValueError("Gallery output must be inside projects or tests/e2e/output")
    if output.exists():
        raise FileExistsError("Choose a new gallery path; existing output is preserved")
    catalog = CatalogScanner(ROOT).scan()
    if catalog["issues"]:
        raise ValueError("Fix catalog issues before building: " + json.dumps(catalog["issues"], ensure_ascii=False))
    items = []
    for entry in catalog["resources"]:
        source = bounded_path(ROOT, ROOT / entry["path"])
        item = {**entry, "preview": None, "preview_label": "暂无页面预览", "languages": [],
                "formats": ["html"] if entry["engines"] == ["html"] else ["pptx-candidate"]}
        if source.suffix.lower() == ".svg":
            try:
                item["preview"] = svg_preview(source)
                item["preview_label"] = "源版式预览（非成品稿）" if item["preview"] else "预览含不支持内容"
                item["formats"].append("svg")
            except (OSError, ValueError, ET.ParseError):
                item["preview_label"] = "预览无法读取，可查看来源"
        elif entry["kind"] == "style":
            palette = entry.get("metadata", {}).get("palette", [])
            if not palette:
                palette = list(dict.fromkeys(re.findall(r"#[0-9a-fA-F]{6}\b", source.read_text(encoding="utf-8"))))[:5]
            item["palette"] = [color for color in palette if re.fullmatch(r"#[0-9a-fA-F]{6}", color)]
            item["preview_label"] = "配色示意 · 不是整套样张" if item["palette"] else "设计说明 · 样张待制作"
        items.append(item)
    payload = {"schema_version": 1, "resources": items, "summary": catalog["summary"],
               "external_gallery": {"url": "https://sli.dev/resources/theme-gallery", "status": "external_not_integrated", "verified_on": "2026-12-04"}}
    theme_registry = ROOT / "config/slidev/themes.json"
    if theme_registry.is_file():
        payload["slidev_themes"] = json.loads(theme_registry.read_text(encoding="utf-8"))
    data = json.dumps(payload, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    template = (ROOT / "web/catalog/index.html").read_text(encoding="utf-8")
    html = template.replace("/* CATALOG_CSS */", (ROOT / "web/catalog/app.css").read_text(encoding="utf-8"))
    html = html.replace("/* CATALOG_JS */", (ROOT / "web/catalog/app.js").read_text(encoding="utf-8"))
    html = html.replace("/* CATALOG_DATA */", "window.CATALOG = " + data + ";")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False, suffix=".html") as stream:
        stream.write(html)
        temporary = Path(stream.name)
    try:
        if temporary.read_text(encoding="utf-8") != html:
            raise ValueError("Gallery read-back failed")
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return {"stage": "gallery_build", "status": "passed", "output": str(output), **catalog["summary"],
            "preview_count": sum(bool(item["preview"]) for item in items)}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.output), ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"stage": "gallery_build", "status": "failed", "error_type": type(error).__name__, "error": str(error)}, ensure_ascii=False))
        raise SystemExit(1)
