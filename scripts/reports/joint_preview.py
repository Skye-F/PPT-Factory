"""Explicit same-source PPTX+HTML candidate package. Does not unlock formal delivery."""
import argparse,hashlib,io,json,re,subprocess,time
from datetime import datetime,timezone,timedelta
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from .metric_pptx import build as build_pptx,new_output,write_json,inspect,digest,ROOT
from .metric_plan import make_plan
from ..html_reports.metric_views import build as build_html,engine_digest as html_digest
from ..html_reports.metrics import analyze

MEMBERS={'presentation.pptx','source.json','analysis.json','plan.json','README.txt','qa/native-structure.json','html/deck.html','html/analysis.html','html/report.html'}

def engine_digest():
    local=[Path(__file__),Path(__file__).with_name('metric_pptx.py'),Path(__file__).with_name('metric_pptx.cjs'),Path(__file__).with_name('metric_plan.py'),ROOT/'scripts/native/generated_ids.py']
    return hashlib.sha256(b''.join(p.read_bytes() for p in local)+html_digest().encode()).hexdigest()

def verify(package):
    with ZipFile(package) as archive:
        infos=archive.infolist();names=[i.filename for i in infos]
        if len(names)!=len(set(names)) or set(names)!=MEMBERS|{'manifest.json'}:raise ValueError('Unexpected, duplicate or missing candidate member')
        if sum(i.file_size for i in infos)>32*1024*1024:raise ValueError('Candidate exceeds bounded local size')
        parts={name:archive.read(name) for name in names}
    manifest=json.loads(parts['manifest.json'])
    if manifest.get('approval') is not False or manifest.get('stage')!='joint_preview' or manifest.get('status')!='candidate_pending_qa_and_full_preview_confirmation':raise ValueError('Candidate cannot claim formal approval or completed QA')
    if set(manifest.get('files',{}))!=MEMBERS:raise ValueError('Candidate file index mismatch')
    for name in MEMBERS:
        if manifest['files'][name]!=hashlib.sha256(parts[name]).hexdigest():raise ValueError('Candidate hash mismatch: '+name)
    source_sha=hashlib.sha256(parts['source.json']).hexdigest();data=json.loads(parts['source.json']);expected=analyze(data)
    analysis=json.loads(parts['analysis.json']);plan=json.loads(parts['plan.json']);structure=json.loads(parts['qa/native-structure.json'])
    if source_sha!=manifest['source_sha256'] or plan['source_sha256']!=source_sha:raise ValueError('Cross-format source SHA mismatch')
    if expected!=analysis or plan['analysis']!=analysis or plan['approval'] is not False or structure['source_sha256']!=source_sha:raise ValueError('Cross-format exact analysis mismatch')
    if plan['design']!=manifest['design'] or plan['synthetic']!=manifest['synthetic']:raise ValueError('Cross-format design/provenance mismatch')
    # Reconstruct the original supported profile; reject altered story pages as well.
    theme=plan['design'];profile={k:theme[k] for k in ('palette','brand','look')}
    if theme['palette']=='custom':profile['colors']={k:theme['colors'][k] for k in ('primary','accent','series')}
    if make_plan(data,profile,synthetic=manifest['synthetic'],source_sha256=source_sha)!=plan:raise ValueError('Candidate story no longer matches input/design')
    for kind in ('deck','analysis','report'):
        match=re.search(r'const PAYLOAD=(.*?),D=PAYLOAD.data',parts[f'html/{kind}.html'].decode())
        if not match:raise ValueError('Missing HTML data payload')
        payload=json.loads(match[1]);provenance=payload['provenance']
        if payload['data']!=data or payload['analysis']!=analysis or payload['design']!=plan['design']:raise ValueError('HTML data/design does not match native deck')
        if provenance['source_sha256']!=source_sha or provenance['kind']!=kind or provenance['synthetic']!=manifest['synthetic']:raise ValueError('HTML source/provenance mismatch')
    actual=inspect(io.BytesIO(parts['presentation.pptx']),plan)
    if actual['sha256']!=structure['sha256'] or actual['sha256']!=manifest['files']['presentation.pptx']:raise ValueError('Native structure receipt mismatch')
    return {'stage':'joint_preview_readback','status':'passed','package_sha256':digest(package),'source_sha256':source_sha,'pages':actual['pages'],'records':analysis['summary']['records'],'members':len(names),'approval':False,'qa':'Browser, actual PowerPoint, visual and independent checks remain separately required'}

