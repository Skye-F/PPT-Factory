"""Source-bound content localization for typed reports; interface labels remain separate."""
import argparse,copy,hashlib,json
from pathlib import Path
from .metric_pptx import new_output,write_json
from ..html_reports.metrics import analyze
from ..localization.run import numeric_tokens,verify_quarters

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def request_data(data,source_sha,glossary):
    analyze(data)
    if not isinstance(glossary,dict) or set(glossary)!={'confirmed','terms'} or glossary['confirmed'] is not True or not isinstance(glossary['terms'],dict):raise ValueError('Confirm scoped terminology before localization')
    for source,pair in glossary['terms'].items():
        if not source or not isinstance(pair,dict) or set(pair)!={'en','ko'} or any(not isinstance(s,str) or not s.strip() for s in pair.values()):raise ValueError('Each term needs explicit English and Korean wording')
    units={'title':data['title'],'unit':data['metric']['unit'],'basis':data['metric']['basis']}
    periods=list(dict.fromkeys(row['period'] for row in data['rows']));groups=list(dict.fromkeys(row['group'] for row in data['rows']))
    units.update({'period:'+str(i):p for i,p in enumerate(periods)});units.update({'group:'+str(i):g for i,g in enumerate(groups)})
    return {'version':1,'source_sha256':source_sha,'source_data':data,'glossary':glossary,'units':units,'languages':['en','ko'],'scope':'Content only; report interface, captions and generic slide narrative are still Chinese; no automatic external model call'}

def extract(source,glossary,output):
    output=new_output(output);source=Path(source)
    if source.stat().st_size>1024*1024:raise ValueError('Input exceeds1MiB')
    request=request_data(json.loads(source.read_bytes()),digest(source),glossary);output.mkdir(parents=True);write_json(output/'request.json',request)
    return request

def apply(source,request_path,bundle_path,language,output):
    output=new_output(output)
    if language not in ('en','ko'):raise ValueError('Select English or Korean explicitly')
    request=json.loads(Path(request_path).read_bytes());data=json.loads(Path(source).read_bytes());sha=digest(source)
    if request!=request_data(data,sha,request['glossary']):raise ValueError('Source or translation request drifted; extract again')
    bundle=json.loads(Path(bundle_path).read_bytes())
    if set(bundle)!={'confirmed','source_sha256','request_sha256','translations'} or bundle['confirmed'] is not True or bundle['source_sha256']!=sha or bundle['request_sha256']!=digest(request_path):raise ValueError('Confirm a complete source-bound translation bundle')
    if set(bundle['translations'])!={'en','ko'}:raise ValueError('Both language maps must be explicit')
    for lang,translations in bundle['translations'].items():
        if set(translations)!=set(request['units']):raise ValueError('Missing or unknown translation unit')
        for key,source_text in request['units'].items():
            target=translations[key]
            if not isinstance(target,str) or not target.strip() or any(ord(c)<32 for c in target):raise ValueError('Use nonempty bounded plain text')
            explicit_period_equivalence=(key.startswith('period:') and request['glossary']['terms'].get(source_text,{}).get(lang)==target)
            if numeric_tokens(source_text)!=numeric_tokens(target) and not explicit_period_equivalence:raise ValueError('Numeric tokens changed in '+key)
            verify_quarters(source_text,target)
            for term,pair in request['glossary']['terms'].items():
                if term in source_text and pair[lang] not in target:raise ValueError('Confirmed term missing in '+key)
    t=bundle['translations'][language];localized=copy.deepcopy(data);localized['title']=t['title'];localized['metric'].update(unit=t['unit'],basis=t['basis'])
    if data['metric']['unit']!='%' and t['unit']!=data['metric']['unit'] and request['glossary']['terms'].get(data['metric']['unit'],{}).get(language)!=t['unit']:raise ValueError('Unit wording requires explicit glossary equivalence; no unit conversion')
    periods=list(dict.fromkeys(r['period'] for r in data['rows']));groups=list(dict.fromkeys(r['group'] for r in data['rows']))
    if len(set(t['period:'+str(i)] for i in range(len(periods))))!=len(periods) or len(set(t['group:'+str(i)] for i in range(len(groups))))!=len(groups):raise ValueError('Translated period/group labels collide')
    for row in localized['rows']:
        row['period']=t['period:'+str(periods.index(row['period']))];row['group']=t['group:'+str(groups.index(row['group']))]
    translated=analyze(localized);original=analyze(data)
    if original['summary']!=translated['summary'] or [(r['display_value'],r['met']) for r in original['rows']]!=[(r['display_value'],r['met']) for r in translated['rows']]:raise ValueError('Localization changed numeric interpretation')
    # Apply the same fixed-canvas title limit before a downstream joint generation.
    if len(localized['title'])>48:raise ValueError('Translated title exceeds48; revise wording explicitly before generation')
    output.mkdir(parents=True);write_json(output/(language+'.json'),localized)
    receipt={'stage':'typed_report_content_localization','status':'passed_structure_semantics_pending_review','language':language,'original_source_sha256':sha,'request_sha256':digest(request_path),'bundle_sha256':digest(bundle_path),'output_sha256':digest(output/(language+'.json')),'numeric_summary_unchanged':True,'approval':False,'language_review':'pending','layout':'pending_real_browser_and_powerpoint','interface_language':'Chinese; full interface internationalization not implemented'}
    write_json(output/'receipt.json',receipt);return receipt

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['extract','apply']);parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--glossary',type=Path);parser.add_argument('--request',type=Path);parser.add_argument('--bundle',type=Path);parser.add_argument('--language',choices=['en','ko']);args=parser.parse_args()
    if args.action=='extract':result=extract(args.source,json.loads(args.glossary.read_bytes()),args.output)
    else:result=apply(args.source,args.request,args.bundle,args.language,args.output)
    print(json.dumps(result,ensure_ascii=False));return 0

if __name__=='__main__':raise SystemExit(main())
