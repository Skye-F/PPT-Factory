"""Repair generated media/table ID collisions using stable names; never patch upstream packages."""
import hashlib
import os
from pathlib import Path
import tempfile
from zipfile import ZipFile
from lxml import etree as ET

ROOT=Path(__file__).resolve().parents[2]
P='http://schemas.openxmlformats.org/presentationml/2006/main'
A='http://schemas.openxmlformats.org/drawingml/2006/main'
NS={'p':P,'a':A}


def validate(candidate):
    """Check preserved candidate bytes without repairing or changing any protected page."""
    with ZipFile(candidate) as archive:
        for name in archive.namelist():
            if name.startswith('ppt/slides/slide') and name.endswith('.xml'):
                tree=ET.fromstring(archive.read(name),ET.XMLParser(resolve_entities=False,no_network=True))
                ids=[n.get('id') for n in tree.findall('.//p:cNvPr',NS)]
                if len(ids)!=len(set(ids)):raise ValueError('Duplicate native object IDs after preservation; inspect and review a separate baseline, never rewrite protected original pages')


def normalize(candidate,scene):
    path=Path(candidate).resolve()
    if path.name not in ('candidate.pptx','components.pptx') or not any(path.is_relative_to(b) for b in (ROOT/'projects',ROOT/'tests/e2e/output')):raise ValueError('Identity normalization is only for fresh generated candidates')
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    with ZipFile(path) as archive:infos=archive.infolist();parts={i.filename:archive.read(i) for i in infos}
    changes=[]
    for index,page in enumerate(scene['slides'],1):
        name=f'ppt/slides/slide{index}.xml';tree=ET.fromstring(parts[name],ET.XMLParser(resolve_entities=False,no_network=True));properties=tree.findall('.//p:cNvPr',NS);modified=False
        for position,node in enumerate(page['elements'],2):
            if node['type'] not in ('video','table'):continue
            matches=[p for p in properties if p.get('name')==node['id']]
            if len(matches)!=1:raise ValueError('Generated native name cannot be bound to its scene object')
            prop=matches[0];old=prop.get('id');wanted=str(position)
            if sum(p.get('id')==old for p in properties)==1:continue
            if old==wanted:continue
            if any(p is not prop and p.get('id')==wanted for p in properties):raise ValueError('Expected native object ID already belongs to another object')
            # A duplicated old ID makes pre-existing timing/connector targets ambiguous. Do not guess.
            if tree.xpath('.//*[@spid=$identity or @shapeId=$identity] | .//a:stCxn[@id=$identity] | .//a:endCxn[@id=$identity]',namespaces=NS,identity=old):raise ValueError('Generated native ID has ambiguous shape references')
            prop.set('id',wanted);modified=True;changes.append({'page':index,'object_name':node['id'],'old_id':old,'new_id':wanted})
        ids=[p.get('id') for p in properties]
        if len(ids)!=len(set(ids)):raise ValueError('Unrecognized duplicate generated object IDs')
        if modified:parts[name]=ET.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)
    if changes:
        with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.pptx',delete=False) as stream:temporary=Path(stream.name)
        try:
            with ZipFile(temporary,'w') as archive:
                for info in infos:archive.writestr(info,parts[info.filename])
            if hashlib.sha256(path.read_bytes()).hexdigest()!=before:raise ValueError('Candidate changed during identity normalization')
            os.replace(temporary,path)
        finally:temporary.unlink(missing_ok=True)
    return {'stage':'native_object_identities','status':'passed','changes':changes,'before_sha256':before,'after_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'upstream_package':'unchanged'}
