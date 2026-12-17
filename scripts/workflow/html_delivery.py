"""Narrow opt-in gates; generic HTML planning and both-format tasks stay protected."""
import hashlib,json
from pathlib import Path,PurePosixPath

def enabled(state):
    content_engine=state['confirmations'].get('content',{}).get('data',{}).get('engine')
    scope=(state['mode']=='html' and state.get('work_plan')=={'workflow':'html_report','output':'html'} and content_engine in ('operations-html','operations-metrics-html'))
    scope=scope or (state['mode']=='create' and state.get('work_plan')=={'workflow':'quick','output':'both'} and content_engine=='operations-metrics-joint')
    return (scope
            and state['confirmations'].get('design',{}).get('data',{}).get('engine')==content_engine)

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def snapshot(state):
    value={key:state[key] for key in ('mode','goal','audience','sources','selection')}
    value.update({key:state['confirmations'].get(key,{}).get('data') for key in ('content','design')})
    value.update({key:state[key] for key in ('work_plan','material_ledger') if key in state})
    return value

def local(directory,relative,folder):
    if not isinstance(relative,str):raise ValueError('Artifact path must be explicit text')
    p=PurePosixPath(relative)
    if p.is_absolute() or p.as_posix()!=relative or len(p.parts)<2 or p.parts[0]!=folder or '..' in p.parts or ':' in relative or '\\' in relative:
        raise ValueError('HTML artifact requires a canonical task '+folder+' path')
    current=directory
    for part in p.parts:
        current/=part
        if current.is_symlink() or (hasattr(current,'is_junction') and current.is_junction()):raise ValueError('Linked HTML artifacts are unsupported')
    if not current.resolve().is_relative_to((directory/folder).resolve()):raise ValueError('HTML artifact escaped its task')
    return current

def manifest(store,state):
    if not enabled(state):raise ValueError('Explicit matching supported HTML content and design are required')
    engine=state['confirmations']['content']['data']['engine']
    directory=store.directory(state['task_id'])
    preview=state['confirmations'].get('preview',{}).get('data',{})
    if set(preview)!={'manifest_path','manifest_sha256','candidate_sha256'}:raise ValueError('Confirm the exact HTML manifest and candidate ZIP after reviewing all forms')
    path=local(directory,preview['manifest_path'],'preview')
    if digest(path)!=preview['manifest_sha256']:raise ValueError('Confirmed HTML manifest changed')
    data=json.loads(path.read_text(encoding='utf-8'))
    receipt=state['runs'].get(data.get('run_id'),{})
    entry={'path':preview['manifest_path'],'sha256':preview['manifest_sha256']}
    if (data.get('engine')!=engine or data.get('task_id')!=state['task_id'] or data.get('browser_status')!='passed'
            or data.get('task_snapshot')!=snapshot(state)
            or receipt.get('status')!='passed' or receipt.get('capability')!=engine+':prepare'
            or entry not in receipt.get('outputs',[])):
        raise ValueError('HTML manifest is not bound to a successful registered prepare/browser run')
    store.verify_outputs(directory,receipt['outputs']);store.verify_outputs(directory,data['files'])
    if engine=='operations-metrics-joint' and (data.get('powerpoint_status')!='passed' or not any(f['path'].endswith('/views/presentation.pptx') for f in data['files'])):
        raise ValueError('Joint manifest requires registered browser and real PowerPoint verification')
    candidate=data['candidate'];local(directory,candidate['path'],'preview')
    store.verify_outputs(directory,[candidate])
    if candidate['sha256']!=preview['candidate_sha256']:raise ValueError('HTML candidate differs from the approved ZIP SHA')
    return data

def delivered(store,state):
    data=manifest(store,state);directory=store.directory(state['task_id'])
    engine=state['confirmations']['content']['data']['engine']
    approved=state['confirmations']['preview']['data']['candidate_sha256']
    runs=[r for r in state['runs'].values() if r.get('capability')==engine+':generate' and r.get('status')=='passed']
    # The current manifest entry is copied into the generate receipt, so another preview cannot reuse it.
    binding={'path':state['confirmations']['preview']['data']['manifest_path'],'sha256':state['confirmations']['preview']['data']['manifest_sha256']}
    for run in runs:
        outputs=run.get('outputs',[])
        if binding not in outputs:continue
        finals=[o for o in outputs if o['path'].startswith('content/') and o['path'].endswith('.zip') and o['sha256']==approved]
        if not finals:continue
        for item in finals:local(directory,item['path'],'content')
        store.verify_outputs(directory,outputs)
        if engine=='operations-metrics-joint':joint_qa(store,state,data,approved)
        return data
    raise ValueError('Current HTML preview has no exact-SHA generated delivery bundle')

def joint_qa(store,state,data,approved):
    from state import artifacts,context_hash,fingerprint
    directory=store.directory(state['task_id'])
    runs=[r for r in state['runs'].values() if r.get('gate')=='qa' and r.get('status')=='passed' and not r.get('invalidated') and r.get('capability')=='operations-metrics-joint:qa' and r.get('context_hash')==context_hash(state) and r.get('artifact_hash')==fingerprint(artifacts(state))]
    for run in runs:
        store.verify_outputs(directory,run['outputs'])
        for entry in run['outputs']:
            if not entry['path'].startswith('qa/') or not entry['path'].endswith('.json'):continue
            report=json.loads((directory/entry['path']).read_bytes())
            if report.get('stage')!='joint_delivery_qa' or report.get('approved_zip_sha256')!=approved or report.get('status')!='passed':continue
            checks=report.get('checks',{})
            if set(checks)!={'html','pptx'}:continue
            for kind in ('html','pptx'):
                evidence=checks[kind]
                if evidence not in run['outputs'] or evidence not in data['files']:raise ValueError('Joint QA evidence must belong to the current registered prepare')
                suffix='/browser/result.json' if kind=='html' else '/powerpoint/readback.json'
                if not evidence['path'].endswith(suffix):raise ValueError('Joint QA evidence belongs to the wrong format')
                check=json.loads((directory/evidence['path']).read_bytes())
                if check.get('status')!='passed':raise ValueError('Both actual format checks must pass')
                wanted=data['source_sha256'] if kind=='html' else next(f['sha256'] for f in data['files'] if f['path'].endswith('/views/presentation.pptx'))
                if check.get('source_sha256','').lower()!=wanted.lower():raise ValueError('Joint QA report source mismatch')
            return report
    raise ValueError('Current joint delivery needs both-format QA bound to the approved ZIP')
