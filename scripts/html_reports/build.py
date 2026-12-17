"""Generate three self-contained operational views from one validated, source-bound dataset."""
import argparse
from datetime import datetime,timezone,timedelta
import hashlib
import html
import json
import re
from pathlib import Path
from .design import resolve as resolve_design,recolor,css as design_css

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FORMATS={'deck':'网页演示','analysis':'交互分析','report':'研究长页'}

def validate(data):
    if not isinstance(data,dict) or set(data)!={'title','unit','target','rows'}:raise ValueError('Provide exactly title,unit,target,rows; do not silently discard confirmed fields')
    for key,limit in [('title',80),('unit',12)]:
        if not isinstance(data[key],str) or not data[key].strip() or len(data[key])>limit or any(ord(c)<32 for c in data[key]):raise ValueError('Use a short plain-text '+key)
    if type(data['target']) is not int or not 1<=data['target']<=10**9:raise ValueError('This candidate handles integer-count targets from1 to1e9')
    rows=data['rows']
    if not isinstance(rows,list) or not 1<=len(rows)<=48:raise ValueError('Provide1-48 count records; split larger datasets explicitly')
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'period','group','value'}:raise ValueError('Each row requires exactly period,group,value')
        for key in ('period','group'):
            if not isinstance(row[key],str) or not row[key].strip() or len(row[key])>12 or any(ord(c)<32 for c in row[key]):raise ValueError('Use plain-text period/group labels of at most12 characters')
        if type(row['value']) is not int or not 0<=row['value']<=10**9:raise ValueError('Count values must be integers from0 to1e9')
        pair=(row['period'],row['group'])
        if pair in seen:raise ValueError('Duplicate period/group requires explicit reconciliation')
        seen.add(pair)
    if len({r['period'] for r in rows})>12 or len({r['group'] for r in rows})>4:raise ValueError('Split charts beyond12 periods or4 groups instead of shrinking labels')

def summarize(data):
    validate(data)
    periods=list(dict.fromkeys(r['period'] for r in data['rows']));groups=list(dict.fromkeys(r['group'] for r in data['rows']))
    totals={p:sum(r['value'] for r in data['rows'] if r['period']==p) for p in periods}
    return {'total':sum(r['value'] for r in data['rows']),'records':len(data['rows']),'met':sum(r['value']>=data['target'] for r in data['rows']),
            'periods':periods,'groups':groups,'period_totals':totals,'group_totals':{g:sum(r['value'] for r in data['rows'] if r['group']==g) for g in groups},
            'change_percent':round((totals[periods[-1]]/totals[periods[0]]-1)*100,2) if len(periods)>1 and totals[periods[0]] else None}

def render(data,kind,*,synthetic=False,source_name='input.json',source_sha256='unknown',hero=None,design=None):
    if kind not in FORMATS:raise ValueError('Unknown operational view format')
    stats=summarize(data)
    provenance={'synthetic':bool(synthetic),'source_name':source_name,'source_sha256':source_sha256,'kind':kind,'version':1}
    theme=resolve_design(design)
    if design and design.get('palette')=='custom' and len(design['colors']['series'])<len(stats['groups']):
        raise ValueError('Provide explicit custom series colors for every confirmed group')
    payload={'data':data,'stats':stats,'provenance':provenance,'design':theme}
    template=recolor((HERE/'view.html').read_text(encoding='utf-8'),theme)
    replacements={'__TITLE__':html.escape(data['title']+' · '+FORMATS[kind]),'__KIND__':kind,
                  '__BASE_CSS__':(HERE/'deck_base.css').read_text(encoding='utf-8') if kind=='deck' else '',
                  '__VISUAL_CSS__':recolor((HERE/'visual.css').read_text(encoding='utf-8'),theme)+'\n'+design_css(theme),
                  '__VISUAL_SCRIPT__':recolor((HERE/'visual.js').read_text(encoding='utf-8'),theme),
                  '__LOOK__':theme['look'],
                  '__ATTRIBUTION__':('<!--\n'+(HERE/'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')+'\n-->') if kind=='deck' else '',
                  '__HERO__':(hero or '') if kind=='deck' else '',
                  '__DATA__':json.dumps(payload,ensure_ascii=False).replace('<','\\u003c').replace('&','\\u0026').replace('\u2028','\\u2028').replace('\u2029','\\u2029')}
    # One pass keeps placeholder-looking user text literal; inserted values are never reprocessed.
    return re.sub('|'.join(re.escape(k) for k in replacements),lambda m:replacements[m[0]],template)

