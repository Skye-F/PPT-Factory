"""Build a private six-layer Design Profile and reuse the exact original package."""

import sys

if __name__ == '__main__':
    sys.path.pop(0)  # The sibling inspect.py must not shadow Python's inspect module.

import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from zipfile import ZipFile

from lxml import etree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


inspector = load_module('profile_inspector', HERE/'inspect.py')
dependencies = load_module('profile_preserve', ROOT/'scripts/adapters/pptxgenjs/preserve.py').dependencies
NS = {'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
      'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


def xml(data):
    return etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))


def ident(node):
    return etree.QName(node).localname


def entry(directory, value, sha):
    path = (directory/value).resolve()
    if not path.is_relative_to(directory.resolve()) or inspector.sha(path) != sha:
        raise ValueError('Rendered evidence missing, changed or outside the inspection')
    return path


def read_render(report, report_path):
    render = report.get('render', {})
    if render.get('status') != 'passed':
        raise ValueError('Design Profile requires a real rendered baseline')
    images = {}
    readback = None
    for item in render['files']:
        path = entry(report_path.parent, item['path'], item['sha256'])
        if path.name == 'readback.json':
            if readback is not None:
                raise ValueError('Ambiguous render reports')
            readback = json.loads(path.read_text(encoding='utf-8-sig'))
        elif path.suffix.lower() == '.png':
            page_number = re.search(r'(\d+)$', path.stem)
            if not page_number or int(page_number[1]) in images:
                raise ValueError('Ambiguous rendered page names')
            images[int(page_number[1])] = item
    pages = list(range(1, len(report['pages'])+1))
    if (not readback or readback['status'] != 'passed' or readback['source_sha256'].lower() != report['source_sha256']
            or [row['slide'] for row in readback['slides']] != pages or sorted(images) != pages):
        raise ValueError('Render is not a complete baseline for this source')
    return images, readback


def package_profiles(parts, inventory):
    themes, backgrounds, paint, fonts = [], [], set(), set()
    for name, data in parts.items():
        if name.startswith('ppt/theme/') and name.endswith('.xml'):
            tree = xml(data)
            scheme = tree.find('.//a:clrScheme', NS)
            font_scheme = tree.find('.//a:fontScheme', NS)
            colors = {ident(color): {'type': ident(color[0]), **dict(color[0].attrib)} for color in scheme if len(color)} if scheme is not None else {}
            theme_fonts = {}
            if font_scheme is not None:
                for token in ('majorFont', 'minorFont'):
                    element = font_scheme.find('a:'+token, NS)
                    theme_fonts[token] = {ident(child): child.get('typeface') for child in element if ident(child) in ('latin', 'ea', 'cs')} if element is not None else {}
            themes.append({'part': name, 'sha256': inventory[name], 'colors': colors, 'fonts': theme_fonts})
        if not (name.endswith('.xml') and name.startswith(('ppt/slides/slide', 'ppt/slideLayouts/slideLayout', 'ppt/slideMasters/slideMaster'))):
            continue
        tree = xml(data)
        background = tree.find('./p:cSld/p:bg', NS)
        if background is not None:
            backgrounds.append({'part': name, 'sha256': inventory[name], 'encoded_types': [ident(c) for c in background.iter()][1:]})
        for tag in ('srgbClr', 'schemeClr'):
            paint.update((tag, c.get('val')) for c in tree.findall('.//a:'+tag, NS) if c.get('val'))
        fonts.update(int(c.get('sz'))/100 for c in tree.findall('.//a:rPr', NS) if (c.get('sz') or '').isdigit())
    paints = [{'type':kind, 'token':value} for kind,value in sorted(paint)]
    return themes, backgrounds, paints, sorted(fonts)


