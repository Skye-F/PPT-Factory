"""Resolve confirmed content into native primitives, preserving explicit resource provenance."""

import copy
import math
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/catalog"))
from scan import CatalogScanner, bounded_path

WIDTH, HEIGHT = 13.333333, 7.5
COLORS = {"bg", "ink", "accent"}
STYLE_KEYS = {"fontSize", "fontFace", "color", "fill", "lineColor", "lineWidth", "bold", "align"}


def luminance(color):
    values = [int(color[index:index+2], 16) / 255 for index in (0, 2, 4)]
    values = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in values]
    return sum(a*b for a, b in zip(values, (.2126, .7152, .0722)))


def contrast(a, b):
    bright, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (bright+.05)/(dark+.05)


def resolve_inputs(state):
    if state["mode"] != "create":
        raise ValueError("This adapter creates native decks; use the separate edit/localization routes")
    content = state["confirmations"].get("content", {}).get("data", {})
    design = state["confirmations"].get("design", {}).get("data", {})
    if set(content) != {"deck"} or set(design) != {"spec"}:
        raise ValueError("Confirm content.data.deck and design.data.spec first")
    deck, spec = copy.deepcopy(content["deck"]), copy.deepcopy(design["spec"])
    if not isinstance(deck, dict) or set(deck) - {"title", "brand", "slides"} or not isinstance(deck.get("slides"), list) or not 1 <= len(deck["slides"]) <= 60:
        raise ValueError("Deck requires 1 to 60 slides, title and brand")
    if any(not isinstance(deck.get(key), str) or not deck[key].strip() for key in ("title", "brand")):
        raise ValueError("Deck title and brand must be nonempty text")
    identities = set()
    for slide in deck["slides"]:
        if not isinstance(slide, dict) or set(slide) - {"id", "kind", "title", "body", "notes", "bullets", "table", "chart", "sources"}:
            raise ValueError("Unsupported slide fields")
        if any(not isinstance(slide.get(key), str) or not slide[key].strip() for key in ("id", "title", "body", "notes")):
            raise ValueError("Each slide requires stable ID, title, body and notes")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", slide["id"]) or slide["id"] in identities:
            raise ValueError("Slide IDs must be unique simple identifiers")
        identities.add(slide["id"])
        if slide.get("kind", "content") not in ("cover", "content", "data"):
            raise ValueError("Use custom layouts for other page structures, not unknown kinds")
        for key in ("bullets", "sources"):
            if key in slide and (not isinstance(slide[key], list) or any(not isinstance(item, str) or not item.strip() for item in slide[key])):
                raise ValueError(f"{key} requires nonempty text items")
        if "table" in slide:
            rows = slide["table"]
            if not isinstance(rows, list) or not rows or any(not isinstance(row, list) or not row or any(not isinstance(cell, str) for cell in row) for row in rows) or len({len(row) for row in rows}) != 1:
                raise ValueError("Table must have rectangular text rows")
        if "chart" in slide:
            chart = slide["chart"]
            if not isinstance(chart, dict) or set(chart) != {"labels", "values"} or not isinstance(chart["labels"], list) or not isinstance(chart["values"], list) or not chart["labels"] or len(chart["labels"]) != len(chart["values"]):
                raise ValueError("Chart requires equally sized labels and values")
            if any(not isinstance(value, str) for value in chart["labels"]) or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 for value in chart["values"]):
                raise ValueError("Initial bar chart supports text labels and finite nonnegative values")
    if not isinstance(spec, dict) or set(spec) - {"mode", "layout", "palette", "fontFace", "references", "layouts"}:
        raise ValueError("Unsupported design spec fields")
    if spec.get("mode") not in ("parameter_sample", "custom_layout") or spec.get("layout", "editorial") not in ("editorial", "split", "poster"):
        raise ValueError("Choose an explicit parameter sample or a custom layout")
    catalog = CatalogScanner(ROOT).scan()
    if catalog["issues"]:
        raise ValueError("Repair the catalog before preparing a deck")
    resources = {item["id"]: item for item in catalog["resources"]}
    selection = state["selection"]
    if not selection or selection.get("resource_id") not in resources:
        raise ValueError("Select a current catalog resource first")
    primary = resources[selection["resource_id"]]
    if selection.get("fingerprint") != primary["fingerprint"]:
        raise ValueError("Selection fingerprint changed; review a fresh gallery")
    references = spec.get("references")
    if not isinstance(references, list) or not references:
        raise ValueError("Design references must explicitly bind resource IDs and fingerprints")
    for reference in references:
        if not isinstance(reference, dict) or set(reference) != {"resource_id", "fingerprint", "role"} or reference["role"] not in ("primary", "palette", "layout", "typography"):
            raise ValueError("Invalid design reference")
        current = resources.get(reference["resource_id"])
        if not current or current["availability"] != "local" or current["fingerprint"] != reference["fingerprint"]:
            raise ValueError("A design resource changed or is unavailable")
    if not any(item["resource_id"] == primary["id"] and item["role"] == "primary" for item in references):
        raise ValueError("Design references must include the selected primary resource")
    if spec["mode"] == "parameter_sample" and primary["kind"] != "style":
        raise ValueError("This resource needs its dedicated adapter or an explicitly reviewed custom layout; no silent generic conversion")
    palette_source = next((resources[item["resource_id"]] for item in references if item["role"] == "palette"), primary)
    source_text = bounded_path(ROOT, ROOT / palette_source["path"]).read_text(encoding="utf-8")
    colors = [color.lstrip("#").upper() for color in palette_source.get("metadata", {}).get("palette", [])]
    colors += re.findall(r"#([0-9a-fA-F]{6})\b", source_text)
    colors = list(dict.fromkeys(color.upper() for color in colors))
    bg = max(colors, key=luminance) if colors else "F8FAFC"
    ink = max(colors + ["142236"], key=lambda color: contrast(color, bg))
    accent = next((color for color in colors if color not in (bg, ink)), "1755B3")
    palette = {"bg": bg, "ink": ink, "accent": accent}
    if "palette" in spec:
        if not isinstance(spec["palette"], dict) or set(spec["palette"]) != COLORS or any(not isinstance(value, str) or not re.fullmatch(r"[a-fA-F0-9]{6}", value) for value in spec["palette"].values()):
            raise ValueError("Palette requires bg, ink and accent as six digit hex")
        palette = {key: value.upper() for key, value in spec["palette"].items()}
    if contrast(palette["bg"], palette["ink"]) < 4.5:
        raise ValueError("Body foreground/background contrast is below 4.5")
    font = spec.get("fontFace", "Microsoft YaHei")
    if not isinstance(font, str) or not re.fullmatch(r"[\w -]{1,96}", font):
        raise ValueError("Invalid local font name")
    return deck, spec, palette, font


