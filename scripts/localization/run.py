"""Extract contextual translation units and apply a complete confirmed language bundle."""
import argparse
from io import BytesIO
import importlib.util
import json
import os
from pathlib import Path
import posixpath
import re
import sys
import tempfile
from zipfile import ZipFile

from jsonschema import validate
from lxml import etree
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('native_inspector', ROOT / 'scripts/native/inspect.py')
inspector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspector)
NS = {'a':'http://schemas.openxmlformats.org/drawingml/2006/main',
      'c':'http://schemas.openxmlformats.org/drawingml/2006/chart',
      'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


def xml(data):
    return etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))


def glossary(path):
    value = json.loads(Path(path).read_text(encoding='utf-8'))
    validate(value, json.loads((ROOT / 'schemas/glossary.schema.json').read_text(encoding='utf-8')))
    keys = [item['source'] for item in value['entries']]
    if len(keys) != len(set(keys)):
        raise ValueError('Resolve glossary priority conflicts before confirmation')
    return value


def unit_nodes(parts):
    for part in sorted(parts):
        if re.fullmatch(r'ppt/(slides/slide|notesSlides/notesSlide)\d+\.xml', part):
            tree = xml(parts[part])
            for index, paragraph in enumerate(tree.findall('.//a:p', NS)):
                runs = paragraph.findall('.//a:t', NS)
                if runs and ''.join(node.text or '' for node in runs).strip():
                    yield part, tree, f'{part}#p:{index}', runs
        elif re.fullmatch(r'ppt/charts/chart\d+\.xml', part):
            tree = xml(parts[part])
            for index, node in enumerate(tree.findall('.//c:strCache/c:pt/c:v', NS)):
                if node.text:
                    yield part, tree, f'{part}#label:{index}', [node]


def extract(source, glossary_path, output):
    source = Path(source)
    terms = glossary(glossary_path)
    before = inspector.sha(source)
    with ZipFile(source) as archive:
        parts = {n:archive.read(n) for n in archive.namelist()}
    contexts = {}
    records = []
    protected = terms.get('protected_literals', [])
    for part, tree, identity, nodes in unit_nodes(parts):
        text = ''.join(n.text or '' for n in nodes)
        contexts.setdefault(part, []).append(text)
        if text in protected:
            continue
        records.append({'id':identity, 'source':text, 'runs':[n.text or '' for n in nodes], 'part':part})
    result = {'schema_version':1, 'source_sha256':before, 'glossary_sha256':inspector.sha(glossary_path),
              'contexts':contexts, 'units':records, 'required_languages':['en','ko']}
    if inspector.sha(source) != before:
        raise ValueError('Source changed during extraction')
    output = inspector.output_path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    inspector.write_json(output, result, exclusive=True)
    return result


def update_workbook(parts, chart_part, chart_tree):
    external = chart_tree.find('c:externalData', NS)
    if external is None:
        raise ValueError('Chart label workbook is missing')
    folder, name = posixpath.split(chart_part)
    rels = xml(parts[posixpath.join(folder, '_rels', name+'.rels')])
    rid = external.get('{'+NS['r']+'}id')
    target = next((r.get('Target') for r in rels if r.get('Id')==rid and r.get('TargetMode')!='External'), None)
    if target is None:
        raise ValueError('External chart workbook is unsupported')
    workbook_part = posixpath.normpath(posixpath.join(folder,target))
    if workbook_part not in parts:
        raise ValueError('Missing embedded workbook')
    book = load_workbook(BytesIO(parts[workbook_part]))
    for ref in chart_tree.findall('.//c:strRef', NS):
        formula = ref.find('c:f', NS)
        match = re.fullmatch(r"'?([^'!]+)'?!\$([A-Z]+)\$(\d+)(?::\$([A-Z]+)\$(\d+))?", formula.text if formula is not None else '')
        points = ref.findall('c:strCache/c:pt', NS)
        if not match or (match[4] and match[4]!=match[2]):
            raise ValueError('Unsupported chart label formula')
        for point in points:
            row = int(match[3])+int(point.get('idx'))
            if match[5] and row>int(match[5]):
                raise ValueError('Chart label outside workbook range')
            book[match[1]][f'{match[2]}{row}'] = point.find('c:v',NS).text
    stream = BytesIO()
    book.save(stream)
    parts[workbook_part] = stream.getvalue()


QUARTERS = re.compile(r"第?([一二三四1-4])季度|([1-4])분기|\bQ([1-4])\b|\b(first|second|third|fourth) quarter\b", re.I)


def numeric_tokens(text):
    return sorted(re.findall(r'\d+(?:[.,]\d+)*%?',QUARTERS.sub('',text)))


def verify_quarters(source, target):
    names = {'一':'1','二':'2','三':'3','四':'4','first':'1','second':'2','third':'3','fourth':'4'}
    def values(text):
        result = []
        for match in QUARTERS.finditer(text):
            value = next(group for group in match.groups() if group).lower()
            result.append(names.get(value,value))
        return sorted(result)
    if values(source) != values(target):
        raise ValueError('Quarter meaning changed in translation')


