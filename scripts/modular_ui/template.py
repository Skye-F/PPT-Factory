"""Read a pinned local PPTX colour scheme; never edit the template or copy its masters."""
import hashlib
import re
import zipfile
from xml.etree import ElementTree as ET
from modular_ui.assets import local_path
from modular_ui.palette import ROLES


def palette_from_template(spec):
    if not isinstance(spec,dict) or set(spec)-{'path','sha256','theme','roles'} or not {'path','sha256','roles'}<=set(spec):raise ValueError('Template needs a local path, approved SHA and explicit six-role scheme mapping')
    if not re.fullmatch('[a-f0-9]{64}',spec['sha256']):raise ValueError('Template needs the exact lowercase SHA256')
    if not isinstance(spec['roles'],dict) or set(spec['roles'])!=ROLES:raise ValueError('Map all six semantic roles explicitly')
    path=local_path(spec['path'])
    if path.suffix.lower()!='.pptx' or not path.is_file() or path.stat().st_size>100_000_000:raise ValueError('Use a bounded local PPTX template')
    actual=hashlib.sha256(path.read_bytes()).hexdigest()
    if actual!=spec['sha256']:raise ValueError('Template changed after the approved design mapping')
    with zipfile.ZipFile(path) as archive:
        choices=[name for name in archive.namelist() if re.fullmatch(r'ppt/theme/theme\d+\.xml',name)]
        selected=spec.get('theme')
        if not selected:
            if len(choices)!=1:raise ValueError('Multiple/no themes: choose the intended PPT theme explicitly')
            selected=choices[0]
        if selected not in choices or archive.getinfo(selected).file_size>2_000_000:raise ValueError('Unsupported or oversized template theme')
        scheme=ET.fromstring(archive.read(selected)).find('.//{http://schemas.openxmlformats.org/drawingml/2006/main}clrScheme')
        if scheme is None:raise ValueError('Template has no colour scheme')
        scheme_colors={}
        for role in scheme:
            children=list(role)
            if len(children)!=1:continue
            child=children[0];kind=child.tag.split('}')[-1]
            if list(child):raise ValueError('Template colour transforms are not supported; provide a reviewed flattened role mapping')
            value=child.attrib.get('val') if kind=='srgbClr' else child.attrib.get('lastClr') if kind=='sysClr' else None
            if value and re.fullmatch('[a-fA-F0-9]{6}',value):scheme_colors[role.tag.split('}')[-1]]='#'+value.upper()
        if any(not isinstance(v,str) or v not in scheme_colors for v in spec['roles'].values()):raise ValueError('Requested theme colours could not be resolved; provide a reviewed mapping')
        return {role:scheme_colors[key] for role,key in spec['roles'].items()}, {'path':spec['path'],'sha256':actual,'theme':selected,'roles':spec['roles'],'scope':'colour extraction only; no template master, typography or layout preservation'}
