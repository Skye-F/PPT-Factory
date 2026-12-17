"""Budget storytelling reports and scene-based slides, with explicit shared provenance."""
import hashlib,html,json,re
from pathlib import Path
from .story_model import make_plan
from .story_layout import attach_scene
from .metric_pptx import new_output,write_json

HERE=Path(__file__).resolve().parent
def engine_digest():
    names=['story_model.py','story_layout.py','story_pptx.cjs','story_views.py','story_view.html','story_view.css','story_view.js','story_browser.cjs']
    return hashlib.sha256(b''.join((HERE/n).read_bytes() for n in names if (HERE/n).exists())).hexdigest()
def safe_json(value):return json.dumps(value,ensure_ascii=False).replace('<','\\u003c').replace('&','\\u0026').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
def esc(s):return html.escape(str(s),quote=True)
def theme_css(c):
    return ':root{'+''.join('--'+key.replace('_','-')+':'+str(value)+';' for key,value in c.items() if isinstance(value,str))+'--blue:'+c['series'][0]+';--green:'+c['series'][1]+';--copper:'+c['accent']+';--accent:'+c['accent_text']+';}'+'''
    .hero{background:var(--primary);color:var(--on-primary)}.hero .eyebrow,.hero .exact,.hero-total span,.hero-notes span{color:var(--on-primary-muted)}
    .hero-right{background:var(--paper);color:var(--ink)}th,footer{background:var(--primary);color:var(--on-primary)}.track:after{left:var(--target,83.333%)}
    .hero-total strong{font-size:clamp(42px,6vw,90px);letter-spacing:-2px;overflow-wrap:anywhere}.hero-total span{max-width:100%;overflow-wrap:anywhere}
    .hero-left,.hero-right,.exhibit,.period-exhibit,.exception>div{min-width:0}.exception h3{overflow-wrap:anywhere}.exception .amount,.exception .over-value strong{white-space:normal;overflow-wrap:anywhere}
    .exception .amount{font-size:clamp(18px,2.1vw,27px)}.exception .over-value strong{font-size:clamp(20px,2.2vw,32px)}.peak strong{overflow-wrap:anywhere}
    .period-row .head{flex-wrap:wrap}.period-row strong{max-width:100%;overflow-wrap:anywhere}.hero-bottom{flex-wrap:wrap}.hero-bottom b{white-space:normal;overflow-wrap:anywhere}
    .legend span{max-width:100%;overflow-wrap:anywhere}.legend i{flex-shrink:0}.top nav{font-size:12px}.filters label{max-width:100%;min-width:0}.filters select{max-width:210px;min-width:0;width:auto}
    .filter-summary strong{overflow-wrap:anywhere}.filter-summary span{max-width:100%}.small,footer{overflow-wrap:anywhere}.analysis-hero h1{font-size:clamp(24px,2.5vw,37px)}
    body[data-kind=analysis] #records{padding-top:28px}body[data-kind=analysis] .hero-left{padding-top:30px;padding-bottom:25px}body[data-kind=analysis] .hero{margin-top:22px}
    @media(max-width:720px){.hero-total strong{font-size:67px}.hero-right{padding:23px 16px}.hero h1{font-size:31px}.exhibit-heading{flex-wrap:wrap}.exhibit-heading h2{font-size:17px}.exception{grid-template-columns:25px minmax(0,1fr) minmax(0,1fr)}.top nav{gap:10px}}
    '''

