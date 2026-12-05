"""Apply an explicitly confirmed mapping to unprotected native objects in a copy."""
import argparse
from io import BytesIO
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import posixpath
import re
import sys
import tempfile
from zipfile import ZipFile

from lxml import etree
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("native_inspector", ROOT / "scripts/native/inspect.py")
inspector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspector)
sys.path.insert(0, str(ROOT / "scripts/adapters/pptxgenjs"))
from preserve import dependencies

NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def xml(data):
    return etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))


def resolve(parts, part, identity):
    folder, name = posixpath.split(part)
    rels = xml(parts[posixpath.join(folder, "_rels", name + ".rels")])
    matches = [rel for rel in rels if rel.get("Id") == identity and rel.get("TargetMode") != "External"]
    if len(matches) != 1:
        raise ValueError("Missing or external object relationship")
    target = matches[0].get("Target")
    result = posixpath.normpath(posixpath.join(folder, target)) if not target.startswith("/") else target.lstrip("/")
    if result not in parts:
        raise ValueError("Missing object part")
    return result


def locate(root, identity):
    current = root.find("p:cSld/p:spTree", NS)
    for segment in identity.split("/"):
        candidates = [node for node in current if any(c.get("id") == segment for c in node.xpath("./*/p:cNvPr", namespaces=NS))]
        if len(candidates) != 1:
            raise ValueError("Object mapping is ambiguous or stale")
        current = candidates[0]
    return current


def set_text(node, expected, value):
    runs = node.findall(".//a:t", NS)
    if len(runs) != 1 or runs[0].text != expected or not isinstance(value, str):
        raise ValueError("Text replacement requires one exact existing run; preserve rich text through a dedicated mapping")
    runs[0].text = value


