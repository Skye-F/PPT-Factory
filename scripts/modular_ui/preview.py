"""M1 opt-in foundation preview. No change to existing engines or task defaults."""
import argparse
import hashlib
import html
import json
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from modular_ui.palette import resolve

ROOT=Path(__file__).resolve().parents[2]
CONFIG=ROOT/'design-systems/modular-ui'


def esc(value):
    if not isinstance(value,str) or len(value)>2000:raise ValueError('Use bounded plain text')
    return html.escape(value,quote=True)


def component(kind,data,variant=None):
    registry=json.loads((CONFIG/'foundation.json').read_text(encoding='utf-8'))
    spec=next((c for c in registry['components'] if c['id']==kind),None)
    if not spec:raise ValueError('Unknown component')
    variant=variant or spec['variants'][0]
    if variant not in spec['variants']:raise ValueError('Unknown variant')
    if kind=='concept':
        items=data['items']
        if not 1<=len(items)<=6:raise ValueError('Use 1–6 concepts')
        value='<div class="concept-grid '+variant+'">'+''.join('<article><b class="number">'+f'{i+1:02}'+'</b><h3>'+esc(v['title'])+'</h3><p>'+esc(v['body'])+'</p></article>' for i,v in enumerate(items))+'</div>'
    elif kind=='process':
        steps=data['steps']
        if not 2<=len(steps)<=6:raise ValueError('Use 2–6 steps')
        columns=' 64px '.join(['1fr']*len(steps))
        value='<div class="process" style="display:grid;grid-template-columns:'+columns+'">'+''.join('<div class="step"><span>'+f'{i+1:02}'+'</span><h3>'+esc(v)+'</h3></div>'+('<b class="arrow" style="margin:0;text-align:center" aria-label="下一步">→</b>' if i<len(steps)-1 else '') for i,v in enumerate(steps))+'</div>'
        if variant=='closed' or data.get('closed'):
            half=(1152-(len(steps)-1)*64)/len(steps)/2
            value+='<svg class="feedback" aria-label="从核验返回输入调整" viewBox="0 0 1152 128" style="display:block;width:100%;height:128px"><defs><marker id="feedback-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="var(--execution-stroke)"/></marker></defs><path d="M '+str(1152-half)+' 0 V 94 H '+str(half)+' V 0" fill="none" stroke="var(--execution-stroke)" stroke-width="3" marker-end="url(#feedback-arrow)"/><text x="576" y="72" text-anchor="middle" fill="var(--execution-text)" font-size="24">根据核验结果调整输入</text></svg>'
    elif kind=='hierarchy':
        children=data['children']
        if not 1<=len(children)<=6:raise ValueError('Use 1–6 children')
        value='<div class="hierarchy '+variant+'"><h3>'+esc(data['root'])+'</h3><div>'+''.join('<p>'+esc(v)+'</p>' for v in children)+'</div></div>'
    elif kind=='bar_chart':
        labels,values=data['labels'],data['values']
        if not 1<=len(labels)<=6 or len(labels)!=len(values) or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in values):raise ValueError('Provide equal labels and finite nonnegative data')
        pairs=list(zip(labels,values))
        if variant=='ranked':pairs.sort(key=lambda p:p[1],reverse=True)
        maximum=max(max(values),1)
        value='<div class="chart">'+''.join('<div><span>'+esc(label)+'</span><i style="width:'+str(v/maximum*65)+'%"></i><b>'+str(v)+'</b></div>' for label,v in pairs)+'</div><p class="note">单位：'+esc(data['unit'])+'；来源：'+esc(data['source'])+'</p>'
    elif kind=='comparison_table':
        columns,rows=data['columns'],data['rows']
        if not 2<=len(columns)<=4 or not 1<=len(rows)<=5 or any(len(r)!=len(columns) for r in rows):raise ValueError('Provide a rectangular 2–4 column table')
        value='<table class="'+variant+'"><thead><tr>'+''.join('<th>'+esc(v)+'</th>' for v in columns)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table>'
    else:
        value='<div class="asset-placeholder" data-asset-status="missing"><strong>'+esc(data['label'])+'</strong><p>保留原图比例 · 提供素材后替换</p><small>这是明确占位，不是软件运行结果</small></div>'
    return '<div data-component="'+kind+'" data-variant="'+variant+'">'+value+'</div>'


