"""Read back native structure and the matching real PowerPoint evidence; visual review is separate."""
import importlib.util
import json
import math
from pathlib import Path
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from modular_ui.showcase import inspect_pptx,ROOT,output_root
sys.path.insert(0,str(ROOT/'scripts/adapters'))
from approved import digest,write_json


def validate_host_pages(scene,host,candidate):
    pages=host.get('slides');count=len(scene['slides'])
    if not isinstance(pages,list) or len(pages)!=count or [p.get('slide') for p in pages]!=list(range(1,count+1)):
        raise ValueError('Actual PowerPoint pages must cover every page exactly once in order')
    ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
    normalize=lambda s:str(s).replace('\r\n','\n').replace('\r','\n')
    with zipfile.ZipFile(candidate) as archive:
        for index,(expected,actual) in enumerate(zip(scene['slides'],pages),1):
            tree=ET.fromstring(archive.read(f'ppt/slides/slide{index}.xml'))
            identities={p.attrib['name']:p.attrib['id'] for p in tree.findall('.//p:cNvPr',ns)};required={}
            for node in expected['elements']:
                if node['type']=='text' and node['value'].strip():required[identities[node['id']]]=normalize(node['value'])
                elif node['type']=='table':
                    for row,values in enumerate([node['headers'],*node['rows']]):
                        for column,value in enumerate(values):
                            if value.strip():required[identities[node['id']]+f'/cell:{row}:{column}']=normalize(value)
            measurements=actual.get('measurements')
            if not isinstance(measurements,list) or len(measurements)!=len(required) or {m.get('object_path') for m in measurements}!=set(required):
                raise ValueError('Actual text measurements must cover every native text object and table cell')
            for m in measurements:
                if normalize(m.get('text'))!=required[m['object_path']] or type(m.get('overflow')) is not bool:raise ValueError('Actual text measurement content differs')
                for key in ('font_size','bound_width','bound_height','available_width','available_height'):
                    value=m.get(key)
                    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:raise ValueError('Incomplete actual text measurement geometry')
                if m['overflow'] or m['bound_width']>m['available_width']+1 or m['bound_height']>m['available_height']+1:raise ValueError('Actual PowerPoint text overflow')
            if actual.get('shapes')!=len(expected['elements']):raise ValueError('Actual native shape count differs')
            charts=[n for n in expected['elements'] if n['type']=='chart'];tables=[n for n in expected['elements'] if n['type']=='table']
            if actual.get('chart_values')!=[v for n in charts for v in n['values']] or actual.get('table_cells')!=[v for n in tables for row in [n['headers'],*n['rows']] for v in row]:raise ValueError('Actual native chart values or table cells differ')


def inspect(scene_path,candidate,render_report,output):
    inputs=[Path(p).resolve() for p in (scene_path,candidate,render_report)]
    if not all(p.is_file() and p.is_relative_to(ROOT) for p in inputs):raise ValueError('QA inputs must be explicit files in this project')
    scene_path,candidate,render_report=inputs;scene=json.loads(scene_path.read_text(encoding='utf-8'));host=json.loads(render_report.read_text(encoding='utf-8-sig'));sha=digest(candidate)
    if host.get('status')!='passed' or host.get('source_sha256','').lower()!=sha:raise ValueError('PowerPoint evidence does not belong to this exact candidate')
    if host.get('slide_count')!=len(scene['slides']) or host.get('png_count')!=len(scene['slides']):raise ValueError('Native/rendered page counts differ')
    images=list(render_report.parent.glob('*.PNG'))
    if len(images)!=len(scene['slides']):raise ValueError('Missing actual rendered images')
    validate_host_pages(scene,host,candidate)
    over=[(page['slide'],m['object_path']) for page in host['slides'] for m in page['measurements'] if m['overflow']]
    if over:raise ValueError('Actual PowerPoint text overflow: '+str(over))
    objects=inspect_pptx(candidate,scene);field_checks=[]
    for expected,actual in zip(scene['slides'],host['slides']):
        notes='\n'.join(actual['notes']).replace('\r\n','\n').replace('\r','\n')
        if expected['notes'] not in notes or any(s not in notes for s in expected['sources']):raise ValueError('Actual speaker notes or sources changed')
        semantic=notes.split('\n语义数据：',1)[1].split('\n边：',1)[0]
        if json.loads(semantic)!=expected['semantic_data']:raise ValueError('Actual semantic notes differ from source content')
        if expected.get('confirmed_brand') and expected['confirmed_brand'] not in actual['texts']:raise ValueError('Confirmed brand omitted from actual page')
        if expected.get('display_title') and expected['display_title'] not in actual['texts']:raise ValueError('Confirmed title omitted from actual page')
        field_checks.append({'page':actual['slide'],'brand_title_notes_sources_semantics':'passed'})
    module_spec=importlib.util.spec_from_file_location('pptfactory_qa_native_inspector',ROOT/'scripts/native/inspect.py');native=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(native);inventory=native.inspect(candidate)
    missing=[f for f in inventory['fonts'] if f['status']=='not_found_in_registry']
    if missing:raise ValueError('Requested fonts unavailable: '+str(missing))
    external=[]
    with zipfile.ZipFile(candidate) as archive:
        for name in archive.namelist():
            if name.endswith('.rels'):
                external += [{'part':name,'type':r.attrib.get('Type')} for r in ET.fromstring(archive.read(name)) if r.attrib.get('TargetMode')=='External']
    if external:raise ValueError('Unexpected external relationships in this offline component deck')
    target=output_root(output);target.mkdir(parents=True,exist_ok=False)
    report={'stage':'modular-delivery-qa','status':'automated_verified_visual_separate','candidate_sha256':sha,'scene_sha256':digest(scene_path),'render_report_sha256':digest(render_report),'pages':len(scene['slides']),
            'measurements':sum(len(p['measurements']) for p in host['slides']),'overflow':0,'native_objects':objects,'fonts':inventory['fonts'],'field_checks':field_checks,'external_relationships':external,
            'native_media':{'pictures_including_video':sum(p['pictures'] for p in objects),'video_objects':sum(p['videos'] for p in objects),'native_charts':sum(p['native_charts'] for p in objects),'native_tables':sum(p['native_tables'] for p in objects)},
            'not_claimed':['visual approval','video playback by this check','WorkBuddy or receiver acceptance','editable internals of screenshot/photo pixels']}
    write_json(target/'report.json',report);return report


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('scene','candidate','render-report','output-dir'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    try:
        report=inspect(args.scene,args.candidate,args.render_report,args.output_dir);print(json.dumps({'stage':report['stage'],'status':report['status'],'pages':report['pages'],'candidate_sha256':report['candidate_sha256']}))
    except Exception as error:print(json.dumps({'stage':'modular-delivery-qa','status':'failed','error_type':type(error).__name__,'error':str(error)}));raise SystemExit(1)
