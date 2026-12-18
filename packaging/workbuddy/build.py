"""Build an auditable Skill ZIP from a fixed public Git commit, never from projects/."""
import argparse
import hashlib
import io
import json
from pathlib import Path,PurePosixPath
import re
import subprocess
import sys
from zipfile import ZipFile,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[2]
PREFIXES=('scripts/','config/','schemas/','web/','tests/fixtures/public/','tests/e2e/','packaging/workbuddy/','.agents/skills/')
TOP={'install.py','smoke.py','LICENSE','THIRD_PARTY_NOTICES.md','README.md','AGENTS.md'}
PUBLIC_DOCS={'docs/'+name for name in ('2.0-intake.md','2.0-html-reports.md','2.0-metric-reports.md','2.0-joint-preview.md','2.0-joint-delivery.md','2.0-budget-story.md','2.0-delivery-retest.md','2.0-metric-localization.md','workbuddy-first-release.md')}
PUBLIC_DOCS.update({'docs/2.0-assets.md','docs/2.0-design-profile.md','docs/2.0-faceted-gallery.md'})
PUBLIC_DOCS.add('docs/workbuddy-receiver-runbook.md')
PUBLIC_DOCS.add('docs/employee-local-edition.md')
PUBLIC_DOCS.add('docs/employee-engine-startup.md')
PUBLIC_DOCS.add('docs/employee-template-sources.md')
PUBLIC_DOCS.add('docs/ppt-template-discovery.md')
# Exact public dependency closure; never include a user's gallery registry or templates.
PUBLIC_DESIGN={f'design-systems/modular-ui/{name}' for name in ('README.md','components.json','foundation.json','layouts.json','roadmap.json','theme.json')}
PUBLIC_DESIGN.add('examples/modular-ui/showcase/content.json')
PUBLIC_DESIGN.update({f'examples/modular-ui/assets/{name}' for name in ('interface.png','before.png','after.png','component-preview.mp4','provenance.json')})


def digest(data):return hashlib.sha256(data).hexdigest()


def public(path):
    p=PurePosixPath(path)
    if p.is_absolute() or '..' in p.parts or '\\' in path or ':' in path:return False
    if path=='config/runtime-paths.json' or any(n in p.parts for n in ('projects','.git','.venv','node_modules','__pycache__')):return False
    if path.startswith('tests/e2e/output/'):return False
    if path.startswith('packaging/workbuddy/releases/'):return False
    if path.endswith(('.pyc','.env','.pem','.key')):return False
    return path in TOP or path in PUBLIC_DOCS or path in PUBLIC_DESIGN or path.startswith(PREFIXES)


def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)


def verify(path):
    with ZipFile(path) as archive:
        names=archive.namelist()
        if len(names)!=len(set(names)):raise ValueError('Duplicate archive members')
        if 'MANIFEST.json' not in names or 'SKILL.md' not in names:raise ValueError('Skill entry/manifest is missing')
        for name in names:
            p=PurePosixPath(name)
            if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:raise ValueError('Unsafe archive member')
            if name.startswith('factory/') and not public(name[len('factory/'):]):raise ValueError('Private or unapproved member')
            if not name.startswith('factory/') and name not in ('SKILL.md','README.md','MANIFEST.json'):
                raise ValueError('Unexpected top-level member')
        manifest=json.loads(archive.read('MANIFEST.json'))
        if set(manifest['files']) != set(names)-{'MANIFEST.json'}:raise ValueError('Manifest membership mismatch')
        for name,expected in manifest['files'].items():
            if digest(archive.read(name))!=expected:raise ValueError('Archive integrity mismatch: '+name)
        if re.fullmatch('[a-f0-9]{40}',manifest['source_commit']) is None:raise ValueError('Missing immutable source commit')
    return {'stage':'workbuddy_package_verify','status':'passed','source_commit':manifest['source_commit'],
            'files':len(names),'sha256':digest(Path(path).read_bytes()),'workbuddy_ui':'not_verified'}


def build(output,ref='HEAD',candidate=False):
    output=Path(output).resolve()
    if output.exists() or output.with_suffix(output.suffix+'.sha256').exists():
        raise FileExistsError('Preserve the existing release package/checksum')
    if not any(output!=base and output.is_relative_to(base) for base in (ROOT/'projects',ROOT/'tests/e2e/output')):
        raise ValueError('Package output must be in a task or test directory')
    commit=git('rev-parse','--verify','--end-of-options',ref+'^{commit}').decode().strip()
    payload={}
    with ZipFile(io.BytesIO(git('-c','core.autocrlf=false','archive','--format=zip',commit))) as source:
        files=[n for n in source.namelist() if not n.endswith('/')]
        for name in files:
            if public(name):payload['factory/'+name]=source.read(name)
    overlays={}
    if candidate:
        candidates=[p for p in (ROOT/'packaging/workbuddy').rglob('*') if p.is_file()]
        candidates.append(ROOT/'config/guidance.json')
        for path in candidates:
            name=path.relative_to(ROOT).as_posix()
            if public(name):
                data=path.read_bytes();payload['factory/'+name]=data;overlays[name]=digest(data)
    templates=['SKILL.md','README.md']
    gateway={}
    for name in templates:
        source='packaging/workbuddy/'+name
        if candidate:
            data=(ROOT/source).read_bytes();gateway[name]={'source':'review_candidate_worktree','sha256':digest(data)}
        else:
            if source not in files:raise ValueError('Commit packaging files first, or explicitly select --candidate for a nonrelease test')
            data=git('show',commit+':'+source);gateway[name]={'source':commit+':'+source,'sha256':digest(data)}
        payload[name]=data
    manifest={'schema_version':1,'source_commit':commit,'gateway':gateway,'release_status':'candidate' if candidate else 'source_locked',
              'candidate_overlays':overlays,'host_acceptance':'pending_real_workbuddy_ui','files':{name:digest(data) for name,data in payload.items()}}
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('xb') as stream:
        with ZipFile(stream,'w',ZIP_DEFLATED) as archive:
            for name,data in sorted(payload.items()):archive.writestr(name,data)
            archive.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    report=verify(output)
    with output.with_suffix(output.suffix+'.sha256').open('x',encoding='utf-8') as stream:
        stream.write(report['sha256']+'  '+output.name+'\n')
    return {**report,'output':str(output),'release_status':manifest['release_status']}


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='operation',required=True)
    b=sub.add_parser('build');b.add_argument('--output',type=Path,required=True);b.add_argument('--ref',default='HEAD');b.add_argument('--candidate',action='store_true')
    v=sub.add_parser('verify');v.add_argument('--package',type=Path,required=True)
    a=p.parse_args()
    try:
        result=build(a.output,a.ref,a.candidate) if a.operation=='build' else verify(a.package)
        print(json.dumps(result,ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'stage':'workbuddy_package','status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));raise SystemExit(1)