def default_nodes(slide, spec):
    nodes = [dict(id="brand", type="text", bind="brand", x=.65, y=.35, w=10, h=.3, style={"fontSize": 12}),
             dict(id="title", type="text", bind="title", x=.65, y=1.05, w=12, h=.85, style={"fontSize": 30, "bold": True}),
             dict(id="body", type="text", bind="body", x=.65, y=2.05, w=12, h=.9, style={"fontSize": 20}),
             dict(id="rule", type="shape", shape="rect", x=.65, y=6.85, w=12, h=.035, style={"fill": "accent"})]
    kind = slide.get("kind", "content")
    if kind == "cover":
        nodes[1].update(y=2, h=1.45, w=10)
        nodes[1]["style"]["fontSize"] = 40
        nodes[2].update(y=3.9, w=10, h=1.3)
    elif spec.get("layout") == "split" and kind == "content":
        nodes.insert(0, dict(id="panel", type="shape", shape="rect", x=8.5, y=0, w=4.833333, h=7.5, style={"fill": "accent"}))
        nodes[2].update(w=7.2)
        nodes[3].update(w=7.2, h=1.3)
    elif spec.get("layout") == "poster" and kind == "content":
        nodes[1].update(y=1.3, h=1.5)
        nodes[1]["style"]["fontSize"] = 40
        nodes[2].update(y=3.1, h=1.2)
    if "bullets" in slide:
        nodes.append(dict(id="points", type="text", bind="bullets", x=.65, y=3.5 if spec.get("layout") != "poster" else 4.5, w=7.2 if spec.get("layout") == "split" else 12, h=2, style={"fontSize": 20}))
    if "table" in slide:
        nodes.append(dict(id="table", type="table", bind="table", x=.65, y=3.15, w=3.7, h=1.7, style={"fontSize": 16}))
    if "chart" in slide:
        nodes.append(dict(id="chart", type="chart", bind="chart", x=4.85, y=3.05, w=7.6, h=3.1, style={"fontSize": 14}))
    return nodes


