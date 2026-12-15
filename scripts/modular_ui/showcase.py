"""Opt-in component showcase; builds review candidates, never a formal approved delivery."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from xml.etree import ElementTree as ET
import zipfile

from jsonschema import Draft202012Validator
from palette import resolve
from relations import build
from analytics import build as build_data
from planning import build as build_time
from html_scene import render

ROOT=Path(__file__).resolve().parents[2]
CONFIG=ROOT/'design-systems/modular-ui'


def registry(batch='all'):
    items=json.loads((CONFIG/'components.json').read_text(encoding='utf-8'))['components']
    if batch=='all':return items
    selected=[c for c in items if c.get('batch')==batch]
    if not selected:raise ValueError('Unknown component batch')
    return selected


def component(identity,data,variant,colors):
    spec=next((c for c in registry() if c['id']==identity),None)
    if spec is None:raise ValueError('Unknown component ID')
    if variant not in spec['variants']:raise ValueError('Unknown component variant')
    for error in Draft202012Validator(spec['schema']).iter_errors(data):
        raise ValueError('Parameter '+'.'.join(map(str,error.absolute_path))+': violates '+str(error.validator))
    builder=build_data if spec.get('batch')=='data' else build_time if spec.get('batch')=='time' else build
    return builder(identity,data,variant,colors,spec['name'])


def inspect_pptx(path,scene):
    ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main','c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}
    pages=[]
    with zipfile.ZipFile(path) as archive:
        files=archive.namelist();slidefiles=[n for n in files if n.startswith('ppt/slides/slide') and n.endswith('.xml')]
        if len(slidefiles)!=len(scene['slides']):raise ValueError('PPTX page count changed')
        for index,page in enumerate(scene['slides'],1):
            tree=ET.fromstring(archive.read(f'ppt/slides/slide{index}.xml'))
            text=[e.text or '' for e in tree.findall('.//a:t',ns)]
            for node in page['elements']:
                if node['type']=='text' and node['value'] not in '\n'.join(text):raise ValueError('PPTX omitted text')
            picture_count=len(tree.findall('.//p:pic',ns))
            if picture_count:raise ValueError('Relation components must not be rasterized')
            native_shapes=len(tree.findall('.//p:sp',ns))+len(tree.findall('.//p:cxnSp',ns))
            expected_charts=[n for n in page['elements'] if n['type']=='chart'];actual_charts=tree.findall('.//c:chart',ns)
            if native_shapes+len(actual_charts)!=len(page['elements']) or len(actual_charts)!=len(expected_charts):raise ValueError('Native object count changed')
            if actual_charts:
                import posixpath
                rels=ET.fromstring(archive.read(f'ppt/slides/_rels/slide{index}.xml.rels'))
                for chart,expected in zip(actual_charts,expected_charts):
                    rid=chart.attrib['{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'];target=next(e.attrib['Target'] for e in rels if e.attrib['Id']==rid)
                    chart_path=posixpath.normpath(target if target.startswith('ppt/') else posixpath.join('ppt/slides',target)).lstrip('/')
                    ct=ET.fromstring(archive.read(chart_path));labels=[e.text for e in ct.findall('.//c:cat//c:pt/c:v',ns)];values=[float(e.text) for e in ct.findall('.//c:val//c:pt/c:v',ns)]
                    if labels!=expected['labels'] or values!=expected['values']:raise ValueError('Native chart data changed')
                    formats=ct.findall('.//c:dLbls/c:numFmt',ns)
                    if not formats or any(n.attrib.get('formatCode')!='General' for n in formats):
                        raise ValueError('Native chart label format could round the original decimals')
                    if not any(n.attrib.get('val')=='1' for n in ct.findall('.//c:dLbls/c:showVal',ns)):
                        raise ValueError('Native chart must show actual value labels')
                    maximum=ct.find('.//c:valAx/c:scaling/c:max',ns);step=ct.find('.//c:valAx/c:majorUnit',ns)
                    if maximum is None or step is None or float(maximum.attrib['val'])!=expected['axis_max'] or float(step.attrib['val'])!=expected['axis_step']:
                        raise ValueError('Native chart axis differs from shared scale')
                    import io
                    from openpyxl import load_workbook
                    chartrels=ET.fromstring(archive.read(posixpath.dirname(chart_path)+'/_rels/'+posixpath.basename(chart_path)+'.rels'))
                    embedded=next(e.attrib['Target'] for e in chartrels if e.attrib['Type'].endswith('/package'))
                    workbook_path=posixpath.normpath(posixpath.join(posixpath.dirname(chart_path),embedded)).lstrip('/')
                    workbook=load_workbook(io.BytesIO(archive.read(workbook_path)),read_only=True,data_only=True)
                    try:
                        rows=list(workbook.active.values)[1:]
                        if [r[0] for r in rows]!=expected['labels'] or [r[1] for r in rows]!=expected['values']:raise ValueError('Embedded chart workbook differs from scene')
                    finally:workbook.close()
            pages.append({'id':page['id'],'native_objects':native_shapes+len(actual_charts),'native_charts':len(actual_charts),'text_boxes':sum(n['type']=='text' for n in page['elements']),'pictures':picture_count,'semantic_edges':len(page['edges'])})
    return pages


def output_root(path):
    target=Path(path).resolve()
    if not any(target!=base and target.is_relative_to(base) for base in (ROOT/'projects',ROOT/'tests/e2e/output')):
        raise ValueError('Use a new subdirectory inside projects or tests/e2e/output')
    if target.exists():raise FileExistsError('Keep prior outputs; choose a new directory')
    return target


def showcase(output,deck_palette=None,batch='all'):
    started=time.monotonic();target=output_root(output);stage='validate_components'
    theme=json.loads((CONFIG/'theme.json').read_text(encoding='utf-8'));palette=resolve(theme['colors'],deck=deck_palette)
    specs=registry(batch)
    pages=[component(c['id'],c['example'],v,palette['css_variables']) for c in specs for v in c['variants']]
    scene={'version':1,'title':'Modular UI 可编辑组件 / '+batch,'width':1280,'height':720,'palette':palette,'slides':pages,'purpose':'internal_showcase_not_formal_approved_delivery'}
    target.mkdir(parents=True,exist_ok=False)
    try:
        stage='write_shared_scene';scene_path=target/'scene.json';scene_path.write_text(json.dumps(scene,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (target/'preview.html').write_text(render(scene),encoding='utf-8')
        stage='native_pptx'
        sys.path.insert(0,str(ROOT/'scripts'));from doctor import inspect_environment
        environment=inspect_environment();package=environment['node']['packages']['pptxgenjs']
        if not package.get('available'):raise RuntimeError('Existing PptxGenJS not available; no automatic installation')
        command=[environment['node']['executable'],str(Path(__file__).with_name('native.cjs')),package['path'],str(scene_path),str(target/'components.pptx')]
        result=subprocess.run(command,capture_output=True,timeout=60)
        (target/'native.log').write_bytes(result.stdout+result.stderr)
        if result.returncode:raise RuntimeError('Native renderer failed; see native.log')
        stage='native_readback';objects=inspect_pptx(target/'components.pptx',scene)
        hashes={n:hashlib.sha256((target/n).read_bytes()).hexdigest() for n in ['scene.json','preview.html','components.pptx']}
        report={'stage':'component_showcase','timestamp':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'status':'built_structurally_checked_not_host_or_visually_approved','components':len(specs),'batch':batch,'pages':len(pages),'duration_seconds':round(time.monotonic()-started,3),'files':hashes,'native_objects':objects,'powerpoint':'not_run','visual':'not_run','formal_delivery':'not_approved','palette':palette}
        receipt=target/'build.json';receipt.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        if json.loads(receipt.read_text(encoding='utf-8'))!=report:raise RuntimeError('Receipt read-back mismatch')
        return report
    except Exception as error:
        (target/'failure.json').write_text(json.dumps({'stage':stage,'status':'failed','error_type':type(error).__name__,'error':str(error),'duration_seconds':round(time.monotonic()-started,3)},ensure_ascii=False,indent=2),encoding='utf-8')
        raise


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',type=Path,required=True);parser.add_argument('--deck-palette',type=Path);parser.add_argument('--batch',default='all');args=parser.parse_args()
    try:
        report=showcase(args.output_dir,json.loads(args.deck_palette.read_text(encoding='utf-8')) if args.deck_palette else None,args.batch)
        print(json.dumps({'stage':report['stage'],'status':report['status'],'components':report['components'],'pages':report['pages'],'output':str(args.output_dir)},ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'stage':'component_showcase','status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));raise SystemExit(1)