def build(output,template_palette=None,deck_palette=None,palette_override=None):
    output=Path(output).resolve()
    if not any(output!=base and output.is_relative_to(base) for base in (ROOT/'projects',ROOT/'tests/e2e/output')):raise ValueError('Use a new task or test output path')
    if output.exists():raise FileExistsError('Keep previous previews')
    theme=json.loads((CONFIG/'theme.json').read_text(encoding='utf-8'))
    palette=resolve(theme['colors'],template_palette,deck_palette,palette_override)
    specs=json.loads((CONFIG/'foundation.json').read_text(encoding='utf-8'))['components']
    examples={v['id']:v['example'] for v in specs}
    pages=[
      ('knowledge','先按内容关系组织页面，再选择视觉组件','本页演示并列概念；递进、因果与层级内容另选布局',component('concept',{'items':[{'title':a,'body':b} for a,b in [('目标','希望听众理解什么'),('证据','材料是否可以追溯'),('关系','并列、递进还是因果'),('表达','让组件服务内容'),('素材','真实截图优先展示'),('检查','实际渲染后再交付')]]})),
      ('knowledge','流程可以有顺序，也可以有反馈','有反馈才闭环，不为装饰增加箭头',component('process',examples['process'],'closed')),
      ('knowledge','层级结构优先展示父子关系','文件树、组织结构与知识结构应分别选择对应语义',component('hierarchy',examples['hierarchy'])),
      ('software_operation','演示页面，把真实界面放大','截图区与说明分开；细节不足时使用独立局部放大', '<div class="demo-grid">'+component('media_placeholder',{'label':'待提供真实操作截图'})+'<aside><h3>操作标注区</h3><p>① 标出关键入口</p><p>② 保留完整上下文</p><p>③ 放大细字区域</p><p class="note">编号对应原图，避开关键内容。</p></aside></div>'),
      ('result_comparison','前后成果使用同一尺度对照','保留相同观察范围；不编造改善结果', '<div class="pair">'+component('media_placeholder',{'label':'待提供修改前成果'},'pair')+component('media_placeholder',{'label':'待提供修改后成果'},'pair')+'</div>'),
      ('full_result','成果本身就是这一页的重点','图像复杂时单独成页，避免为了排版压缩关键信息',component('media_placeholder',{'label':'待提供全幅成果图片'})),
      ('data_analysis','图表与对比表分别承担不同信息','以下数字为公开合成示例，不代表任何企业业绩','<div class="data-grid">'+component('bar_chart',examples['bar_chart'])+component('comparison_table',examples['comparison_table'])+'</div>')]
    parts=[]
    for i,(kind,title,subtitle,body) in enumerate(pages):
        parts.append('<section><h2>'+str(i+1)+' / '+esc(kind)+'</h2><div class="frame"><div class="canvas" data-page-type="'+kind+'"><header><span class="kicker">MODULAR UI / '+f'{i+1:02}'+'</span><h1>'+esc(title)+'</h1><p>'+esc(subtitle)+'</p></header><main class="slide-body">'+body+'</main><footer>M1 设计预览 · 尚待视觉确认<span>'+f'{i+1:02}'+'</span></footer></div></div></section>')
    css=(ROOT/'web/modular-ui/foundation.css').read_text(encoding='utf-8')
    variables=':root{'+''.join('--'+k+':'+v+';' for k,v in palette['css_variables'].items())+'}'
    page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; img-src data:; base-uri 'none'"><title>Modular UI Slides · M1预览</title><style>'''+variables+css+'''</style><div class="toolbar"><b>Modular UI Slides · M1</b><p>可选路线预览；旧稿与默认流程保留。图片均为明确占位。</p><label>查看尺寸 <select id="view"><option value="fit">适应屏幕</option><option value="natural">原始尺寸，可横向查看</option></select></label></div><div class="pages">'''+''.join(parts)+'''</div><script>function resize(){let natural=document.getElementById('view').value==='natural';document.querySelectorAll('.frame').forEach(f=>{f.classList.toggle('natural',natural);f.firstElementChild.style.transform='scale('+(natural?1:f.clientWidth/1280)+')'})}document.getElementById('view').addEventListener('change',resize);addEventListener('resize',resize);resize();</script></html>'''
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8') as stream:stream.write(page)
    report={'stage':'M1_html_preview','status':'built_not_visually_approved','pages':len(pages),'output':str(output),
            'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'actual_media_coverage':None,'reason':'missing_real_assets',
            'pptx_editability':'not_generated_in_M1','palette':palette,'layout_policy':'examples_only; content_driven_selection_pending_M3','components':[s['id'] for s in specs]}
    evidence=output.with_suffix('.json')
    with evidence.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    for key in ['template-palette','deck-palette','palette-override']:parser.add_argument('--'+key,type=Path)
    args=parser.parse_args()
    mappings=[json.loads(p.read_text(encoding='utf-8')) if p else None for p in [args.template_palette,args.deck_palette,args.palette_override]]
    print(json.dumps(build(args.output,*mappings),ensure_ascii=False))
