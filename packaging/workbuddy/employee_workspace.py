"""Create an explicit fixed-source working copy, without changing installed Skills or installing."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
from zipfile import ZipFile


def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat()


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def regular(path):
    path=Path(path).absolute()
    for part in (path,*path.parents):
        if part.is_symlink() or (hasattr(part,'is_junction') and part.is_junction()):
            raise ValueError('Use ordinary paths, not linked directories')
    return path


def module(name):
    spec=importlib.util.spec_from_file_location('employee_'+name,Path(__file__).with_name(name+'.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


def write(path,value):
    with path.open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    if json.loads(path.read_bytes())!=value:
        raise ValueError('Read-back mismatch')


def create(package,expected_sha256,output):
    package=regular(package);output=regular(output)
    if not re.fullmatch('[a-f0-9]{64}',expected_sha256) or sha(package)!=expected_sha256:
        raise ValueError('Verify the full trusted tool ZIP SHA before creating a workspace')
    if output==output.parent or output.exists() or not output.parent.is_dir():
        raise FileExistsError('Choose a new workspace under an existing parent; preserve old directories')
    with ZipFile(package) as archive:
        entries=archive.infolist()
        if len(entries)>10000 or sum(i.file_size for i in entries)>256*1024*1024:
            raise ValueError('Tool package exceeds bounded limits')
        if any(stat.S_ISLNK(i.external_attr>>16) for i in entries):
            raise ValueError('Linked ZIP entries are unsupported')
        report=module('build').verify(package)
        manifest=json.loads(archive.read('MANIFEST.json'))
        if manifest.get('release_status')!='source_locked' or manifest.get('candidate_overlays'):
            raise ValueError('Use a fixed source package without worktree overlays')
        required={'factory/config/delivery-status.json','factory/scripts/doctor.py','factory/packaging/workbuddy/bootstrap.py',
                  'factory/packaging/workbuddy/employee_workspace.py','factory/scripts/workflow/state.py'}
        if not required<=set(archive.namelist()):
            raise ValueError('Package is too old for the employee workspace route; do not use the installed f917464 copy')
        output.mkdir()
        for entry in entries:
            destination=output/entry.filename
            if entry.is_dir():
                destination.mkdir(parents=True,exist_ok=True)
            else:
                destination.parent.mkdir(parents=True,exist_ok=True)
                with destination.open('xb') as stream:
                    stream.write(archive.read(entry))
    integrity=module('verify_installation').inspect(output,report['source_commit'],sha(output/'MANIFEST.json'))
    if integrity['status']!='verified':
        raise ValueError('Extracted tool files did not pass integrity verification')
    (output/'factory/projects').mkdir(exist_ok=False)
    receipt={'schema_version':1,'stage':'employee_workspace_create','status':'created_not_environment_ready',
             'timestamp':now(),'source_commit':report['source_commit'],'package_sha256':expected_sha256,
             'engine_root':'factory','task_root':'factory/projects','environment':'not_checked',
             'installed_skill_changed':False,'installation_performed':False,'host_acceptance':False}
    write(output/'WORKSPACE.json',receipt)
    guide=('本次制作根目录：'+str(output/'factory')+'\n素材网页目录与制作根目录分别关联；只读源模板，工作副本及产物存入这里的projects。\n'
           +'请显式使用本目录的工厂引擎，源码'+report['source_commit']+'，不要调用旧的已安装f917464副本。\n'
           +'首次只读诊断环境；缺依赖先报告并等待项目本地安装授权，不自动安装或换引擎。\n')
    with (output/'开始制作.txt').open('x',encoding='utf-8') as stream:stream.write(guide)
    return {**receipt,'workspace':str(output),'execution_root':str(output/'factory'),'changes':['created_selected_new_workspace_only']}


def inspect(workspace,python=None,node_modules=None):
    workspace=regular(workspace)
    receipt=json.loads((workspace/'WORKSPACE.json').read_bytes())
    integrity=module('verify_installation').inspect(workspace,receipt['source_commit'])
    if integrity['status']!='verified':
        return {'stage':'employee_workspace_check','status':'incomplete','integrity':integrity,'changes':[]}
    factory=workspace/'factory';local_python=factory/'.venv/Scripts/python.exe'
    runtime=json.loads((workspace/'RUNTIME.json').read_bytes()) if (workspace/'RUNTIME.json').is_file() else {}
    selected=str(python or (local_python if local_python.is_file() else runtime.get('python') or sys.executable))
    command=[selected,str(factory/'packaging/workbuddy/bootstrap.py'),'check','--root',str(factory)]
    if node_modules:command+=['--node-modules',str(regular(node_modules))]
    process=subprocess.run(command,
                           capture_output=True,text=True,encoding='utf-8',timeout=60)
    try:environment=json.loads(process.stdout)
    except ValueError:environment={'status':'failed','error':process.stderr[-1500:]}
    return {'stage':'employee_workspace_check','timestamp':now(),'status':'ready' if process.returncode==0 and environment.get('status')=='ready' else 'incomplete',
            'execution_root':str(factory),'source_commit':receipt['source_commit'],'integrity':integrity,
            'environment':environment,'host_acceptance':False,'changes':[]}


def plan(workspace,python=None):
    workspace=regular(workspace);receipt=json.loads((workspace/'WORKSPACE.json').read_bytes());factory=workspace/'factory'
    selected=str(python or sys.executable);script=str(factory/'packaging/workbuddy/bootstrap.py')
    return {'stage':'employee_install_plan','timestamp':now(),'status':'approval_required_not_executed',
            'source_commit':receipt['source_commit'],'scope':[str(factory/'.venv'),str(factory/'.runtime/node'),str(factory/'config/runtime-paths.json')],
            'commands':[[selected,script,'base'],[str(factory/'.venv/Scripts/python.exe'),script,'node'],
                        [str(factory/'.venv/Scripts/python.exe'),script,'check','--root',str(factory)]],
            'sources':['https://pypi.org','https://registry.npmjs.org'],'global_changes':False,
            'installed_skill_changes':False,'optional_third_party_skills':'not_installed','changes':[]}


def bind(workspace,python,node_modules):
    workspace=regular(workspace);python=regular(python);node_modules=regular(node_modules)
    if not python.is_file() or not node_modules.is_dir():
        raise ValueError('Select an existing interpreter and existing Node module directory')
    config=workspace/'factory/config/runtime-paths.json';runtime=workspace/'RUNTIME.json'
    if config.exists() or runtime.exists():
        raise FileExistsError('Preserve the existing runtime binding; use check or a new workspace')
    result=inspect(workspace,python,node_modules)
    if result['status']!='ready':
        raise ValueError('Selected existing runtimes are not ready; inspect missing components first')
    write(config,{'bundled_node_modules':str(node_modules)})
    value={'schema_version':1,'python':str(python),'node_modules':str(node_modules),
           'timestamp':now(),'installation_performed':False,'scope':'this_working_copy_only'}
    write(runtime,value)
    confirmed=inspect(workspace)
    if confirmed['status']!='ready':
        raise ValueError('Persisted runtime binding failed read-back check; preserve diagnostics')
    return {'stage':'employee_runtime_bind','status':'ready_presence_only','source_commit':confirmed['source_commit'],
            'runtime':value,'changes':['new_local_runtime_binding_only'],'host_acceptance':False}


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='operation',required=True)
    c=sub.add_parser('create');c.add_argument('--package',type=Path,required=True);c.add_argument('--expected-sha256',required=True);c.add_argument('--output',type=Path,required=True)
    for name in ('check','plan-install'):
        command=sub.add_parser(name);command.add_argument('--workspace',type=Path,required=True);command.add_argument('--python',type=Path)
        if name=='check':command.add_argument('--node-modules',type=Path)
    b=sub.add_parser('bind-runtime');b.add_argument('--workspace',type=Path,required=True);b.add_argument('--python',type=Path,required=True);b.add_argument('--node-modules',type=Path,required=True)
    a=p.parse_args()
    try:
        result=create(a.package,a.expected_sha256,a.output) if a.operation=='create' else inspect(a.workspace,a.python,a.node_modules) if a.operation=='check' else bind(a.workspace,a.python,a.node_modules) if a.operation=='bind-runtime' else plan(a.workspace,a.python)
        print(json.dumps(result,ensure_ascii=False));raise SystemExit(2 if result['status']=='incomplete' else 0)
    except Exception as error:
        print(json.dumps({'stage':'employee_workspace','status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));raise SystemExit(1)