def apply(source, report_path, protection_path, mapping_path, output):
    source = Path(source).resolve()
    output = inspector.output_path(output)
    if output.exists():
        raise FileExistsError("Choose a new output file")
    report_path, protection_path = Path(report_path), Path(protection_path)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    protection = json.loads(protection_path.read_text(encoding="utf-8"))
    mapping = json.loads(Path(mapping_path).read_text(encoding="utf-8"))
    before = inspector.sha(source)
    if (mapping.get("confirmed") is not True or mapping.get("source_sha256") != before
            or mapping.get("report_sha256") != inspector.sha(report_path)
            or mapping.get("protection_sha256") != inspector.sha(protection_path)
            or protection["source_sha256"] != before or protection["report_sha256"] != inspector.sha(report_path)):
        raise ValueError("Confirm mapping against exact source, inspection and protection")
    live = inspector.inspect(source)
    if any(report[key] != live[key] for key in ("parts", "pages", "masters")):
        raise ValueError("Source inspection changed")
    for entry in report["render"]["files"]:
        path = (report_path.parent / entry["path"]).resolve()
        if not path.is_relative_to(report_path.parent.resolve()) or inspector.sha(path) != entry["sha256"]:
            raise ValueError("Source render baseline changed")
    objects = {node["id"]: (page, node) for page in report["pages"] for node in inspector.flatten(page["objects"])}
    protected = set(protection["protected_objects"])
    for identity, (page, node) in objects.items():
        if page["page"] not in protection["editable_pages"] and identity not in protected:
            raise ValueError("Unchanged page protection is incomplete")
    changes = mapping.get("changes")
    if not isinstance(changes, list) or not changes:
        raise ValueError("Provide explicit object changes")
    with ZipFile(source) as archive:
        infos = archive.infolist()
        parts = {item.filename: archive.read(item) for item in infos}
    original = dict(parts)
    seen = set()
    for change in changes:
        identity = change.get("id")
        key = (identity, change.get("row"), change.get("column")) if change.get("type") == "table" else (identity,)
        if identity not in objects or key in seen:
            raise ValueError("Unknown or duplicate object mapping")
        seen.add(key)
        page, item = objects[identity]
        if (page["page"] not in protection["editable_pages"] or identity in protected
                or any(identity.startswith(parent + "/") for parent in protected)):
            raise ValueError("Object is protected")
        part, local = identity.split("#", 1)
        tree = xml(parts[part])
        node = locate(tree, local)
        kind = change.get("type")
        if kind == "text" and item["type"] == "text":
            set_text(node, change.get("expected"), change.get("value"))
        elif kind == "table" and item["type"] == "table":
            row, column = change.get("row"), change.get("column")
            if type(row) is not int or type(column) is not int or min(row, column) < 0:
                raise ValueError("Table cell requires zero-based row and column")
            rows = node.findall(".//a:tbl/a:tr", NS)
            if row >= len(rows) or column >= len(rows[row].findall("a:tc", NS)):
                raise ValueError("Table cell is outside source bounds")
            set_text(rows[row].findall("a:tc", NS)[column], change.get("expected"), change.get("value"))
        elif kind == "chart" and item["type"] == "chart":
            chart_ref = node.find(".//c:chart", NS)
            chart_part = resolve(parts, part, chart_ref.get("{" + NS["r"] + "}id"))
            chart = xml(parts[chart_part])
            series = chart.findall(".//c:ser", NS)
            values = change.get("value")
            if len(series) != 1 or not isinstance(values, list) or not values or any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
                raise ValueError("Only finite single-series chart values are supported")
            cells = series[0].findall("c:val/c:numRef/c:numCache/c:pt/c:v", NS)
            if [float(v.text) for v in cells] != change.get("expected") or len(cells) != len(values):
                raise ValueError("Chart data mapping mismatch")
            formula = series[0].find("c:val/c:numRef/c:f", NS)
            match = re.fullmatch(r"'?([^'!]+)'?!\$([A-Z]+)\$(\d+):\$([A-Z]+)\$(\d+)", formula.text if formula is not None else "")
            if not match or match[2] != match[4] or int(match[5]) - int(match[3]) + 1 != len(values):
                raise ValueError("Unsupported chart workbook formula")
            external = chart.find("c:externalData", NS)
            if external is None:
                raise ValueError("Chart workbook is missing")
            workbook_part = resolve(parts, chart_part, external.get("{" + NS["r"] + "}id"))
            book = load_workbook(BytesIO(parts[workbook_part]))
            sheet = book[match[1]]
            for index, value in enumerate(values):
                address = f"{match[2]}{int(match[3])+index}"
                if sheet[address].value != change["expected"][index]:
                    raise ValueError("Chart workbook differs from cached values")
                sheet[address] = value
                cells[index].text = str(value)
            buffer = BytesIO()
            book.save(buffer)
            parts[workbook_part] = buffer.getvalue()
            parts[chart_part] = etree.tostring(chart, xml_declaration=True, encoding="UTF-8", standalone=True)
        else:
            raise ValueError("Unsupported object modification")
        if kind != "chart":
            parts[part] = etree.tostring(tree, xml_declaration=True, encoding="UTF-8", standalone=True)
    changed_parts = {name for name in parts if parts[name] != original[name]}
    for page in report["pages"]:
        if page["page"] not in protection["editable_pages"]:
            if dependencies(original, page["part"]) & changed_parts:
                raise ValueError("Changed part is shared by a protected page")
    for identity in protected:
        if identity not in objects:
            raise ValueError("Invalid protected identity")
        part, local = identity.split("#", 1)
        a = locate(xml(original[part]), local)
        b = locate(xml(parts[part]), local)
        if etree.tostring(a, method="c14n") != etree.tostring(b, method="c14n"):
            raise ValueError("Protected object changed")
        for chart in a.findall(".//c:chart", NS):
            target = resolve(original, part, chart.get("{" + NS["r"] + "}id"))
            if dependencies(original, target) & changed_parts:
                raise ValueError("Protected chart dependency changed")
    for part, expected in protection["protected_parts"].items():
        if hashlib.sha256(parts[part]).hexdigest() != expected:
            raise ValueError("Protected template part changed")
    if inspector.sha(source) != before:
        raise ValueError("Source changed during edit")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        candidate = Path(temp) / "candidate.pptx"
        with ZipFile(candidate, "w") as archive:
            for info in infos:
                archive.writestr(info, parts[info.filename])
        inspector.inspect(candidate)
        # Exclusive file creation preserves an existing deliverable even if another run races us.
        os.link(candidate, output)
    return {"status": "passed", "source_sha256": before, "output": str(output),
            "output_sha256": inspector.sha(output), "changed_parts": sorted(changed_parts), "page_count": len(report["pages"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "report", "protection", "mapping", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(apply(args.source, args.report, args.protection, args.mapping, args.output), ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"status": "failed", "error_type": type(error).__name__, "error": str(error)}, ensure_ascii=False))
        raise SystemExit(1)
