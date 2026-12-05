"""Read a PPTX and save a source-bound inspection and explicit protection selection."""
import sys
if __name__ == "__main__":
    sys.path.pop(0)  # Avoid shadowing the standard-library inspect module.

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from jsonschema import validate
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/preview"))
from powerpoint import run_worker


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, data, exclusive=False):
    with path.open("x" if exclusive else "w", encoding="utf-8") as stream:
        stream.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    if json.loads(path.read_text(encoding="utf-8")) != data:
        raise ValueError("JSON read-back mismatch")


def output_path(path):
    path = Path(path).resolve()
    if not any(path != root and path.is_relative_to(root) for root in
               (ROOT / "projects", ROOT / "tests/e2e/output")):
        raise ValueError("Output must be below projects or tests/e2e/output")
    return path


def installed_fonts():
    if sys.platform != "win32":
        return None
    import winreg
    names = set()
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as key:
                for index in range(winreg.QueryInfoKey(key)[1]):
                    name = winreg.EnumValue(key, index)[0]
                    name = re.sub(r"\s*\([^)]*\)$", "", name)
                    names.update(part.strip().casefold() for part in name.split(" & "))
        except FileNotFoundError:
            continue
    return names


def shapes(container, part, parent=""):
    result = []
    for shape in container.shapes:
        identity = f"{parent}/{shape.shape_id}".lstrip("/")
        node = {"id": f"{part}#{identity}", "name": shape.name,
                "geometry_emu": [shape.left, shape.top, shape.width, shape.height],
                "xml_sha256": hashlib.sha256(shape.element.xml.encode("utf-8")).hexdigest(),
                "type": "unsupported", "text": [], "fonts": [], "children": []}
        if shape.shape_type == 6:
            node["type"] = "group"
            node["children"] = shapes(shape, part, identity)
        elif shape.has_table:
            node["type"] = "table"
            node["cells"] = [[cell.text for cell in row.cells] for row in shape.table.rows]
        elif shape.has_chart:
            node["type"] = "chart"
            node["chart_type"] = str(shape.chart.chart_type)
            # Stored chart data can be absent for externally linked or unusual series.
            try:
                node["series"] = [{"name": series.name, "values": list(series.values)} for series in shape.chart.series]
            except (ValueError, AttributeError, KeyError):
                node["data_status"] = "unsupported_series"
        elif shape.has_text_frame:
            node["type"] = "text"
            node["text"] = [p.text for p in shape.text_frame.paragraphs]
        elif shape.shape_type == 13:
            node["type"] = "picture"
        for element in shape.element.iter():
            if element.tag.endswith("}latin") or element.tag.endswith("}ea") or element.tag.endswith("}cs"):
                font = element.get("typeface")
                if font:
                    node["fonts"].append(font)
        node["fonts"] = sorted(set(node["fonts"]))
        result.append(node)
    return result


def flatten(objects):
    for node in objects:
        yield node
        yield from flatten(node["children"])


def inspect(source):
    source = Path(source).resolve()
    if source.suffix.lower() != ".pptx":
        raise ValueError("Expected a .pptx source")
    before = sha(source)
    with ZipFile(source) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Duplicate package parts")
        if sum(item.file_size for item in archive.infolist()) > 256 * 1024 * 1024:
            raise ValueError("PPTX exceeds inspection size limit")
        parts = {item.filename: hashlib.sha256(archive.read(item)).hexdigest() for item in archive.infolist() if not item.is_dir()}
    deck = Presentation(source)
    pages = []
    for index, slide in enumerate(deck.slides, 1):
        part = str(slide.part.partname).lstrip("/")
        pages.append({"page": index, "part": part,
                      "layout": str(slide.slide_layout.part.partname).lstrip("/"),
                      "objects": shapes(slide, part),
                      "notes": slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""})
    fonts = set()
    all_objects = [node for page in pages for node in flatten(page["objects"])]
    if len({node["id"] for node in all_objects}) != len(all_objects):
        raise ValueError("Duplicate source object IDs")
    fonts.update(font for node in all_objects for font in node["fonts"])
    masters = []
    for master in deck.slide_masters:
        layouts = []
        for layout in master.slide_layouts:
            objects = shapes(layout, str(layout.part.partname).lstrip("/"))
            layouts.append({"part": str(layout.part.partname).lstrip("/"), "name": layout.name, "objects": objects})
            fonts.update(font for node in flatten(objects) for font in node["fonts"])
        objects = shapes(master, str(master.part.partname).lstrip("/"))
        fonts.update(font for node in flatten(objects) for font in node["fonts"])
        masters.append({"part": str(master.part.partname).lstrip("/"), "objects": objects, "layouts": layouts})
    installed = installed_fonts()
    font_records = [{"name": font, "status": "theme_reference" if font.startswith("+") else
                     ("unverified" if installed is None else "installed" if font.casefold() in installed else "not_found_in_registry")}
                    for font in sorted(fonts)]
    report = {"schema_version": 1, "source_name": source.name, "source_sha256": before,
              "created_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(), "pages": pages,
              "masters": masters, "fonts": font_records, "parts": parts,
              "unsupported": [{"id": node["id"], "reason": "unsupported_object_type"} for node in all_objects if node["type"] == "unsupported"],
              "limitations": ["组合内坐标为局部坐标，完整变换保留在原始 XML 中。",
                              "主题与继承字体仍需结合实际渲染核对，注册表匹配仅供参考。",
                              "动画、链接媒体和未知对象在编辑前需要专项复核。"]}
    validate(report, json.loads((ROOT / "schemas/native.schema.json").read_text(encoding="utf-8")))
    if sha(source) != before:
        raise ValueError("Source changed during inspection")
    return report


