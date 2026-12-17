"""Opt-in operations HTML: confirmed task -> actual browser -> fixed ZIP approval -> exact copy."""
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'scripts/workflow'));sys.path.insert(0,str(ROOT/'scripts/adapters'))
from html_reports.build import build,engine_digest,validate
from html_reports.design import resolve as resolve_design
from doctor import inspect_environment
from state import TaskStore,StateConflict,fingerprint
from html_delivery import enabled,local,manifest as approved_manifest,snapshot
from approved import validate_run_id,output_entry,write_json,digest

def renderer(state):
    engine=state['confirmations'].get('content',{}).get('data',{}).get('engine')
    if engine=='operations-html':return validate,build,engine_digest
    if engine=='operations-metrics-html':
        from html_reports import metric_views
        return metric_views.layout_data,metric_views.build,metric_views.engine_digest
    if engine=='operations-metrics-joint':
        sys.path.insert(0,str(ROOT))
        from scripts.reports import joint_adapter
        return joint_adapter.layout_data,joint_adapter.build,joint_adapter.engine_digest
    raise ValueError('Select a supported explicit HTML engine')

def design_variant(state):
    design=state['confirmations']['design']['data']
    if 'variant' not in design:return None
    if design['engine']!='operations-metrics-joint' or design['variant']!='budget-story-v1':
        raise ValueError('Unsupported design variant for this engine; do not silently discard it')
    return design['variant']

def browser_script(variant=None):
    return ROOT/'scripts/reports/story_browser.cjs' if variant=='budget-story-v1' else Path(__file__).with_name('browser.cjs')

def scope(store,state):
    directory=store.directory(state['task_id'])
    for part in [directory,*directory.parents]:
        if part==ROOT:break
        if part.is_symlink() or (hasattr(part,'is_junction') and part.is_junction()):raise ValueError('Linked task paths are unsupported')
    if directory==ROOT/'projects' or not directory.resolve().is_relative_to(ROOT/'projects'):
        raise ValueError('HTML delivery requires an isolated private projects task')
    return directory

def compose(store,state):
    directory=scope(store,state);store.verify_materials(directory,state)
    if not enabled(state):raise ValueError('Select a matching supported HTML engine for the HTML-only work plan')
    content=state['confirmations']['content']['data'];design=state['confirmations']['design']['data']
    if (set(content)!={'engine','source','source_sha256','synthetic'} or type(content['synthetic']) is not bool
            or not {'engine','profile'}<=set(design)<= {'engine','profile','hero','variant'}):raise ValueError('Confirmed HTML fields are incomplete or unsupported; do not silently drop them')
    variant=design_variant(state)
    path=local(directory,content['source'],'inputs')
    if not path.is_file() or path.stat().st_size>1024*1024:raise ValueError('Provide a small explicit JSON data source')
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    if sha!=content['source_sha256']:raise StateConflict('Confirmed HTML input SHA changed')
    files=state.get('material_ledger',{}).get('files',[])
    if not any(item['path']==content['source'] and item['sha256']==sha for item in files):
        raise StateConflict('Register the exact data source in the task material ledger first')
    hero=design.get('hero')
    if content['engine']=='operations-metrics-joint' and hero is not None:
        raise ValueError('Joint hero images are not adapted; preserve confirmed field and select another supported route')
    if hero is not None:
        if (not isinstance(hero,dict) or set(hero)!={'path','sha256','rights'}
                or not isinstance(hero['rights'],str) or not hero['rights'].strip() or len(hero['rights'])>800):
            raise ValueError('Hero requires exact local path, SHA and explicit source/rights evidence')
        image=local(directory,hero['path'],'inputs')
        if (image.suffix.lower() not in ('.jpg','.jpeg','.png') or not image.is_file()
                or image.stat().st_size>4*1024*1024 or digest(image)!=hero['sha256']
                or not any(f['path']==hero['path'] and f['sha256']==hero['sha256'] for f in files)):
            raise StateConflict('Approved image changed, is unsupported or is not registered in the material ledger')
    data=json.loads(raw);validate_input,_,digest_engine=renderer(state);validate_input(data);theme=resolve_design(design['profile'])
    if variant:
        from scripts.reports.story_model import make_model
        make_model(data,design['profile'],synthetic=content['synthetic'],source_sha256=sha)
    if design['profile'].get('palette')=='custom' and len(design['profile']['colors']['series'])<len({r['group'] for r in data['rows']}):
        raise ValueError('Every confirmed group needs an explicit custom series color')
    inputs={'task_snapshot':snapshot(state),'source_sha256':sha,'engine_sha256':digest_engine(),'adapter_sha256':digest(Path(__file__)),'browser_code_sha256':digest(browser_script(variant))}
    return directory,path,data,theme,inputs