def node_html(n):
    px=lambda value:f'{value*144:.3f}px'
    if n['type']=='line':
        x=min(n['x'],n['x2']);y=min(n['y'],n['y2']);w=max(abs(n['x2']-n['x'])*144,1);h=max(abs(n['y2']-n['y'])*144,1)
        return f'<svg class="node" data-node="{esc(n["id"])}" style="left:{px(x)};top:{px(y)};width:{w}px;height:{h}px;overflow:visible" viewBox="0 0 {w} {h}"><line x1="{(n["x"]-x)*144}" y1="{(n["y"]-y)*144}" x2="{(n["x2"]-x)*144}" y2="{(n["y2"]-y)*144}" stroke="{n["color"]}" stroke-width="{n["width"]*2}" '+('stroke-dasharray="8 6"' if n.get('dash') else '')+'/></svg>'
    base=f'left:{px(n["x"])};top:{px(n["y"])};width:{px(n["w"])};height:{px(n["h"])};'
    if n['type']=='text':
        return f'<div class="node text" data-node="{esc(n["id"])}" style="{base}font-family:{esc(n["font"])};font-size:{n["size"]*2}px;color:{n["color"]};font-weight:{700 if n["bold"] else 400};text-align:{n["align"]};align-items:'+('start' if n['valign']=='top' else 'center')+';"><span style="width:100%">'+esc(n['text'])+'</span></div>'
    if n['type']=='table':
        widths=''.join(f'<col style="width:{w/12*100}%">' for w in n['widths'])
        head=''.join('<th>'+esc(t)+'</th>' for t in n['headers']);rows=''.join('<tr>'+''.join('<td>'+esc(t)+'</td>' for t in row)+'</tr>' for row in n['rows'])
        return f'<div class="node" data-node="{esc(n["id"])}" style="{base}"><table style="font-size:{n["size"]*2}px;color:{n["color"]};background:{n["fill"]};--line:{n["line"]};--head:{n["headerFill"]};--head-text:{n["headerText"]}"><colgroup>{widths}</colgroup><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
    return f'<div class="node" data-node="{esc(n["id"])}" style="{base}background:{n["fill"]};'+('border-radius:50%;' if n['type']=='ellipse' else '')+(f'border:{n.get("width",0)*2}px solid {n["line"]};' if n.get('line') else '')+'"></div>'

def deck(payload,plan):
    scenes=''.join(f'<section class="slide {"active" if i==0 else ""}" aria-hidden="{str(i!=0).lower()}" style="background:{page["background"]}" '+('inert' if i else '')+'>'+''.join(node_html(n) for n in page['nodes'])+'</section>' for i,page in enumerate(plan['slides']))
    menu=''.join(f'<button data-page="{i}">{i+1:02} / {esc(p["title"].replace(chr(10),""))}</button>' for i,p in enumerate(plan['slides']))
    return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\';style-src \'unsafe-inline\';script-src \'unsafe-inline\';connect-src \'none\';object-src \'none\'"><title>'+esc(plan['analysis']['title'])+' · 网页演示</title><style>'+'''
    *{box-sizing:border-box}body{margin:0;background:#112d40;color:white;font-family:"Microsoft YaHei",sans-serif}header{height:60px;display:flex;justify-content:space-between;align-items:center;padding:0 22px;font-size:12px}header nav{display:flex;gap:20px}a{color:inherit}button{font:inherit;background:transparent;border:1px solid #ffffff55;padding:9px 14px;color:inherit;cursor:pointer;min-height:42px}button:focus-visible,a:focus-visible{outline:3px solid #e2ac77;outline-offset:3px}.viewport{height:calc(100svh - 122px);min-height:200px;overflow:hidden;position:relative}.stage{width:1920px;height:1080px;position:absolute;transform-origin:top left}.slide{position:absolute;inset:0;visibility:hidden;opacity:0;pointer-events:none;color:#14364b}.slide.active{visibility:visible;opacity:1;pointer-events:auto}.node{position:absolute}.text{display:flex;line-height:1.2;white-space:pre-wrap;overflow-wrap:anywhere}.node table{width:100%;border-collapse:collapse;table-layout:fixed;height:100%;font-family:"Microsoft YaHei",sans-serif}.node th,.node td{border:1px solid var(--line);padding:6px 8px;overflow-wrap:anywhere;white-space:pre-wrap;text-align:left;line-height:1.17}.node th{background:var(--head);color:var(--head-text);font-weight:700}.controls{height:62px;display:flex;align-items:center;justify-content:center;gap:12px;font-size:12px}.notes,.overview{position:fixed;right:18px;bottom:74px;max-height:60vh;overflow:auto;max-width:600px;background:#f6f5f1;color:#14364b;padding:22px;z-index:5}.notes{white-space:pre-wrap;line-height:1.8}.overview button{display:block;width:100%;color:#14364b;text-align:left;border-color:#aabec8;margin:5px 0}[hidden]{display:none!important}@media(max-width:600px){header{padding:0 12px;font-size:10px}header nav{gap:10px}.controls{gap:6px}.controls button{font-size:11px;padding:8px}.notes,.overview{max-width:calc(100vw - 30px)}}
    '''+'</style><body data-kind="deck"><header><span>'+esc(plan['design']['brand'])+'</span><nav><a href="analysis.html">交互分析</a><a href="report.html">阅读版</a></nav></header><div class="viewport" id="viewport"><main class="stage" id="stage">'+scenes+'</main></div><div class="controls"><button id="prev">←</button><span id="page-count"></span><button id="next">→</button><button id="overview-button">目录</button><button id="notes-button">讲稿</button><button id="full">全屏</button></div><aside id="notes" class="notes" hidden></aside><aside id="overview" class="overview" hidden>'+menu+'</aside><script>const PAYLOAD='+safe_json(payload)+',PLAN='+safe_json(plan)+';'+'''
    let current=0;const pages=[...document.querySelectorAll('.slide')];function scale(){const r=document.querySelector('#viewport').getBoundingClientRect(),f=Math.min(r.width/1920,r.height/1080);document.querySelector('#stage').style.transform=`translate(${(r.width-1920*f)/2}px,${(r.height-1080*f)/2}px) scale(${f})`;}function show(i){current=Math.max(0,Math.min(pages.length-1,i));pages.forEach((p,j)=>{p.classList.toggle('active',j===current);p.inert=j!==current;p.setAttribute('aria-hidden',String(j!==current));});document.querySelector('#page-count').textContent=(current+1)+' / '+pages.length;document.querySelector('#notes').textContent=PLAN.slides[current].notes+String.fromCharCode(10)+PLAN.slides[current].body.join(String.fromCharCode(10));document.querySelector('#prev').disabled=current===0;document.querySelector('#next').disabled=current===pages.length-1;}document.querySelector('#prev').onclick=()=>show(current-1);document.querySelector('#next').onclick=()=>show(current+1);for(const[button,id]of[['notes-button','notes'],['overview-button','overview']])document.getElementById(button).onclick=()=>{const el=document.getElementById(id);el.hidden=!el.hidden;};document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>{show(Number(b.dataset.page));document.querySelector('#overview').hidden=true;});addEventListener('keydown',e=>{if(['ArrowRight','ArrowLeft','PageDown','PageUp','Home','End'].includes(e.key)){e.preventDefault();show(e.key==='Home'?0:e.key==='End'?pages.length-1:current+(['ArrowRight','PageDown'].includes(e.key)?1:-1));}if(e.key==='Escape'){document.querySelector('#notes').hidden=true;document.querySelector('#overview').hidden=true;}});document.querySelector('#full').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();}catch{}};addEventListener('resize',scale);show(0);scale();
    '''+'</script></body></html>'