def build(source, report_path, review_path, output):
    source, report_path = Path(source).resolve(), Path(report_path).resolve()
    output = inspector.output_path(output)
    if output.exists() or output.suffix.lower() != '.json':
        raise ValueError('Choose a new JSON Design Profile')
    report = json.loads(report_path.read_text(encoding='utf-8'))
    review = json.loads(Path(review_path).read_text(encoding='utf-8'))
    report_sha = inspector.sha(report_path)
    live = inspector.inspect(source)
    if (any(report.get(key) != live[key] for key in ('source_sha256', 'parts', 'pages', 'masters'))
            or review.get('source_sha256') != live['source_sha256'] or review.get('report_sha256') != report_sha
            or review.get('confirmed') is not True or not isinstance(review.get('reuse_basis'), str)
            or not review['reuse_basis'].strip()):
        raise ValueError('Review must approve the exact source and inspection and document the reuse basis')
    images, host = read_render(report, report_path)
    reviews = review.get('pages', [])
    if ([row.get('page') for row in reviews] != list(range(1,len(report['pages'])+1))
            or any(not all(isinstance(row.get(key),str) and row[key].strip() for key in ('role','observation','rule')) for row in reviews)):
        raise ValueError('Describe role, visual observation and reuse rule for each rendered page in order')
    with ZipFile(source) as archive:
        parts = {name: archive.read(name) for name in report['parts']}
    inventory = report['parts']
    themes, backgrounds, paint, sizes = package_profiles(parts, inventory)
    presentation = xml(parts['ppt/presentation.xml'])
    canvas = presentation.find('./p:sldSz', NS)
    pages, charts, narratives, rules, warnings = [], [], [], [], []
    for page, visual, rendering in zip(report['pages'], reviews, host['slides']):
        page_no = page['page']
        closure = dependencies(parts, page['part'])
        nodes = list(inspector.flatten(page['objects']))
        pages.append({'page': page_no, 'part': page['part'], 'layout': page['layout'],
                      'dependency_sha256': {part: inventory[part] for part in sorted(closure)},
                      'ordered_objects': [{k: node[k] for k in ('id','type','geometry_emu','fonts')} for node in nodes]})
        for node in nodes:
            if node['type'] == 'chart':
                charts.append({'page': page_no, 'id': node['id'], 'kind': node['chart_type'],
                               'point_counts': [len(s['values']) for s in node.get('series', [])],
                               'data_status': node.get('data_status', 'recognized')})
            if node['type'] == 'table':
                charts.append({'page': page_no, 'id': node['id'], 'kind': 'table',
                               'rows': len(node['cells']), 'columns': max(map(len,node['cells']),default=0)})
        narratives.append({'page':page_no,'role':visual['role'],'observation':visual['observation'],'render':images[page_no]})
        rules.append({'page':page_no,'guidance':visual['rule'],'evidence':'structure_and_render_review'})
        overflowing = [m['object_path'] for m in rendering['measurements'] if m['overflow']]
        if overflowing:
            warnings.append({'page':page_no,'kind':'measured_overflow','objects':overflowing})
    external = [{'relationships_part': name, 'count': count} for name,data in parts.items() if name.endswith('.rels')
                and (count := sum(rel.get('TargetMode') == 'External' for rel in xml(data)))]
    assets = [{'part': name, 'sha256': inventory[name], 'size':len(data)} for name,data in sorted(parts.items())
              if name.startswith(('ppt/media/', 'ppt/embeddings/'))]
    result = {'schema_version':1, 'scope':'private_source_linked', 'source': {'name':source.name,'sha256':live['source_sha256'],
              'inspection_sha256':report_sha,'reuse_basis':review['reuse_basis']},
              'layers': {
                'visual_standards': {'theme':themes,'explicit_and_scheme_paints':paint,'explicit_type_sizes_pt':sizes,'font_inventory':live['fonts']},
                'spatial_composition': {'canvas_emu':[int(canvas.get(key)) for key in ('cx','cy')], 'pages':pages,
                                        'coordinate_note':'Group children use local coordinates. XML order is drawing order.'},
                'backgrounds_and_assets': {'explicit_backgrounds':backgrounds,'package_assets':assets,'external_relationships':external,
                                           'retention':'Original package retains assets; no public export.'},
                'data_visualization_language': {'editable_structures':charts,'style_rules_source':'See page-bound observations and decisions.'},
                'page_roles_and_narrative': narratives,
                'reuse_decisions': {'rules':rules,'unsupported_objects':live['unsupported'],'render_warnings':warnings,
                                    'candidate_routes':['same_package_copy','source_page_update'],
                                    'further_acceptance':['deep_inheritance_on_new_pages','multi_profile_merge','original_design']},
              }}
    if inspector.sha(source) != live['source_sha256'] or inspector.sha(report_path) != report_sha:
        raise ValueError('Source or inspection changed during profile creation')
    output.parent.mkdir(parents=True, exist_ok=True)
    inspector.write_json(output, result, exclusive=True)
    return result


def exact_copy(source, profile, approved_profile_sha, output):
    source, profile = Path(source).resolve(), Path(profile).resolve()
    output = inspector.output_path(output)
    if output.exists() or output.suffix.lower() != '.pptx':
        raise ValueError('Choose a new PPTX output')
    if inspector.sha(profile) != approved_profile_sha:
        raise ValueError('Profile changed after approval')
    data = json.loads(profile.read_text(encoding='utf-8'))
    expected = data['source']['sha256']
    if data['scope'] != 'private_source_linked' or inspector.sha(source) != expected:
        raise ValueError('Original PPTX no longer matches approved profile')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp)/'candidate.pptx'
        shutil.copyfile(source, staged)
        if inspector.sha(staged) != expected or inspector.sha(source) != expected or inspector.sha(profile) != approved_profile_sha:
            raise ValueError('Source or approval changed during copy')
        os.link(staged, output)
    return {'status':'passed','output':str(output),'sha256':inspector.sha(output),'scope':'exact_full_package_copy'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest='action', required=True)
    for action, names in [('build', ('source','report','review','output')),('copy',('source','profile','output'))]:
        parser = commands.add_parser(action)
        for name in names:
            parser.add_argument('--'+name, type=Path, required=True)
        if action == 'copy':
            parser.add_argument('--profile-sha256', required=True)
    args = p.parse_args()
    try:
        if args.action == 'build':
            data = build(args.source,args.report,args.review,args.output)
            result = {'status':'passed','output':str(args.output),'source_sha256':data['source']['sha256'],'layers':len(data['layers'])}
        else:
            result = exact_copy(args.source,args.profile,args.profile_sha256,args.output)
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({'status':'failed','error':str(error)},ensure_ascii=False))
        return 1


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