def existing_browser():
    config=ROOT/'config/runtime-paths.json'
    configured=json.loads(config.read_text(encoding='utf-8')) if config.is_file() else {}
    selected=os.environ.get('PPT_FACTORY_BROWSER') or configured.get('browser')
    if selected:return selected
    candidates=[Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe',Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Microsoft/Edge/Application/msedge.exe']
    return next((str(p) for p in candidates if p.is_file()),None)

def browser_check(job,data,theme,sha,variant=None):
    environment=inspect_environment();package=environment['node']['packages'].get('playwright',{})
    browser=existing_browser()
    if not package.get('available') or not browser or not Path(browser).is_file():
        raise RuntimeError('Existing Playwright/browser unavailable; configure an installed runtime; no automatic install')
    expected={'data':data,'design':theme,'source_sha256':sha}
    if 'metric' in data:
        from html_reports.metrics import analyze
        expected['analysis']=analyze(data)
    request=job/'browser-input.json';write_json(request,expected)
    result=subprocess.run([environment['node']['executable'],str(browser_script(variant)),package['path'],browser,str(job/'views'),str(request),str(job/'browser')],capture_output=True,timeout=90)
    (job/'browser.log').write_bytes(result.stdout+result.stderr)
    if result.returncode:raise RuntimeError('Actual browser verification failed; inspect browser/result.json and browser.log')
    receipt=json.loads((job/'browser/result.json').read_text(encoding='utf-8'))
    if receipt['status']!='passed' or receipt['source_sha256']!=sha:raise ValueError('Browser verification did not match the confirmed source')
    return receipt

