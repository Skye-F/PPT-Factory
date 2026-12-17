"""Three metric-aware HTML views; the original count engine remains separate."""
import argparse,base64,hashlib,html,json,re
from datetime import datetime,timezone,timedelta
from pathlib import Path
from .metrics import analyze,validate
from .design import resolve,recolor,css as theme_css

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
FORMATS={'deck':'网页演示','analysis':'交互分析','report':'阅读长页'}

def layout_data(data,design=None):
    analysis=analyze(data)
    if len(data['title'])>48:raise ValueError('Split titles beyond48 characters explicitly before fixed-stage presentation')
    theme=resolve(design)
    if design and design.get('palette')=='custom' and len(design['colors']['series'])<len(analysis['groups']):
        raise ValueError('Provide an explicit custom series color for every group')
    return analysis,theme

def engine_digest():
    names=['metric_views.py','metrics.py','metric_view.html','metric_view.js','metric_view.css','design.py','view.html','visual.css','deck_base.css','THIRD_PARTY_NOTICES.md']
    return hashlib.sha256(b''.join((HERE/name).read_bytes() for name in names)).hexdigest()

def render(data,kind,*,synthetic=False,source_name='input.json',source_sha256='unknown',hero=None,design=None):
    if kind not in FORMATS:raise ValueError('Unknown metric view')
    analysis,theme=layout_data(data,design)
    payload={'data':data,'analysis':analysis,'design':theme,'provenance':{'kind':kind,'synthetic':bool(synthetic),'source_name':source_name,'source_sha256':source_sha256,'engine':'operations-metrics-html'}}
    shared=(HERE/'view.html').read_text(encoding='utf-8').split('<style>',1)[1].split('</style>',1)[0]
    shared=shared.replace('__BASE_CSS__',(HERE/'deck_base.css').read_text(encoding='utf-8') if kind=='deck' else '').replace('__VISUAL_CSS__',(HERE/'visual.css').read_text(encoding='utf-8'))
    styles=recolor(shared,theme)+'\n'+theme_css(theme)+'\n'+(HERE/'metric_view.css').read_text(encoding='utf-8')
    values={'__TITLE__':html.escape(data['title']+' · '+FORMATS[kind]),'__KIND__':kind,'__LOOK__':theme['look'],
            '__STYLE__':styles,'__SCRIPT__':(HERE/'metric_view.js').read_text(encoding='utf-8'),
            '__ATTRIBUTION__':'<!--\n'+(HERE/'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')+'\n-->' if kind=='deck' else '',
            '__PAYLOAD__':json.dumps(payload,ensure_ascii=False).replace('<','\\u003c').replace('&','\\u0026').replace('\u2028','\\u2028').replace('\u2029','\\u2029'),
            '__HERO__':hero or ''}
    return re.sub('|'.join(re.escape(k) for k in values),lambda m:values[m[0]],(HERE/'metric_view.html').read_text(encoding='utf-8'))

def build(source,output,*,synthetic=False,hero_path=None,design=None):
    source=Path(source).resolve();output=Path(output).absolute()
    for path in [output,*output.parents]:
        if path==ROOT:break
        if path.is_symlink() or (hasattr(path,'is_junction') and path.is_junction()):raise ValueError('Linked metric output paths are unsupported')
    output=output.resolve()
    if not output.is_relative_to(ROOT/'projects') or output==ROOT/'projects':raise ValueError('Use a new private projects output directory')
    if output.exists():raise FileExistsError('Preserve previous metric views; choose a new directory')
    if source.stat().st_size>1024*1024:raise ValueError('Metric source exceeds1MiB')
    raw=source.read_bytes();data=json.loads(raw);analysis,theme=layout_data(data,design);source_sha=hashlib.sha256(raw).hexdigest()
    hero=None;asset=None
    if hero_path:
        from PIL import Image
        path=Path(hero_path).resolve()
        if not path.is_relative_to(ROOT/'projects') or path.suffix.lower() not in ('.jpg','.jpeg','.png') or path.stat().st_size>4*1024*1024:raise ValueError('Use a small approved local PNG/JPG in projects')
        with Image.open(path) as im:im.verify()
        blob=path.read_bytes();hero='data:image/'+('png' if path.suffix.lower()=='.png' else 'jpeg')+';base64,'+base64.b64encode(blob).decode()
        asset={'file':path.name,'sha256':hashlib.sha256(blob).hexdigest(),'rights':'caller retains actual source/license evidence; no rights inferred'}
    output.mkdir(parents=True)
    files=[]
    for kind in FORMATS:
        text=render(data,kind,synthetic=synthetic,source_name=source.name,source_sha256=source_sha,hero=hero,design=design);path=output/(kind+'.html')
        with path.open('x',encoding='utf-8') as f:f.write(text)
        if path.read_text(encoding='utf-8')!=text:raise ValueError('Metric HTML read-back mismatch')
        files.append({'kind':kind,'path':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size})
    receipt={'status':'generated_pending_browser_and_visual_verification','created_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),'engine':'operations-metrics-html','source':source.name,'source_sha256':source_sha,'analysis':analysis,'design':theme,'asset':asset,'files':files,'engine_sha256':engine_digest(),'approval':False,'synthetic':synthetic}
    with (output/'manifest.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
    if json.loads((output/'manifest.json').read_text(encoding='utf-8'))!=receipt:raise ValueError('Metric manifest read-back mismatch')
    return receipt

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--input',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--design',type=Path);parser.add_argument('--hero',type=Path);parser.add_argument('--synthetic',action='store_true');args=parser.parse_args()
    result=build(args.input,args.output,synthetic=args.synthetic,hero_path=args.hero,design=json.loads(args.design.read_text(encoding='utf-8')) if args.design else None)
    print(json.dumps({'status':result['status'],'files':len(result['files']),'kind':result['analysis']['metric']['kind'],'approval':False}))