def compose(state):
    deck, spec, palette, font = resolve_inputs(state)
    layouts = spec.get("layouts", {})
    if not isinstance(layouts, dict) or set(layouts) - {slide["id"] for slide in deck["slides"]}:
        raise ValueError("Layouts must refer to existing stable slide IDs")
    if spec["mode"] == "custom_layout" and set(layouts) != {slide["id"] for slide in deck["slides"]}:
        raise ValueError("Custom layout requires every page mapping")
    scene = {"schema_version": 1, "width": WIDTH, "height": HEIGHT, "title": deck["title"], "mode": spec["mode"], "references": spec["references"], "slides": []}
    for slide in deck["slides"]:
        nodes = layouts.get(slide["id"], default_nodes(slide, spec))
        if not isinstance(nodes, list) or not nodes or len(nodes) > 100:
            raise ValueError("A slide requires 1 to 100 native objects")
        output = {"id": slide["id"], "background": palette["bg"], "notes": slide["notes"], "sources": slide.get("sources", []), "elements": []}
        used, identities = set(), set()
        for node in nodes:
            if not isinstance(node, dict) or set(node) - {"id", "type", "bind", "shape", "x", "y", "w", "h", "style"}:
                raise ValueError("Unknown scene node field")
            identity = node.get("id")
            if not isinstance(identity, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", identity) or identity in identities:
                raise ValueError("Node IDs must be unique simple identifiers")
            identities.add(identity)
            if node.get("type") not in ("text", "shape", "table", "chart"):
                raise ValueError("Unsupported native object type")
            values = [node.get(key) for key in ("x", "y", "w", "h")]
            if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in values):
                raise ValueError("Object geometry must be finite numbers")
            x, y, w, h = values
            if min(x, y) < 0 or min(w, h) <= 0 or x+w > WIDTH+.00001 or y+h > HEIGHT+.00001:
                raise ValueError("Native object escapes the canvas")
            style = node.get("style", {})
            if not isinstance(style, dict) or set(style) - STYLE_KEYS:
                raise ValueError("Unsupported native object style")
            style = {"fontSize": 20, "fontFace": font, "color": palette["ink"], **style}
            for key in ("color", "fill", "lineColor"):
                if key in style:
                    style[key] = palette.get(style[key], style[key])
                    if not isinstance(style[key], str) or not re.fullmatch(r"[0-9a-fA-F]{6}", style[key]):
                        raise ValueError("Invalid object color")
            if isinstance(style["fontSize"], bool) or not isinstance(style["fontSize"], (int, float)) or not 8 <= style["fontSize"] <= 96:
                raise ValueError("Unsupported font size")
            if not isinstance(style["fontFace"], str) or not re.fullmatch(r"[\w -]{1,96}", style["fontFace"]) or style.get("align", "left") not in ("left", "center", "right") or not isinstance(style.get("bold", False), bool):
                raise ValueError("Invalid text style")
            if "lineWidth" in style and (isinstance(style["lineWidth"], bool) or not isinstance(style["lineWidth"], (int, float)) or not math.isfinite(style["lineWidth"]) or not 0 <= style["lineWidth"] <= 12):
                raise ValueError("Invalid line width")
            element = {**copy.deepcopy(node), "style": style}
            if node["type"] == "shape":
                if node.get("shape") not in ("rect", "ellipse", "line"):
                    raise ValueError("Unsupported native shape")
            else:
                binding = node.get("bind")
                if binding in used or binding not in ("title", "body", "brand", "bullets", "table", "chart", "sources"):
                    raise ValueError("Content binding is missing, repeated or unsupported")
                used.add(binding)
                value = deck["brand"] if binding == "brand" else slide.get(binding)
                if value is None or (node["type"] == "table" and binding != "table") or (node["type"] == "chart" and binding != "chart") or (node["type"] == "text" and binding in ("table", "chart")):
                    raise ValueError("Content binding and native object type do not match")
                element["value"] = "\n".join(value) if isinstance(value, list) and node["type"] == "text" else value
                if node["type"] == "table" and len(value)*style["fontSize"]*1.6 > h*72:
                    raise ValueError("Table needs more vertical space")
                if node["type"] == "text":
                    capacity = max(1, w*72/style["fontSize"])
                    lines = sum(max(1, math.ceil(sum(1 if ord(char)>255 else .55 for char in line)/capacity)) for line in element["value"].split("\n"))
                    if lines*style["fontSize"]*1.25 > h*72:
                        raise ValueError(f"Text needs more space: {slide['id']}/{identity}; revise wording or geometry")
            output["elements"].append(element)
        if not {"title", "body", "brand", *({"bullets", "table", "chart"} & set(slide))}.issubset(used):
            raise ValueError("Layout omits confirmed content")
        scene["slides"].append(output)
    return scene