def build(source, output, render=False):
    source = Path(source).resolve()
    output = output_path(output)
    if output.exists():
        raise FileExistsError("Choose a new inspection directory")
    report = inspect(source)
    output.mkdir(parents=True)
    try:
        report["render"] = {"status": "not_run", "files": []}
        if render:
            code, readback = run_worker(source, output / "render")
            if code or readback.get("status") != "passed" or readback.get("slide_count") != len(report["pages"]):
                raise RuntimeError("PowerPoint baseline failed: " + json.dumps(readback, ensure_ascii=False))
            if sha(source).upper() != readback["source_sha256"].upper():
                raise ValueError("Renderer source hash differs")
            images = list((output / "render").glob("*.PNG"))
            if len(images) != len(report["pages"]):
                raise ValueError("Render page count mismatch")
            report["render"] = {"status": "passed", "files": [
                {"path": path.relative_to(output).as_posix(), "sha256": sha(path)} for path in images + [output / "render/readback.json"]]}
        if sha(source) != report["source_sha256"]:
            raise ValueError("Source changed before baseline persistence")
        write_json(output / "report.json", report)
        data = {**report, "report_sha256": sha(output / "report.json")}
        template = (ROOT / "web/native/inspect.html").read_text(encoding="utf-8")
        payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        (output / "index.html").write_text(template.replace("__REPORT_DATA__", payload), encoding="utf-8")
        return {"status": "passed", "report": str(output / "report.json"), "view": str(output / "index.html")}
    except Exception as error:
        write_json(output / "failure.json", {"status": "failed", "error_type": type(error).__name__, "error": str(error)})
        raise


def confirm(source, report_path, selection_path):
    report_path = Path(report_path).resolve()
    output_path(report_path.parent)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    selection = json.loads(Path(selection_path).read_text(encoding="utf-8"))
    if (selection.get("schema_version") != 1 or selection.get("confirmed") is not True
            or selection.get("source_sha256") != sha(source) or report["source_sha256"] != sha(source)
            or selection.get("report_sha256") != sha(report_path)):
        raise ValueError("Selection must confirm the unchanged source and exact inspection report")
    current = inspect(source)
    if any(report[key] != current[key] for key in ("pages", "parts", "masters", "source_sha256")):
        raise ValueError("Inspection structure no longer matches the source")
    pages = selection.get("editable_pages")
    if not isinstance(pages, list) or not pages or any(type(n) is not int for n in pages) or len(pages) != len(set(pages)) or not set(pages) <= {p["page"] for p in report["pages"]}:
        raise ValueError("Select valid unique page numbers")
    protected = selection.get("protected_objects")
    objects = {node["id"]: page["page"] for page in report["pages"] for node in flatten(page["objects"])}
    if not isinstance(protected, list) or any(not isinstance(n, str) for n in protected) or len(protected) != len(set(protected)) or not set(protected) <= objects.keys():
        raise ValueError("Unknown or duplicate protected object")
    if any(page not in pages and identity not in protected for identity, page in objects.items()):
        raise ValueError("Every object on unchanged pages must stay protected")
    if any(node["id"] not in protected for page in report["pages"] for node in flatten(page["objects"])
           if node["type"] == "unsupported"):
        raise ValueError("Unsupported objects must remain protected")
    # Groups and descendants must agree; contradictory protection cannot be interpreted safely.
    for identity in objects:
        prefix = identity + "/"
        if identity in protected and any(child.startswith(prefix) and child not in protected for child in objects):
            raise ValueError("Protected group must include all descendants")
    for entry in report["render"]["files"]:
        path = (report_path.parent / entry["path"]).resolve()
        if not path.is_relative_to(report_path.parent) or sha(path) != entry["sha256"]:
            raise ValueError("Render baseline changed")
    target = report_path.with_name("protection.json")
    if target.exists():
        raise FileExistsError("Protection already saved; create a new inspection for a revised selection")
    receipt = {"schema_version": 1, "source_sha256": report["source_sha256"], "report_sha256": sha(report_path),
               "editable_pages": pages, "protected_objects": protected,
               "protected_parts": {k: v for k, v in report["parts"].items() if k.startswith(("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/"))},
               "render_status": report["render"]["status"]}
    write_json(target, receipt, exclusive=True)
    return {"status": "passed", "protection": str(target), "sha256": sha(target)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--confirm-selection", type=Path)
    args = parser.parse_args()
    try:
        if args.confirm_selection:
            if not args.report:
                raise ValueError("Provide --report")
            result = confirm(args.source, args.report, args.confirm_selection)
        else:
            if not args.output:
                raise ValueError("Provide --output")
            result = build(args.source, args.output, args.render)
        print(json.dumps(result, ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"status": "failed", "error_type": type(error).__name__, "error": str(error)}, ensure_ascii=False))
        raise SystemExit(1)
