"""Inspect template containers without running third-party code or counting color changes as layouts."""
from collections import Counter
import hashlib
import io
import json
import posixpath
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile
import xml.etree.ElementTree as ET

P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
C = '{http://schemas.openxmlformats.org/drawingml/2006/chart}'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def inspect_pptx(source):
    raw = Path(source).read_bytes() if isinstance(source, (str, Path)) else source
    with ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 10000 or sum(i.file_size for i in entries) > 256 * 1024 * 1024:
            raise ValueError('Bounded PPTX inspection limit exceeded')
        names = archive.namelist()
        if len(set(names)) != len(names):
            raise ValueError('Duplicate PPTX entries')
        active = [n for n in names if any(s in n.lower() for s in ('vbaproject', 'activex'))]
        if active:
            raise ValueError('Active or embedded payloads require a separate review')
        embedded_workbooks = []
        for name in names:
            if name.endswith('/') or '/embeddings/' not in name.lower():
                continue
            if not name.lower().endswith('.xlsx'):
                raise ValueError('Only inspected data workbooks may be embedded')
            with ZipFile(io.BytesIO(archive.read(name))) as workbook:
                if len(workbook.infolist()) > 1000 or sum(i.file_size for i in workbook.infolist()) > 16*1024*1024:
                    raise ValueError('Bounded embedded workbook limit exceeded')
                for item in workbook.namelist():
                    if any(s in item.lower() for s in ('vbaproject','activex','externallinks','connections','embeddings/')):
                        raise ValueError('Active or linked embedded workbook')
                    if item.endswith(('.xml','.rels')):
                        value = workbook.read(item)
                        if b'<!ENTITY' in value.upper() or b'<!DOCTYPE' in value.upper():
                            raise ValueError('Unsafe workbook XML')
                        document = ET.fromstring(value)
                        if item.endswith('.rels') and any(r.get('TargetMode') == 'External' for r in document):
                            raise ValueError('External workbook relationship')
            embedded_workbooks.append(name)
        for name in names:
            pure = PurePosixPath(name)
            if pure.is_absolute() or '..' in pure.parts or '\\' in name or ':' in name:
                raise ValueError('Unsafe PPTX member')

        def xml(name):
            value = archive.read(name)
            if len(value) > 16 * 1024 * 1024 or b'<!ENTITY' in value.upper() or b'<!DOCTYPE' in value.upper():
                raise ValueError('Unsupported XML declaration or size')
            return ET.fromstring(value)

        relationships = []
        for name in names:
            if name.endswith('.rels'):
                relationships.extend({'type': r.get('Type', '').rsplit('/', 1)[-1], 'target': r.get('Target', '')}
                                     for r in xml(name) if r.get('TargetMode') == 'External')
        if any(r['type'] != 'hyperlink' for r in relationships):
            raise ValueError('Externally linked content requires a separate review')
        presentation = xml('ppt/presentation.xml')
        size = presentation.find(P+'sldSz')
        width, height = int(size.get('cx')), int(size.get('cy'))
        relationships_by_id = {r.get('Id'): r.get('Target') for r in xml('ppt/_rels/presentation.xml.rels')}
        slides = []
        for slide in presentation.findall(P+'sldIdLst/'+P+'sldId'):
            target = relationships_by_id.get(slide.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'))
            if not target:
                raise ValueError('Missing slide relationship')
            name = target.lstrip('/') if target.startswith('/') else posixpath.normpath('ppt/'+target)
            if not re.fullmatch(r'ppt/slides/slide\d+\.xml', name) or name not in names:
                raise ValueError('Unsupported slide relationship')
            slides.append(name)
        rows = []
        for number, name in enumerate(slides, 1):
            root = xml(name)
            native = list(root.iter(P+'sp'))
            pictures = list(root.iter(P+'pic'))
            texts = [t.text or '' for t in root.iter(A+'t')]
            parts = []
            for tag in ('sp', 'pic', 'graphicFrame', 'cxnSp'):
                for shape in root.iter(P+tag):
                    transform = shape.find('.//'+A+'xfrm')
                    if transform is None:
                        transform = shape.find('.//'+P+'xfrm')
                    if transform is None:
                        continue
                    off, ext = transform.find(A+'off'), transform.find(A+'ext')
                    if off is None or ext is None:
                        continue
                    coords = [round(int(off.get('x', 0))/width*100), round(int(off.get('y', 0))/height*100),
                              round(int(ext.get('cx', 0))/width*100), round(int(ext.get('cy', 0))/height*100)]
                    geometry = shape.find('.//'+A+'prstGeom')
                    table = shape.find('.//'+A+'tbl')
                    parts.append([tag, geometry.get('prst') if geometry is not None else None, coords,
                                  [len(table.findall(A+'tr')), len(table.findall(A+'tblGrid/'+A+'gridCol'))] if table is not None else None])
            chart_count = len(list(root.iter(C+'chart')))
            rows.append({'page': number, 'native_shapes': len(native), 'pictures': len(pictures),
                         'text_runs': len(texts), 'charts': chart_count,
                         'geometry_sha256': digest(sorted(parts, key=repr)),
                         'image_only': not texts and not native and bool(pictures)})
        if not rows:
            raise ValueError('No slides')
        inner = [r['geometry_sha256'] for r in rows[1:]]
        return {'source_sha256': hashlib.sha256(raw).hexdigest(), 'pages': len(rows), 'slides': rows,
                'inner_structure_sha256': digest(sorted(inner)),
                'inner_layouts': dict(Counter(inner)), 'active_content': False,
                'external_hyperlinks': relationships,
                'inspected_embedded_workbooks': embedded_workbooks,
                'editable_text_runs': sum(r['text_runs'] for r in rows),
                'image_only_pages': sum(r['image_only'] for r in rows),
                'native_editable_candidate': any(r['text_runs'] for r in rows),
                'render_status': 'not_verified', 'visual_status': 'not_verified',
                'scope': 'geometry_ignores_text_color_and_image_bytes; structural_similarity_is_not_visual_acceptance'}


def inner_similarity(first, second):
    """Multiset overlap excludes cover, text content, colors and image bytes."""
    a, b = Counter(first['inner_layouts']), Counter(second['inner_layouts'])
    common = sum((a & b).values())
    return common / max(sum(a.values()), sum(b.values()), 1)


def select_diverse(candidates, limit=12, maximum_similarity=.75):
    """Greedy inner-layout coverage; never fill the quota with near duplicates."""
    if not candidates or limit < 1:
        return []
    remaining = list(candidates)
    selected = [remaining.pop(0)]
    while remaining and len(selected) < limit:
        best = min(remaining, key=lambda r: max(inner_similarity(r, chosen) for chosen in selected))
        overlap = max(inner_similarity(best, chosen) for chosen in selected)
        if overlap >= maximum_similarity:
            break
        selected.append(best)
        remaining.remove(best)
    return selected
