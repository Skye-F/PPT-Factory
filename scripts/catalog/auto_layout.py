"""Choose compatible native/HTML component layouts before content confirmation.

This is a deterministic planner over structured content, not a language model.
It never invents data, changes an existing deck, or records an approval.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from modular_ui.showcase import registry

HINTS={
 'process-loop':['流程','闭环','步骤流','process','workflow'],
 'radial-relation':['中心关系','辐射','hub'],
 'file-hierarchy':['文件树','层级','hierarchy','directory'],
 'step-ladder':['阶梯','递进','成熟度','ladder'],
 'org-chart':['组织架构','汇报关系','organisation','organization'],
 'data-chart':['趋势','统计','序列','trend','series'],
 'kpi-dashboard':['kpi','指标','仪表盘','dashboard'],
 'matrix-quadrants':['四象限','矩阵','quadrant','matrix'],
 'funnel':['漏斗','转化','funnel','conversion'],
 'heatmap':['热力','heatmap'],
 'ranking-score':['排名','评分','rank','score'],
 'timeline':['时间轴','历程','timeline','milestone'],
 'gantt':['甘特','排期','gantt','schedule'],
 'strategic-roadmap':['路线图','roadmap'],
 'pyramid':['金字塔','pyramid'],
 'interface-annotation':['操作标注','界面','annotation','interface'],
 'zoom-detail':['局部放大','细节','zoom','detail'],
 'before-after':['前后','成果对比','before','after'],
 'full-result':['全幅','成果展示','海报','showcase','poster'],
 'prompt-panel':['提示词','prompt'],
 'ai-conversation':['对话','conversation','dialogue'],
 'video':['视频','video'],
 'comparison-table':['对照表','对比表','table'],
 'concept-card':['概念','要点','concept']}

def plan(deck, *, output='both', mode='create'):
    if output not in {'pptx','html','both'}:raise ValueError('Unsupported output format')
    if mode!='create':
        return {'deck':copy.deepcopy(deck),'decisions':[],'status':'preserve_existing_layout','approval':False}
    if not isinstance(deck,dict) or not isinstance(deck.get('slides'),list) or not deck['slides']:
        raise ValueError('Provide structured slide content; missing facts must not be invented')
    specs=registry();policy=json.loads((ROOT/'design-systems/modular-ui/layouts.json').read_text(encoding='utf-8'))['entries']
    by_id={s['id']:s for s in specs};by_component={p['component']:p for p in policy}
    result=copy.deepcopy(deck);decisions=[]
    for slide in result['slides']:
        if not isinstance(slide,dict) or not isinstance(slide.get('data'),dict):raise ValueError('Provide page data before layout planning')
        explicit=slide.get('component');logic=slide.get('logic');page_type=slide.get('page_type')
        allowed=[s for s in specs if (not explicit or s['id']==explicit)
                 and (not logic or by_component[s['id']]['logic']==logic)
                 and (not page_type or page_type in by_component[s['id']]['page_types'])
                 and Draft202012Validator(s['schema']).is_valid(slide['data'])]
        if not allowed:raise ValueError('No compatible layout for '+str(slide.get('id'))+'; repair the content/schema or explicit override, never drop confirmed fields')
        title=str(slide.get('title','')).lower()
        scores={s['id']:sum(1 for hint in HINTS.get(s['id'],[]) if hint in title) for s in allowed}
        # Stable registry order is the tie-breaker; only schema-compatible candidates participate.
        selected=max(allowed,key=lambda s:scores[s['id']]);entry=by_component[selected['id']]
        if 'variant' in slide and slide['variant'] not in selected['variants']:raise ValueError('Explicit variant conflicts with selected component')
        slide['component']=selected['id'];slide['logic']=entry['logic'];slide['page_type']=page_type or entry['page_types'][0]
        decisions.append({'slide_id':slide.get('id'),'component':selected['id'],'logic':entry['logic'],
            'reason':'explicit compatible override' if explicit or logic else 'schema-compatible content relation and title hints' if scores[selected['id']] else 'schema-compatible stable default',
            'compatible_candidates':[s['id'] for s in allowed],'output':output,'manual_component_selection_required':False})
    return {'deck':result,'decisions':decisions,'status':'draft_layout_plan','approval':False,
            'limitations':['Structured-content rule matching; the Agent interprets prose before this step','Template palette and original content/visual/preview confirmations still apply','Missing media, data and unsupported semantics must be resolved, not synthesized']}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--input',required=True,type=Path);parser.add_argument('--output',required=True,type=Path);parser.add_argument('--format',choices=['pptx','html','both'],default='both');parser.add_argument('--mode',default='create');args=parser.parse_args()
    target=args.output.resolve()
    if not any(target!=r and target.is_relative_to(r) for r in [ROOT/'projects',ROOT/'tests/e2e/output']):raise ValueError('Write plans only to a private task')
    if target.exists():raise FileExistsError('Preserve previous plan; choose a new output')
    payload=json.loads(args.input.read_text(encoding='utf-8'));result=plan(payload.get('deck',payload),output=args.format,mode=args.mode)
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    assert json.loads(target.read_text(encoding='utf-8'))==result
    print(json.dumps({'status':result['status'],'pages':len(result['decisions']),'approval':False}))
