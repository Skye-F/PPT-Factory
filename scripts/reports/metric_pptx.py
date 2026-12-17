"""Isolated native metric deck builder; no task-state approval or delivery mutation."""
import hashlib,json,subprocess
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as ET
from pptx import Presentation
from ..doctor import inspect_environment
from .metric_plan import make_plan
from ..native.generated_ids import normalize,validate as validate_ids

ROOT=Path(__file__).resolve().parents[2]

def digest(path):return hashlib.sha256(path.getvalue() if hasattr(path,'getvalue') else Path(path).read_bytes()).hexdigest()
def write_json(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
    if json.loads(Path(path).read_bytes())!=value:raise ValueError('JSON read-back mismatch')

def new_output(path):
    path=Path(path).absolute()
    for part in (path,*path.parents):
        if part==ROOT:break
        if part.is_symlink() or (hasattr(part,'is_junction') and part.is_junction()):raise ValueError('Linked output paths are unsupported')
    path=path.resolve()
    if not path.is_relative_to(ROOT/'projects') or path==ROOT/'projects':raise ValueError('Use a new child of projects')
    if path.exists():raise FileExistsError('Preserve previous output; choose a new directory')
    return path

def inspect(path,plan):
    validate_ids(path)
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if name.startswith('ppt/slides/slide') and name.endswith('.xml'):
                tree=ET.fromstring(archive.read(name))
                if any(node.get('anchor') not in {'t','ctr','b','just','dist'} for node in tree.xpath('//*[@anchor]')):raise ValueError('Invalid native text anchoring')
    if hasattr(path,'seek'):path.seek(0)
    prs=Presentation(path if hasattr(path,'read') else str(path));slides=[]
    for index,slide in enumerate(prs.slides):
        texts=[];tables=0;images=0;out=[]
        for shape in slide.shapes:
            if shape.has_text_frame:texts.append(shape.text)
            if shape.has_table:
                tables+=1;texts.extend(cell.text for row in shape.table.rows for cell in row.cells)
            images+=shape.shape_type==13
            if shape.left<0 or shape.top<0 or shape.left+shape.width>prs.slide_width+100 or shape.top+shape.height>prs.slide_height+100:out.append(shape.name)
        notes=slide.notes_slide.notes_text_frame.text
        if plan['source_sha256'] not in notes or plan['analysis']['metric']['basis'] not in notes:raise ValueError('Missing complete source/basis in notes')
        if plan['slides'][index]['title'] not in '\n'.join(texts):raise ValueError('Slide title read-back mismatch')
        if out:raise ValueError('Native object outside canvas: '+str(out))
        if images:raise ValueError('Metric native engine must not use raster images')
        slides.append({'page':index+1,'shapes':len(slide.shapes),'tables':tables,'images':images,'native_text_items':len(texts),'off_canvas':out,'notes':True,'text':texts})
    if len(slides)!=len(plan['slides']):raise ValueError('Page count mismatch')
    actual_tables=[s for s in prs.slides if any(shape.has_table for shape in s.shapes)]
    expected=[s for s in plan['slides'] if s['role']=='records']
    if len(actual_tables)!=len(expected):raise ValueError('Evidence page count mismatch')
    for slide,wanted in zip(actual_tables,expected):
        table=next(shape.table for shape in slide.shapes if shape.has_table)
        if [[cell.text for cell in row.cells] for row in table.rows]!=[wanted['headers'],*wanted['table']]:raise ValueError('Native table changed a full exact input value')
    return {'status':'passed','slides':slides,'pages':len(slides),'sha256':digest(path),'editability':'native text, shapes and tables; chart shapes are not Excel-bound; fonts referenced not embedded'}

def build(source,output,*,design=None,synthetic=False,variant=None):
    output=new_output(output);source=Path(source).resolve()
    if source.stat().st_size>1024*1024:raise ValueError('Input exceeds1MiB')
    raw=source.read_bytes();data=json.loads(raw);source_sha=hashlib.sha256(raw).hexdigest();renderer=Path(__file__).with_suffix('.cjs')
    if variant is None:plan=make_plan(data,design,synthetic=synthetic,source_sha256=source_sha)
    else:
        from .story_model import VARIANT,make_plan as story_plan
        from .story_layout import attach_scene
        if variant!=VARIANT:raise ValueError('Unsupported native metric design variant')
        plan=attach_scene(story_plan(data,design,synthetic=synthetic,source_sha256=source_sha));renderer=Path(__file__).with_name('story_pptx.cjs')
    env=inspect_environment();node=env['node']
    if not node['packages']['pptxgenjs']['available']:raise RuntimeError('Existing PptxGenJS unavailable; no automatic installation')
    output.mkdir(parents=True);write_json(output/'plan.json',plan)
    candidate=output/'candidate.pptx'
    result=subprocess.run([node['executable'],str(renderer),node['packages']['pptxgenjs']['path'],str(output/'plan.json'),str(candidate)],capture_output=True,timeout=60)
    (output/'generator.log').write_bytes(result.stdout+b'\n'+result.stderr)
    if result.returncode:
        write_json(output/'failure.json',{'stage':'native_pptx_generation','exit_code':result.returncode});raise RuntimeError('PptxGenJS generation failed; inspect generator.log')
    # Reuse the existing fresh-candidate repair for PptxGenJS table-ID collisions.
    # Only the named generated table may change; ambiguous references fail closed.
    scene={'slides':[]}
    with ZipFile(candidate) as archive:
        for index in range(1,len(plan['slides'])+1):
            tree=ET.fromstring(archive.read(f'ppt/slides/slide{index}.xml'))
            props=tree.findall('.//{http://schemas.openxmlformats.org/presentationml/2006/main}cNvPr')[1:]
            scene['slides'].append({'elements':[{'type':'table' if prop.get('name')=='metric-evidence' else 'shape','id':prop.get('name')} for prop in props]})
    write_json(output/'native-identities.json',normalize(candidate,scene))
    candidate.rename(output/'presentation.pptx')
    receipt=inspect(output/'presentation.pptx',plan)
    receipt.update(stage='native_metric_structure',approval=False,source_sha256=plan['source_sha256'],engine='operations-metrics-native',pptxgenjs_version=node['packages']['pptxgenjs']['version'],rendering='pending_real_powerpoint',visual='pending',independent_review='pending')
    if variant:receipt['variant']=variant
    write_json(output/'structure.json',receipt);return receipt