def prepare(store,state,run_id):
    validate_run_id(run_id);directory,source,data,theme,inputs=compose(store,state);input_hash=fingerprint(inputs)
    engine=state['confirmations']['content']['data']['engine'];_,build_views,_=renderer(state)
    previous=state['runs'].get(run_id)
    if previous and previous['status']=='passed':
        if previous['input_hash']!=input_hash or previous['capability']!=engine+':prepare':raise StateConflict('Prepare run ID belongs to another input/design/engine')
        store.verify_outputs(directory,previous['outputs']);entry=next(e for e in previous['outputs'] if e['path'].endswith('/prepared.json'))
        result=json.loads((directory/entry['path']).read_text(encoding='utf-8'))
        return {'stage':'prepare','status':'passed','reused':True,'task':state,'manifest':entry,'preview_confirmation':{'manifest_path':entry['path'],'manifest_sha256':entry['sha256'],'candidate_sha256':result['candidate']['sha256']}}
    if not previous:state=store.mutate(state['task_id'],state['revision'],'advance',{'stage':'preview'})
    receipt={'run_id':run_id,'capability':engine+':prepare','input_hash':input_hash,'status':'running','outputs':[]}
    state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
    job=directory/'preview'/(run_id+'-'+uuid4().hex[:8]);stage='build'
    try:
        job.mkdir(exist_ok=False)
        design=state['confirmations']['design']['data']
        extra={'variant':design_variant(state)} if 'variant' in design else {}
        generated=build_views(source,job/'views',synthetic=state['confirmations']['content']['data']['synthetic'],design=design['profile'],
                        hero_path=directory/design['hero']['path'] if design.get('hero') else None,**extra)
        if generated['source_sha256']!=inputs['source_sha256']:raise StateConflict('Source changed during generation')
        if design.get('hero') and generated['asset']['sha256']!=design['hero']['sha256']:raise StateConflict('Image changed during generation')
        if design.get('hero'):
            generated['asset']['rights_evidence']=design['hero']['rights']
            write_json(job/'views/manifest.json',generated)
        stage='browser';browser_check(job,data,theme,inputs['source_sha256'],design_variant(state))
        powerpoint_status=None
        if engine=='operations-metrics-joint':
            stage='powerpoint'
            from scripts.reports.joint_adapter import powerpoint_check
            powerpoint_check(job);powerpoint_status='passed'
        stage='package';candidate=job/'candidate.zip'
        with ZipFile(candidate,'x',compression=ZIP_DEFLATED) as archive:
            for name in ('deck.html','analysis.html','report.html','manifest.json'):archive.write(job/'views'/name,name)
            if engine=='operations-metrics-joint':
                for name in ('presentation.pptx','source.json','analysis.json','plan.json'):archive.write(job/'views'/name,name)
            archive.writestr('使用说明.txt','打开 deck.html 演示、analysis.html 交互分析或 report.html 阅读。保持四个文件位于同一目录；浏览器打印不代表PDF排版验收。数据与设计版本见manifest.json。')
        with ZipFile(candidate) as archive:
            if archive.testzip() is not None:raise ValueError('Candidate ZIP read-back failed')
            for file in generated['files']:
                if hashlib.sha256(archive.read(file['path'])).hexdigest()!=file['sha256']:raise ValueError('ZIP content differs from browser-verified HTML')
        if compose(store,state)[-1]!=inputs:raise StateConflict('Source/design/engine changed while preparing')
        paths=[p for p in job.rglob('*') if p.is_file()]
        result={'schema_version':1,'engine':engine,'task_id':state['task_id'],'run_id':run_id,'input_hash':input_hash,
                **inputs,'browser_status':'passed','powerpoint_status':powerpoint_status,'candidate':output_entry(directory,candidate),'files':[output_entry(directory,p) for p in paths],
                'limitations':['explicit count or typed amount/ratio slice only','browser checks are not visual approval or WorkBuddy acceptance']}
        path=job/'prepared.json';write_json(path,result);entry=output_entry(directory,path)
        receipt.update(status='passed',outputs=[*result['files'],entry]);state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
        return {'stage':'prepare','status':'passed','task':state,'manifest':entry,'preview_confirmation':{'manifest_path':entry['path'],'manifest_sha256':entry['sha256'],'candidate_sha256':result['candidate']['sha256']}}
    except Exception as error:
        receipt.update(status='failed',error=stage+': '+type(error).__name__+': '+str(error))
        if job.is_dir():write_json(job/'failure.json',{'stage':stage,'error':receipt['error']})
        try:store.mutate(state['task_id'],state['revision'],'record-run',receipt)
        except StateConflict:pass
        raise

def generate(store,state,run_id):
    validate_run_id(run_id);directory,source,data,theme,inputs=compose(store,state)
    engine=state['confirmations']['content']['data']['engine']
    prepared=approved_manifest(store,state)
    if prepared['input_hash']!=fingerprint(inputs):raise StateConflict('Content/design/engine changed; prepare and confirm again')
    preview=state['confirmations']['preview']['data'];approved_sha=preview['candidate_sha256']
    input_hash=fingerprint({'prepared':preview['manifest_sha256'],'input_hash':prepared['input_hash']})
    previous=state['runs'].get(run_id);output=local(directory,'content/'+run_id+'.zip','content')
    if previous and previous['status']=='passed':
        if previous['capability']!=engine+':generate' or previous['input_hash']!=input_hash:raise StateConflict('Final run ID belongs to another delivery')
        store.verify_outputs(directory,previous['outputs']);return {'stage':'generate','status':'passed','reused':True,'task':state,'output':str(output),'sha256':approved_sha}
    if not previous:state=store.mutate(state['task_id'],state['revision'],'advance',{'stage':'generation'})
    receipt={'run_id':run_id,'capability':engine+':generate','input_hash':input_hash,'status':'running','outputs':[]}
    state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
    try:
        if output.exists() and digest(output)!=approved_sha:raise FileExistsError('Different final file exists; preserve it and use a new run ID')
        if not output.exists():
            with tempfile.NamedTemporaryFile(dir=output.parent,suffix='.zip',delete=False) as stream:temporary=Path(stream.name)
            try:
                shutil.copyfile(directory/prepared['candidate']['path'],temporary)
                if digest(temporary)!=approved_sha:raise StateConflict('Copied ZIP differs from the fixed approved SHA')
                os.link(temporary,output) # Atomic no-clobber publication on this task volume.
            finally:temporary.unlink(missing_ok=True)
        if digest(output)!=approved_sha:raise StateConflict('Final bundle differs from approved ZIP SHA')
        receipt.update(status='passed',outputs=[output_entry(directory,output),{'path':preview['manifest_path'],'sha256':preview['manifest_sha256']}])
        state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
        return {'stage':'generate','status':'passed','task':state,'output':str(output),'sha256':approved_sha,'same_as_preview':True}
    except Exception as error:
        receipt.update(status='failed',error=type(error).__name__+': '+str(error))
        try:store.mutate(state['task_id'],state['revision'],'record-run',receipt)
        except StateConflict:pass
        raise

