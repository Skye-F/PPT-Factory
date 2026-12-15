"""Local visual options and user-directed design revisions, using existing task receipts."""
import argparse
import copy
import html
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from modular_ui.deck import compose,design_seed,STYLE_ID
from modular_ui.showcase import registry,ROOT,CONFIG
from modular_ui.html_scene import render
from modular_ui.palette import resolve
from modular_ui.template import palette_from_template
from modular_ui.run import task_scope
sys.path.insert(0,str(ROOT/'scripts/workflow'));sys.path.insert(0,str(ROOT/'scripts/adapters'))
from state import TaskStore,new_state,StateConflict,fingerprint
from approved import output_entry,write_json,validate_run_id

EXAMPLE_PALETTES=[
    ('light','明亮简洁',{'ink':'#243343','knowledge':'#4F6F93','execution':'#3C6E5E','notice':'#9A6700','surface':'#F1F3F5','paper':'#FFFFFF'}),
    ('dark','深色聚焦',{'ink':'#F4F7FA','knowledge':'#68B5EF','execution':'#70CFB6','notice':'#F3BE65','surface':'#172635','paper':'#102030'}),
    ('warm','暖色阅读',{'ink':'#422D29','knowledge':'#7B5364','execution':'#436A55','notice':'#8F5B19','surface':'#F4EBE4','paper':'#FFFAF5'})]


def sample_deck():
    examples={c['id']:c for c in registry()};pages=[]
    for index,(kind,page_type,logic) in enumerate([('concept-card','knowledge','concepts'),('interface-annotation','software','annotate'),('data-chart','data','series')],1):
        pages.append({'id':'sample-'+str(index),'title':examples[kind]['name'],'page_type':page_type,'logic':logic,'data':copy.deepcopy(examples[kind]['example']),
                      'notes':'公开视觉方向样例，不代表用户批准或实际业务成果。','sources':['PPT-Factory原创公开结构和真实本系统截图']})
    return {'title':'视觉方向样张','brand':'PPT-Factory · 公开视觉样张','slides':pages}


def style_cases(state,payload):
    if not isinstance(payload,dict) or set(payload)-{'palette','template'} or len(payload)>1:raise ValueError('Choose a reviewed deck palette or pinned template, not both')
    existing=state['confirmations'].get('design',{}).get('data',{}).get('spec',{})
    template=payload.get('template') if payload else existing.get('template')
    mapping=payload.get('palette') if payload else existing.get('palette');origin='explicit_palette' if 'palette' in payload else 'confirmed_deck_palette'
    if mapping and set(mapping)=={'bg','ink','accent'}:
        mapping={'ink':'#'+mapping['ink'],'paper':'#'+mapping['bg'],'surface':'#'+mapping['bg'],'knowledge':'#'+mapping['accent'],'execution':'#'+mapping['accent'],'notice':'#'+mapping['accent']};origin='confirmed_legacy_palette_role_mapping_not_master_copy'
    if template:
        template_colours,evidence=palette_from_template(template);origin='pinned_template_colours_only'
        if not payload:
            fallback=json.loads((CONFIG/'theme.json').read_text(encoding='utf-8'))['colors']
            mapping=resolve(fallback,template=template_colours,deck=mapping,override=existing.get('override'))['colors'];origin='confirmed_template_and_deck_priority'
        else:mapping=template_colours
    elif not payload and existing.get('override'):
        fallback=json.loads((CONFIG/'theme.json').read_text(encoding='utf-8'))['colors']
        mapping=resolve(fallback,deck=mapping,override=existing['override'])['colors'];origin='confirmed_deck_with_override'
    if mapping:return [('existing','延续已知配色',mapping,origin)]
    return [(key,title,palette,'unbranded_example_not_fixed_brand') for key,title,palette in EXAMPLE_PALETTES]