def build(source,output,*,design=None,synthetic=False):
    output=new_output(output);source=Path(source).resolve()
    if source.stat().st_size>1024*1024:raise ValueError('Input exceeds1MiB')
    raw=source.read_bytes();data=json.loads(raw);plan=make_plan(data,design,synthetic=synthetic,source_sha256=hashlib.sha256(raw).hexdigest())
    started=time.monotonic();output.mkdir(parents=True)
    stage='source_snapshot'
    try:
        (output/'source.json').write_bytes(raw)
        if (output/'source.json').read_bytes()!=raw:raise ValueError('Source snapshot read-back mismatch')
        write_json(output/'analysis.json',plan['analysis']);write_json(output/'plan.json',plan)
        stage='native_pptx';native=build_pptx(output/'source.json',output/'native',design=design,synthetic=synthetic)
        stage='three_html_views';html=build_html(output/'source.json',output/'html',design=design,synthetic=synthetic)
        if native['source_sha256']!=html['source_sha256']:raise ValueError('Source changed between formats')
        files={'presentation.pptx':output/'native/presentation.pptx','source.json':output/'source.json','analysis.json':output/'analysis.json','plan.json':output/'plan.json','qa/native-structure.json':output/'native/structure.json'}
        files.update({f'html/{kind}.html':output/'html'/(kind+'.html') for kind in ('deck','analysis','report')})
        (output/'README.txt').write_text('PPT-Factory 同源双稿预览包\n先解压；PowerPoint打开presentation.pptx，浏览器打开html/report.html或deck.html、analysis.html。\n本包是未获完整预览批准的候选。含输入源数据，分享前需检查授权与隐私。\n文字、形状图和表格原生可编辑；图不绑定Excel。修改数据应从source.json重新生成两种产物。\n字体引用Microsoft YaHei，不嵌入；其他设备替代字体与应用版本另测。\n浏览器、真实PowerPoint、视觉和独立复核分别记录；此包不声明WorkBuddy或同事验收通过。\n',encoding='utf-8')
        files['README.txt']=output/'README.txt'
        manifest={'stage':'joint_preview','status':'candidate_pending_qa_and_full_preview_confirmation','created_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),'approval':False,'synthetic':bool(synthetic),'source_sha256':plan['source_sha256'],'engine_sha256':engine_digest(),'design':plan['design'],'files':{name:digest(path) for name,path in files.items()},'checks':{'structure':'passed','browser':'pending','powerpoint':'pending','visual':'pending','independent_review':'pending'}}
        write_json(output/'manifest.json',manifest);stage='package_and_readback'
        with ZipFile(output/'joint-preview.zip','x',compression=ZIP_DEFLATED) as archive:
            for name,path in files.items():archive.write(path,name)
            archive.write(output/'manifest.json','manifest.json')
        receipt=verify(output/'joint-preview.zip');receipt['duration_seconds']=round(time.monotonic()-started,3);write_json(output/'readback.json',receipt)
        return receipt
    except Exception as error:
        write_json(output/'failure.json',{'stage':stage,'status':'failed','error_type':type(error).__name__,'error':str(error),'duration_seconds':round(time.monotonic()-started,3),'partial_output_deliverable':False});raise

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--input',type=Path);parser.add_argument('--output',type=Path);parser.add_argument('--design',type=Path);parser.add_argument('--synthetic',action='store_true');parser.add_argument('--verify',type=Path);args=parser.parse_args()
    if args.verify:result=verify(args.verify)
    else:
        if not args.input or not args.output:parser.error('Supply --input and --output, or --verify')
        result=build(args.input,args.output,design=json.loads(args.design.read_bytes()) if args.design else None,synthetic=args.synthetic)
    print(json.dumps(result,ensure_ascii=False));return 0

if __name__=='__main__':raise SystemExit(main())
