"""Read-only comparison of two source-bound joint bundles, not a host acceptance test."""
import argparse,hashlib,io,json
from pathlib import Path,PurePosixPath
from zipfile import ZipFile
from .metric_pptx import inspect
from .story_model import make_plan
from .story_layout import attach_scene

FILES={'source.json','analysis.json','plan.json','presentation.pptx','deck.html','analysis.html','report.html'}
def sha(data):return hashlib.sha256(data).hexdigest()

def parts(raw,limit=32*1024*1024):
    with ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();names=[x.filename for x in infos]
        if len(names)!=len(set(names)) or sum(x.file_size for x in infos)>limit:raise ValueError('Duplicate ZIP members or oversized archive')
        if any(PurePosixPath(n).is_absolute() or '..' in PurePosixPath(n).parts or '\\' in n or ':' in n for n in names):raise ValueError('Unsafe archive member')
        return {n:z.read(n) for n in names}

def read_bundle(path):
    path=Path(path)
    if path.stat().st_size>32*1024*1024:raise ValueError('Provide a bounded joint ZIP')
    raw=path.read_bytes();p=parts(raw)
    if set(p) not in (FILES|{'manifest.json'},FILES|{'manifest.json','使用说明.txt'}):raise ValueError('Unexpected or missing joint bundle members')
    manifest=json.loads(p['manifest.json']);index=manifest['files']
    if not isinstance(index,list) or len(index)!=len(FILES) or {x['path'] for x in index}!=FILES:raise ValueError('Incomplete joint file index')
    for f in index:
        if f['sha256']!=sha(p[f['path']]):raise ValueError('Bundle hash mismatch: '+f['path'])
    plan=json.loads(p['plan.json']);data=json.loads(p['source.json']);theme=plan['design']
    if manifest.get('engine')!='operations-metrics-joint' or manifest.get('variant')!='budget-story-v1':raise ValueError('Comparator currently supports explicit budget-story-v1 bundles only')
    profile={k:theme[k] for k in ('palette','brand','look')}
    if theme['palette']=='custom':profile['colors']={k:theme['colors'][k] for k in ('primary','accent','series')}
    source_sha=sha(p['source.json']);expected=attach_scene(make_plan(data,profile,synthetic=plan['synthetic'],source_sha256=source_sha))
    if plan!=expected or json.loads(p['analysis.json'])!=plan['analysis'] or manifest['source_sha256']!=source_sha or manifest['design']!=theme:raise ValueError('Source, analysis, design or scene binding changed')
    native=inspect(io.BytesIO(p['presentation.pptx']),plan)
    # ZIP timestamps and docProps metadata are not visual/layout differences.
    content=parts(p['presentation.pptx']);native_content={n:sha(v) for n,v in content.items() if not n.startswith('docProps/')}
    return {'bundle_sha256':sha(raw),'source_sha256':source_sha,'analysis':plan['analysis'],'design':theme,'plan':plan,'native_parts':native_content,'native_sha256':native['sha256'],'html':{n:sha(p[n]) for n in ('deck.html','analysis.html','report.html')},'pages':native['pages'],'records':len(data['rows'])}

def compare(reference,candidate):
    a,b=read_bundle(reference),read_bundle(candidate)
    checks={key:a[key]==b[key] for key in ('source_sha256','analysis','design','plan','native_parts','html')}
    return {'status':'equivalent' if all(checks.values()) else 'differences_require_review','checks':checks,
            'reference':{k:a[k] for k in ('bundle_sha256','native_sha256','pages','records')},
            'candidate':{k:b[k] for k in ('bundle_sha256','native_sha256','pages','records')},
            'identical_zip_bytes':a['bundle_sha256']==b['bundle_sha256'],
            'limits':['ZIP timestamps and docProps metadata excluded from equivalence','Native OOXML part changes are conservative differences, not an automatic visual failure','HTML bytes must match; no claim of universal semantic HTML equivalence','No WorkBuddy execution, model quality, visual approval or human pilot inferred']}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--reference',required=True,type=Path);parser.add_argument('--candidate',required=True,type=Path);args=parser.parse_args()
    try:
        r=compare(args.reference,args.candidate);print(json.dumps(r,ensure_ascii=False));return 0 if r['status']=='equivalent' else 2
    except Exception as e:
        print(json.dumps({'status':'invalid_bundle','error_type':type(e).__name__,'error':str(e)},ensure_ascii=False));return 1
if __name__=='__main__':raise SystemExit(main())