def apply(source, request_path, glossary_path, bundle_path, language, output):
    if language not in ('en','ko'):
        raise ValueError('Choose en or ko')
    terms = glossary(glossary_path)
    request = json.loads(Path(request_path).read_text(encoding='utf-8'))
    bundle = json.loads(Path(bundle_path).read_text(encoding='utf-8'))
    source = Path(source)
    before = inspector.sha(source)
    if (bundle.get('confirmed') is not True or bundle.get('source_sha256')!=before
            or request['source_sha256']!=before or request['glossary_sha256']!=inspector.sha(glossary_path)
            or bundle.get('request_sha256')!=inspector.sha(request_path)):
        raise ValueError('Confirm the exact source, extraction and glossary')
    translated = bundle.get('translations',{}).get(language,{})
    expected = {u['id']:u for u in request['units']}
    if set(translated)!=set(expected):
        raise ValueError('Translation bundle is missing units or contains unknown IDs')
    with ZipFile(source) as archive:
        infos = archive.infolist()
        parts = {item.filename:archive.read(item) for item in infos}
    # Parse each part once so multiple logical units keep one consistent document tree.
    trees = {}
    live = {identity:(part,nodes) for part,tree,identity,nodes in unit_nodes(parts)}
    required = {identity for identity,(part,nodes) in live.items()
                if ''.join(n.text or '' for n in nodes) not in terms.get('protected_literals',[])}
    if set(expected) != required:
        raise ValueError('Extraction omitted source units')
    for identity, unit in expected.items():
        if unit['part'] != live.get(identity, (None,None))[0]:
            raise ValueError('Unit part binding changed')
        if identity not in live or ''.join(n.text or '' for n in live[identity][1])!=unit['source']:
            raise ValueError('Source unit changed')
        if unit['runs'] != [n.text or '' for n in live[identity][1]]:
            raise ValueError('Source formatting runs changed')
        value = translated[identity]
        if not isinstance(value,list) or len(value)!=len(unit['runs']) or any(not isinstance(v,str) for v in value):
            raise ValueError('Explicit translation runs must preserve the source run count')
        text = ''.join(value)
        if not text.strip() or re.search(r'__TERM_|\[\[TERM|<TERM|TODO_TRANSLATE',text):
            raise ValueError('Translation is empty or contains unexpanded protection markers')
        verify_quarters(unit['source'],text)
        if numeric_tokens(unit['source'])!=numeric_tokens(text):
            raise ValueError('Translation changed numbers, dates or percentages')
        for literal in terms.get('protected_literals',[]):
            if literal in unit['source'] and unit['source'].count(literal)!=text.count(literal):
                raise ValueError('Protected brand literal changed')
        source_units = re.findall(r'(?<![A-Za-z])(?:CNY|USD|KRW|EUR|JPY|kWh|MW|GW|kg|km|mm|cm)(?![A-Za-z])',unit['source'],re.I)
        target_units = re.findall(r'(?<![A-Za-z])(?:CNY|USD|KRW|EUR|JPY|kWh|MW|GW|kg|km|mm|cm)(?![A-Za-z])',text,re.I)
        if sorted(u.casefold() for u in source_units)!=sorted(u.casefold() for u in target_units):
            raise ValueError('Currency or measurement unit changed')
        for entry in terms['entries']:
            if entry['source'] in unit['source'] and entry[language].casefold() not in text.casefold():
                raise ValueError('Confirmed enterprise terminology is missing')
        part = unit['part']
        tree = trees.setdefault(part, xml(parts[part]))
        kind, index = identity.rsplit('#',1)[1].split(':')
        if kind=='p':
            nodes = tree.findall('.//a:p',NS)[int(index)].findall('.//a:t',NS)
        else:
            nodes = [tree.findall('.//c:strCache/c:pt/c:v',NS)[int(index)]]
        for node, target in zip(nodes,value):
            node.text = target
    for part,tree in trees.items():
        if part.startswith('ppt/charts/'):
            update_workbook(parts, part, tree)
        parts[part] = etree.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)
    output = inspector.output_path(output)
    if output.exists():
        raise FileExistsError('Preserve the previous language output')
    output.parent.mkdir(parents=True,exist_ok=True)
    if inspector.sha(source)!=before:
        raise ValueError('Source changed during localization')
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        candidate = Path(temp)/'candidate.pptx'
        with ZipFile(candidate,'w') as archive:
            for info in infos:
                archive.writestr(info,parts[info.filename])
        inspector.inspect(candidate)
        os.link(candidate,output)
    return {'status':'passed','language':language,'output':str(output),'sha256':inspector.sha(output),'units':len(expected)}


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['extract','apply','save-glossary'])
    for key in ['source','request','glossary','bundle','output']:
        p.add_argument('--'+key,type=Path)
    p.add_argument('--language',choices=['en','ko'])
    args=p.parse_args()
    try:
        if args.action=='extract':
            result=extract(args.source,args.glossary,args.output)
        elif args.action=='apply':
            result=apply(args.source,args.request,args.glossary,args.bundle,args.language,args.output)
        else:
            result=glossary(args.glossary)
            target=inspector.output_path(args.output)
            target.parent.mkdir(parents=True,exist_ok=True)
            inspector.write_json(target,result,exclusive=True)
        print(json.dumps(result,ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False))
        raise SystemExit(1)