def build(source,output,*,synthetic=False,hero_path=None,design=None):
    source=Path(source).resolve();output=Path(output).resolve()
    if not output.is_relative_to(ROOT/'projects') or output==ROOT/'projects':raise ValueError('Candidate outputs belong in a private project subdirectory')
    if output.exists():raise FileExistsError('Preserve previous views; choose a new output directory')
    raw=source.read_bytes();data=json.loads(raw);stats=summarize(data);source_sha=hashlib.sha256(raw).hexdigest()
    theme=resolve_design(design)
    if design and design.get('palette')=='custom' and len(design['colors']['series'])<len(stats['groups']):
        raise ValueError('Provide explicit custom series colors for every confirmed group')
    hero=None;asset=None
    if hero_path:
        import base64
        path=Path(hero_path).resolve()
        if not path.is_relative_to(ROOT/'projects') or path.suffix.lower() not in ('.jpg','.jpeg','.png') or path.stat().st_size>4*1024*1024:raise ValueError('Use a small, approved local raster image in projects')
        from PIL import Image
        with Image.open(path) as image:image.verify()
        blob=path.read_bytes();hero='data:image/'+('png' if path.suffix.lower()=='.png' else 'jpeg')+';base64,'+base64.b64encode(blob).decode()
        asset={'file':path.name,'sha256':hashlib.sha256(blob).hexdigest(),'rights':'caller must retain actual source/license evidence; no rights inferred from existence'}
    output.mkdir(parents=True)
    files=[]
    for kind in FORMATS:
        target=output/(kind+'.html');text=render(data,kind,synthetic=synthetic,source_name=source.name,source_sha256=source_sha,hero=hero,design=design)
        with target.open('x',encoding='utf-8') as f:f.write(text)
        if target.read_text(encoding='utf-8')!=text:raise ValueError('View write/read-back mismatch')
        files.append({'kind':kind,'path':target.name,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'bytes':target.stat().st_size})
    receipt={'created_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),'status':'generated_pending_browser_and_visual_verification','source':source.name,'source_sha256':source_sha,'synthetic':synthetic,'stats':stats,'design':theme,'asset':asset,'files':files,'engine_sha256':engine_digest(),'approval':False,'limitations':['integer count operational-report slice, not a general HTML engine','visual,formal confirmation and host acceptance separately required']}
    with (output/'manifest.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
    if json.loads((output/'manifest.json').read_text(encoding='utf-8'))!=receipt:raise ValueError('Manifest read-back mismatch')
    return receipt

def engine_digest():
    return hashlib.sha256(b''.join((HERE/name).read_bytes() for name in ['build.py','design.py','view.html','visual.css','visual.js','deck_base.css','THIRD_PARTY_NOTICES.md'])).hexdigest()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--input',required=True,type=Path);parser.add_argument('--output',required=True,type=Path);parser.add_argument('--synthetic',action='store_true');parser.add_argument('--hero',type=Path);parser.add_argument('--design',type=Path);args=parser.parse_args()
    receipt=build(args.input,args.output,synthetic=args.synthetic,hero_path=args.hero,design=json.loads(args.design.read_text(encoding='utf-8')) if args.design else None)
    print(json.dumps({'status':receipt['status'],'files':len(receipt['files']),'total':receipt['stats']['total'],'approval':False}))