def joint_quality(store,state,run_id):
    validate_run_id(run_id)
    if state['confirmations'].get('content',{}).get('data',{}).get('engine')!='operations-metrics-joint':raise ValueError('Joint QA requires the explicit joint engine')
    directory,_,_,_,inputs=compose(store,state);prepared=approved_manifest(store,state)
    if prepared['input_hash']!=fingerprint(inputs):raise StateConflict('Prepare again after source or code drift')
    preview=state['confirmations']['preview']['data'];approved=preview['candidate_sha256'];binding={'path':preview['manifest_path'],'sha256':preview['manifest_sha256']}
    runs=[r for r in state['runs'].values() if r.get('capability')=='operations-metrics-joint:generate' and r.get('status')=='passed' and binding in r.get('outputs',[])]
    if not runs:raise ValueError('Generate the approved joint package before QA')
    for run in runs:store.verify_outputs(directory,run['outputs'])
    if not any(o['sha256']==approved and o['path'].startswith('content/') and o['path'].endswith('.zip') for r in runs for o in r['outputs']):raise ValueError('No generated copy of fixed approved ZIP')
    checks={kind:next(e for e in prepared['files'] if e['path'].endswith(suffix)) for kind,suffix in [('html','/browser/result.json'),('pptx','/powerpoint/readback.json')]}
    path=local(directory,'qa/'+run_id+'.json','qa')
    report={'stage':'joint_delivery_qa','status':'passed','approved_zip_sha256':approved,'checks':checks,'visual':'complete preview confirmation is required separately; not inferred from automated checks','host_acceptance':False,'synthetic_fixture':state['confirmations']['content']['data']['synthetic']}
    if path.exists():
        if json.loads(path.read_bytes())!=report:raise FileExistsError('Preserve different QA evidence')
    else:write_json(path,report)
    receipt={'run_id':run_id,'capability':'operations-metrics-joint:qa','input_hash':fingerprint({'approved':approved,'inputs':inputs}),'status':'passed','gate':'qa','outputs':[output_entry(directory,path),*checks.values()]}
    state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
    return {'stage':'qa','status':'passed','task':state,'report':output_entry(directory,path)}

def main():
    sys.stdout.reconfigure(encoding='utf-8');parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['inspect','prepare','generate','qa']);parser.add_argument('--workspace',type=Path,default=ROOT/'projects');parser.add_argument('--task-id',required=True);parser.add_argument('--expected-revision',type=int);parser.add_argument('--run-id');args=parser.parse_args()
    try:
        store=TaskStore(args.workspace);state=store.read(args.task_id)
        if args.action=='inspect':
            _,_,data,theme,inputs=compose(store,state);result={'status':'passed','stage':'inspect','records':len(data['rows']),'design':theme,'input_hash':fingerprint(inputs),'approval':False}
            if state['confirmations']['content']['data']['engine']=='operations-metrics-joint':
                from scripts.reports.story_model import supported
                result['recommended_variant']='budget-story-v1' if supported(data) and len(data['title'])<=48 else None
                result['selected_variant']=design_variant(state)
                result['recommendation_requires_design_confirmation']=True
        else:
            if state['revision']!=args.expected_revision:raise StateConflict('Revision changed; resume before retrying')
            if not args.run_id:raise ValueError('A run ID is required')
            result={'prepare':prepare,'generate':generate,'qa':joint_quality}[args.action](store,state,args.run_id)
        print(json.dumps(result,ensure_ascii=False));return 0
    except Exception as error:
        print(json.dumps({'stage':args.action,'status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));return 1

if __name__=='__main__':raise SystemExit(main())
