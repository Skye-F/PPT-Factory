"""Measure real text bounds and fit only explicitly approved native objects."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
from zipfile import ZipFile

from lxml import etree
from jsonschema import validate

ROOT = Path(__file__).resolve().parents[2]

def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

editor=load_module('native_editor',ROOT/'scripts/adapters/native-edit/run.py')
localizer=load_module('localizer',ROOT/'scripts/localization/run.py')
inspector=editor.inspector
NS=editor.NS


def measurements(report,pages):
    result=[]
    for slide in report['slides']:
        part=pages[slide['slide']-1]['part']
        for item in slide.get('measurements',[]):
            result.append({**item,'id':part+'#'+item['object_path'],'page':slide['slide']})
    return result


def text_node(parts,identity):
    part,path=identity.split('#',1)
    tree=editor.xml(parts[part])
    if '/cell:' in path:
        path,cell=path.split('/cell:')
        row,column=map(int,cell.split(':'))
        node=editor.locate(tree,path).findall('.//a:tbl/a:tr',NS)[row].findall('a:tc',NS)[column]
    else:
        node=editor.locate(tree,path)
    return part,tree,node


def compare_page(output,source_dir,final_dir,pages,status):
    data={'status':status,'pages':[]}
    for index in range(1,len(pages)+1):
        before=next(source_dir.glob(f'*{index}.PNG'))
        after=next(final_dir.glob(f'*{index}.PNG'))
        data['pages'].append({'page':index,'before':os.path.relpath(before,output).replace('\\','/'),
                              'after':os.path.relpath(after,output).replace('\\','/')})
    template=(ROOT/'web/compare/index.html').read_text(encoding='utf-8')
    (output/'compare.html').write_text(template.replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')),encoding='utf-8')


def fit(source,policy_path,output,reference=None):
    source=Path(source).resolve()
    output=inspector.output_path(output)
    policy=json.loads(Path(policy_path).read_text(encoding='utf-8'))
    validate(policy,json.loads((ROOT/'schemas/fit-policy.schema.json').read_text(encoding='utf-8')))
    before=inspector.sha(source)
    if policy.get('confirmed') is not True or policy.get('source_sha256')!=before:
        raise ValueError('Confirm fitting limits for the exact source')
    limit=policy.get('max_rounds',3)
    if type(limit) is not int or not 1<=limit<=5:
        raise ValueError('Fit round limit must be 1 to 5')
    rules=policy.get('objects',{})
    if not isinstance(rules,dict):
        raise ValueError('Provide object-specific fitting approvals')
    for rule in rules.values():
        if not isinstance(rule,dict) or type(rule.get('min_size')) not in (int,float) or not 8<=rule['min_size']<=72:
            raise ValueError('Each approved object requires a minimum font size')
    if reference and policy.get('reference_sha256')!=inspector.sha(reference):
        raise ValueError('Confirm exact original-language reference')
    inspection=inspector.inspect(source)
    if reference and len(inspector.inspect(reference)['pages'])!=len(inspection['pages']):
        raise ValueError('Reference page count differs')
    allowed=set()
    for page in inspection['pages']:
        for node in inspector.flatten(page['objects']):
            if node['type']=='text':allowed.add(node['id'])
            elif node['type']=='table':
                allowed.update(node['id']+f'/cell:{r}:{c}' for r,row in enumerate(node['cells']) for c in range(len(row)))
    if set(rules)-allowed:
        raise ValueError('Fitting approval contains unknown or unsupported object IDs')
    if output.exists():
        raise FileExistsError('Choose a new fitting directory')
    output.mkdir(parents=True)
    current=source
    history=[]
    status='needs_review'
    for round_id in range(limit+1):
        folder=output/f'round-{round_id}'
        code,report=inspector.run_worker(current,folder)
        if code or report.get('status')!='passed':
            raise RuntimeError('PowerPoint measurement failed: '+json.dumps(report,ensure_ascii=False))
        items=measurements(report,inspection['pages'])
        issues=[item for item in items if item['overflow']]
        history.append({'round':round_id,'source_sha256':inspector.sha(current),'issues':issues,'measurements':items})
        inspector.write_json(output/'history.json',history)
        if not issues:
            status='ready'
            break
        if round_id==limit:
            break
        with ZipFile(current) as archive:
            infos=archive.infolist()
            parts={item.filename:archive.read(item) for item in infos}
        modified=False
        for item in issues:
            rule=rules.get(item['id'])
            if not rule:
                continue
            part,tree,node=text_node(parts,item['id'])
            rewrite=rule.get('rewrite') if round_id==0 else None
            if rewrite is not None:
                old=''.join(n.text or '' for n in node.findall('.//a:t',NS))
                if localizer.numeric_tokens(old)!=localizer.numeric_tokens(rewrite):
                    raise ValueError('Approved rewrite changes numeric facts')
                localizer.verify_quarters(old,rewrite)
                for literal in rule.get('protected_literals',[]):
                    if literal in old and literal not in rewrite:
                        raise ValueError('Approved rewrite omits a protected literal')
                editor.set_text(node,old,rewrite)
                modified=True
            else:
                body_properties=node.find('.//a:bodyPr',NS)
                if (rule.get('allow_wrap',True) and body_properties is not None
                        and body_properties.get('wrap')!='square'
                        and item['bound_width']>item['available_width']+1):
                    body_properties.set('wrap','square')
                    parts[part]=etree.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)
                    modified=True
                    continue
                size=item['font_size']
                if size<=0 or size<=rule['min_size']:
                    continue
                ratio=min(item['available_height']/max(item['bound_height'],1),item['available_width']/max(item['bound_width'],1))
                target=max(rule['min_size'],min(size-1,math.floor(size*ratio*.95)))
                if target>=size:
                    continue
                for run in node.findall('.//a:r',NS):
                    properties=run.find('a:rPr',NS)
                    if properties is None:
                        properties=etree.Element('{'+NS['a']+'}rPr')
                        run.insert(0,properties)
                    properties.set('sz',str(int(target*100)))
                    if rule.get('fontFace'):
                        for tag in ('latin','ea','cs'):
                            font=properties.find('a:'+tag,NS)
                            if font is None:font=etree.SubElement(properties,'{'+NS['a']+'}'+tag)
                            font.set('typeface',rule['fontFace'])
                modified=True
            parts[part]=etree.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)
        if not modified:
            break
        candidate=output/f'revision-{round_id+1}.pptx'
        with ZipFile(candidate,'w') as archive:
            for info in infos:archive.writestr(info,parts[info.filename])
        current=candidate
    if inspector.sha(source)!=before:
        raise ValueError('Original source changed')
    reference_dir = output/'round-0'
    if reference:
        if policy.get('reference_sha256')!=inspector.sha(reference):
            raise ValueError('Confirm exact original-language reference')
        if len(inspector.inspect(reference)['pages'])!=len(inspection['pages']):
            raise ValueError('Reference page count differs')
        reference_dir = output/'reference'
        code, reference_report = inspector.run_worker(reference,reference_dir)
        if code or reference_report.get('status')!='passed':
            raise RuntimeError('Original-language reference render failed')
    compare_page(output,reference_dir,folder,inspection['pages'],status)
    if status=='ready':
        os.link(current,output/'fitted.pptx')
    result={'status':status,'rounds':len(history)-1,'source_sha256':before,
            'output':str(output/'fitted.pptx') if status=='ready' else None,'unresolved':history[-1]['issues']}
    inspector.write_json(output/'result.json',result)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['source','policy','output']:parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--reference',type=Path)
    args=parser.parse_args()
    try:
        result=fit(args.source,args.policy,args.output,args.reference)
        print(json.dumps(result,ensure_ascii=False))
        raise SystemExit(0 if result['status']=='ready' else 2)
    except Exception as error:
        print(json.dumps({'status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False))
        raise SystemExit(1)