def styles(store,state,run_id,payload=None):
    validate_run_id(run_id);directory=task_scope(store,state)
    if state['mode']!='create' or state['status']=='complete':raise ValueError('Use a new/active new-deck task for visual options; preserve completed delivery')
    cases=style_cases(state,payload or {});deck=sample_deck();seed,_=design_seed(deck);input_hash=fingerprint({'purpose':'visual_options_only','deck':deck,'seed':seed,'cases':cases})
    previous=state['runs'].get(run_id)
    if previous and previous['status']=='passed':
        if previous['capability']!='modular-ui:style-options' or previous['input_hash']!=input_hash:raise StateConflict('Run ID belongs to different visual options')
        store.verify_outputs(directory,previous['outputs']);index=next(p for p in previous['outputs'] if p['path'].endswith('/index.html'));return {'stage':'style-options','status':'passed','reused':True,'index':index,'confirmation':'not_granted'}
    receipt={'run_id':run_id,'capability':'modular-ui:style-options','input_hash':input_hash,'status':'running','outputs':[]};state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
    job=directory/'preview'/(run_id+'-'+uuid4().hex[:8]);stage='build_options'
    try:
        if not job.resolve().is_relative_to(directory/'preview'):raise ValueError('Visual option output escaped preview')
        job.mkdir(parents=True,exist_ok=False);paths=[];options=[];fallback=json.loads((CONFIG/'theme.json').read_text(encoding='utf-8'))['colors']
        for key,title,mapping,origin in cases:
            palette=resolve(fallback,deck=mapping);sample=new_state('visual-sample','公开视觉方向样例');sample['selection']={'resource_id':STYLE_ID,'fingerprint':seed['library_fingerprint']};spec={**seed,'palette':palette['colors']};sample['confirmations']={'content':{'data':{'deck':deck}},'design':{'data':{'spec':spec}}}
            scene=compose(sample);scene['purpose']='public_visual_option_not_user_approval';target=job/key;target.mkdir();write_json(target/'scene.json',scene);(target/'preview.html').write_text(render(scene,exploration=True),encoding='utf-8');paths +=[target/'scene.json',target/'preview.html'];options.append({'id':key,'title':title,'preview':key+'/preview.html','palette':palette['colors'],'origin':origin})
        stage='existing_gallery';gallery=job/'all-styles.html';result=subprocess.run([sys.executable,str(ROOT/'scripts/catalog/build_gallery.py'),'--output',str(gallery)],capture_output=True,timeout=60);(job/'gallery.log').write_bytes(result.stdout+result.stderr)
        if result.returncode:raise RuntimeError('Existing gallery could not build; see gallery.log')
        cards=''.join('<li><a href="'+html.escape(o['preview'],quote=True)+'">'+html.escape(o['title'])+'：查看三页样张</a><p>配色来源：'+('当前模板或已知整稿' if o['origin']!='unbranded_example_not_fixed_brand' else '无品牌时的示意，可随模板调色')+'</p></li>' for o in options)
        page='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>选择视觉方向</title><style>body{margin:auto;padding:24px;max-width:960px;font:18px/1.7 "Microsoft YaHei",Arial;color:#203B54;background:#F7F9FB}a{color:#225783}li{margin:24px 0}h1{font-size:clamp(24px,4vw,32px);line-height:1.3;text-wrap:balance}p{margin:8px 0}</style><h1>先看视觉方向，再决定</h1><p>以下是公开样例。配色跟随你的模板或整稿，组件和排版根据内容选择；不会把所有页面套成卡片。浏览样张不代表确认实际文稿。</p><ul>'+cards+'</ul><a href="all-styles.html">浏览全部已安装设计资源</a><p>完整资源库中，“配色示意”与实际版式预览分别标明；不把来源说明当成整套成品。</p></html>'
        (job/'index.html').write_text(page,encoding='utf-8');paths +=[gallery,job/'gallery.log',job/'index.html'];write_json(job/'options.json',{'purpose':'public_visual_options_not_user_approval','options':options,'gallery':'all-styles.html'});paths.append(job/'options.json');receipt.update(status='passed',outputs=[output_entry(directory,p) for p in paths]);state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
        return {'stage':'style-options','status':'passed','task':state,'index':output_entry(directory,job/'index.html'),'options':options,'confirmation':'not_granted'}
    except Exception as error:
        receipt.update(status='failed',outputs=[],error=stage+': '+type(error).__name__+': '+str(error))
        if job.is_dir():write_json(job/'failure.json',{'stage':stage,'status':'failed','error':receipt['error']})
        try:store.mutate(state['task_id'],state['revision'],'record-run',receipt)
        except StateConflict:pass
        raise


def revise(store,state,payload):
    task_scope(store,state)
    if not isinstance(payload,dict) or set(payload)!={'change','evidence'} or not isinstance(payload['evidence'],str) or not payload['evidence'].strip():raise ValueError('A user-directed change and its actual instruction evidence are required')
    current=compose(state);change=payload['change']
    if not isinstance(change,dict) or change.get('kind') not in ('palette','layout','chart'):raise ValueError('Choose a layout, palette or chart revision')
    spec=copy.deepcopy(state['confirmations']['design']['data']['spec']);before=copy.deepcopy(spec)
    if change['kind']=='palette':
        if set(change)!={'kind','roles'} or not isinstance(change['roles'],dict) or not change['roles']:raise ValueError('Palette change needs explicit semantic colour roles')
        spec['override']={**spec.get('override',{}),**change['roles']}
    else:
        target=change.get('slide_id');ids=[d['source_slide_id'] for d in current['decisions']]
        if target not in ids:raise ValueError('Revision must target an existing source page')
        if change['kind']=='chart':
            if set(change)!={'kind','slide_id','chart_type'} or change['chart_type'] not in ('bar','line') or next(d for d in current['decisions'] if d['source_slide_id']==target)['component']!='data-chart':raise ValueError('Chart revision applies to an existing native series chart')
            override={'variant':change['chart_type']}
        else:
            if set(change)-{'kind','slide_id','component','variant'} or not ({'component','variant'}&set(change)):raise ValueError('Layout revision needs an explicit component or variant')
            override={k:change[k] for k in ('component','variant') if k in change}
        spec.setdefault('layouts',{}).setdefault(target,{}).update(override)
    proposed=copy.deepcopy(state);proposed['confirmations']['design']['data']['spec']=spec;compose(proposed) # Validate before any state write.
    changed=spec!=before;result=store.mutate(state['task_id'],state['revision'],'confirm',{'section':'design','data':{'spec':spec},'evidence':payload['evidence']})
    return {'stage':'design-revision','status':'passed','task':result,'changed':changed,'preview_invalidated':changed and 'preview' not in result['confirmations'],'next_action':'prepare a new actual preview before final delivery' if changed else 'same design; existing confirmation remains applicable'}


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['styles','revise']);parser.add_argument('--workspace',type=Path,default=ROOT/'projects');parser.add_argument('--task-id',required=True);parser.add_argument('--expected-revision',type=int,required=True);parser.add_argument('--run-id');parser.add_argument('--payload',type=Path);args=parser.parse_args()
    try:
        store=TaskStore(args.workspace);state=store.read(args.task_id)
        if state['revision']!=args.expected_revision:raise StateConflict('Revision changed; resume before retrying')
        payload=json.loads(args.payload.read_text(encoding='utf-8')) if args.payload else {}
        if args.action=='styles' and not args.run_id:raise ValueError('Visual options need a run ID')
        result=styles(store,state,args.run_id,payload) if args.action=='styles' else revise(store,state,payload);print(json.dumps(result,ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'stage':args.action,'status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));raise SystemExit(1)
