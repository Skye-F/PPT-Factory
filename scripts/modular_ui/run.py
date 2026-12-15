"""Explicit Modular UI prepare -> exact preview approval -> shared immutable final copy."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import re
import importlib.util

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from modular_ui.deck import compose,design_seed,ROOT,STYLE_ID
from modular_ui.showcase import inspect_pptx
from modular_ui.identities import normalize
from modular_ui.html_scene import render
sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'scripts/adapters'));sys.path.insert(0,str(ROOT/'scripts/workflow'))
from approved import digest,output_entry,write_json,validate_run_id,snapshot as task_snapshot,generate as generate_approved
from state import TaskStore,StateConflict,fingerprint
from doctor import inspect_environment
def preview_module(name):
    # The opt-in folder also has preview.py/html_scene.py; fixed-path loading avoids shadowing.
    spec=importlib.util.spec_from_file_location('pptfactory_preview_'+name,ROOT/'scripts/preview'/(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

run_worker=preview_module('powerpoint').run_worker
rendered_html=preview_module('html_scene').rendered_html


def snapshot(state,scene=None):
    return {**task_snapshot(state),'scene_fingerprint':fingerprint(scene if scene is not None else compose(state))}


def task_scope(store,state):
    directory=store.directory(state['task_id'])
    for path in [directory,*directory.parents]:
        if path==ROOT:break
        if path.is_symlink() or (hasattr(path,'is_junction') and path.is_junction()):raise ValueError('Linked task outputs are not supported')
    directory=directory.resolve()
    if not any(directory!=b and directory.is_relative_to(b) for b in (ROOT/'projects',ROOT/'tests/e2e/output')):raise ValueError('Modular outputs require an isolated project/test task')
    return directory


def prepare(store,state,run_id,html_only=False):
    validate_run_id(run_id);directory=task_scope(store,state);scene=compose(state)
    inputs=snapshot(state,scene);input_hash=fingerprint(inputs);request_hash=fingerprint({'inputs':input_hash,'html_only':html_only})
    previous=state['runs'].get(run_id)
    if previous and previous['status']=='passed':
        if previous['input_hash']!=request_hash or previous['capability']!='modular-ui:prepare':raise StateConflict('Run ID belongs to another input or capability')
        store.verify_outputs(directory,previous['outputs']);entry=next(p for p in previous['outputs'] if p['path'].endswith('/manifest.json'));manifest=json.loads((directory/entry['path']).read_text(encoding='utf-8'))
        return {'stage':'prepare','status':'passed','reused':True,'task':state,'manifest':entry,'preview_confirmation':{'manifest_path':entry['path'],'manifest_sha256':entry['sha256'],'candidate_sha256':manifest['candidate']['sha256']}}
    if not previous:state=store.mutate(state['task_id'],state['revision'],'advance',{'stage':'preview'})
    receipt={'run_id':run_id,'capability':'modular-ui:prepare','input_hash':request_hash,'status':'running','outputs':[]};state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
    job=directory/'preview'/(run_id+'-'+uuid4().hex[:8]);stage='write_scene'
    try:
        if not job.resolve().is_relative_to(directory/'preview'):raise ValueError('Preview path escaped the task')
        job.mkdir(parents=True,exist_ok=False);scene_path=job/'scene.json';write_json(scene_path,scene);preview=job/'preview.html';preview.write_text(render(scene,exploration=html_only),encoding='utf-8');candidate=job/'candidate.pptx'
        stage='native_candidate';environment=inspect_environment();package=environment['node']['packages']['pptxgenjs']
        if not package.get('available'):raise RuntimeError('Existing PptxGenJS unavailable; no automatic installation')
        result=subprocess.run([environment['node']['executable'],str(Path(__file__).with_name('native.cjs')),package['path'],str(scene_path),str(candidate)],capture_output=True,timeout=60);(job/'native.log').write_bytes(result.stdout+result.stderr)
        if result.returncode:raise RuntimeError('Native renderer failed; inspect native.log')
        stage='normalize_native_ids';write_json(job/'native-identities.json',normalize(candidate,scene))
        stage='native_readback';objects=inspect_pptx(candidate,scene);write_json(job/'objects.json',objects)
        paths=[scene_path,preview,candidate,job/'objects.json',job/'native.log',job/'native-identities.json'];render_status='not_run'
        if not html_only:
            stage='powerpoint_render';code,report=run_worker(candidate,job/'render')
            if code or report.get('status')!='passed' or report.get('slide_count')!=len(scene['slides']):raise RuntimeError('PowerPoint render failed: '+str(report.get('error',report.get('stage'))))
            over=[(p['slide'],m['object_path']) for p in report['slides'] for m in p['measurements'] if m['overflow']]
            if over:raise ValueError('PowerPoint text overflow must be resolved before approval: '+str(over))
            images=sorted((job/'render').glob('*.PNG'),key=lambda p:int(re.search(r'(\d+)\.PNG$',p.name,re.I).group(1)))
            if len(images)!=len(scene['slides']):raise ValueError('Rendered page count mismatch')
            actual=job/'actual.html';actual.write_text(rendered_html(images),encoding='utf-8');preview.write_text(render(scene,actual_preview='actual.html'),encoding='utf-8');paths+=images+[job/'render/readback.json',actual];render_status='passed'
        stage='record_prepare';manifest={'schema_version':1,'task_id':state['task_id'],'run_id':run_id,'input_hash':input_hash,'inputs':inputs,'scene_hash':digest(scene_path),'candidate':output_entry(directory,candidate),'render_status':render_status,'slide_count':len(scene['slides']),'mode':'modular-ui','engine':{'name':'PptxGenJS','version':package['version']},'files':[output_entry(directory,p) for p in paths]}
        path=job/'manifest.json';write_json(path,manifest);entry=output_entry(directory,path);receipt.update(status='passed',outputs=[*manifest['files'],entry]);state=store.mutate(state['task_id'],state['revision'],'record-run',receipt)
        return {'stage':'prepare','status':'passed','task':state,'manifest':entry,'preview_confirmation':{'manifest_path':entry['path'],'manifest_sha256':entry['sha256'],'candidate_sha256':manifest['candidate']['sha256']},'decisions':scene['decisions']}
    except Exception as error:
        receipt.update(status='failed',outputs=[],error=stage+': '+type(error).__name__+': '+str(error))
        if job.is_dir():write_json(job/'failure.json',{'stage':stage,'status':'failed','error':receipt['error']})
        try:store.mutate(state['task_id'],state['revision'],'record-run',receipt)
        except StateConflict:pass
        raise


def generate(store,state,run_id):
    task_scope(store,state)
    return generate_approved(store,state,run_id,compose=compose,snapshot_fn=snapshot,prepare_capability='modular-ui:prepare',generate_capability='modular-ui:generate')


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['inspect','prepare','generate']);parser.add_argument('--workspace',type=Path,default=ROOT/'projects');parser.add_argument('--task-id',required=True);parser.add_argument('--expected-revision',type=int);parser.add_argument('--run-id');parser.add_argument('--html-only',action='store_true');args=parser.parse_args()
    try:
        store=TaskStore(args.workspace);state=store.read(args.task_id);task_scope(store,state)
        if args.action=='inspect':
            seed,missing=design_seed(state['confirmations'].get('content',{}).get('data',{})['deck']);result={'stage':'inspect','status':'passed','style_id':STYLE_ID,'suggested_design':seed,'missing_assets':missing,'confirmation':'not_granted_by_inspection'}
        else:
            if state['revision']!=args.expected_revision:raise StateConflict('Revision changed; resume before retrying')
            if not args.run_id:raise ValueError('Mutating operations require a run ID')
            result=prepare(store,state,args.run_id,args.html_only) if args.action=='prepare' else generate(store,state,args.run_id)
        print(json.dumps(result,ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'stage':args.action,'status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));raise SystemExit(1)