def render(data,kind,plan,source_name='input.json'):
    c=plan['design']['colors'];story=plan['story'];badge='公开合成数据 · 非业务成绩' if plan['synthetic'] else '所提供数据 · 业务口径待核实'
    payload={'data':data,'analysis':plan['analysis'],'design':plan['design'],'story':story,'kind':kind,'provenance':{'source_sha256':plan['source_sha256'],'source_name':source_name,'synthetic':plan['synthetic'],'kind':kind,'variant':plan['variant']}}
    if kind=='deck':return deck(payload,plan)
    replacements={'__STYLE__':(HERE/'story_view.css').read_text(encoding='utf-8')+'\n'+theme_css(c),'__TITLE__':esc(data['title']+' · '+('交互分析' if kind=='analysis' else '阅读报告')),'__BRAND__':esc(plan['design']['brand']),'__BADGE__':esc(badge),'__KIND__':kind,'__PAYLOAD__':safe_json(payload),'__SCRIPT__':(HERE/'story_view.js').read_text(encoding='utf-8')}
    return re.sub('|'.join(re.escape(k) for k in replacements),lambda m:replacements[m[0]],(HERE/'story_view.html').read_text(encoding='utf-8'))

def build(source,output,*,design=None,synthetic=False,plan=None):
    output=new_output(output);source=Path(source);raw=source.read_bytes()
    if len(raw)>1024*1024:raise ValueError('Story input exceeds1MiB')
    data=json.loads(raw);sha=hashlib.sha256(raw).hexdigest();expected=attach_scene(make_plan(data,design,synthetic=synthetic,source_sha256=sha))
    if plan is not None and plan!=expected:raise ValueError('Native and HTML story scenes differ')
    plan=expected;output.mkdir(parents=True);files=[]
    for kind in ('deck','analysis','report'):
        text=render(data,kind,plan,source.name);path=output/(kind+'.html')
        with path.open('x',encoding='utf-8') as f:f.write(text)
        if path.read_text(encoding='utf-8')!=text:raise ValueError('Story HTML read-back mismatch')
        files.append({'path':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    receipt={'engine':'operations-metrics-joint','variant':plan['variant'],'source_sha256':sha,'design':plan['design'],'files':files,'approval':False,'pages':len(plan['slides']),'engine_sha256':engine_digest()};write_json(output/'manifest.json',receipt);return receipt
