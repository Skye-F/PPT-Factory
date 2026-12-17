"""Read-only checks by default; explicitly selected project-local setup steps."""
import argparse
from datetime import datetime, timedelta, timezone
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]


def check(root=ROOT, python=None, node_modules=None):
    root=Path(root).resolve();python=str(python or sys.executable)
    env=dict(os.environ)
    if node_modules:env['PPT_FACTORY_NODE_MODULES']=str(Path(node_modules).resolve())
    process=subprocess.run([python,str(root/'scripts/doctor.py')],capture_output=True,text=True,encoding='utf-8',timeout=30,env=env)
    try: report=json.loads(process.stdout)
    except ValueError: report={'status':'failed','error':process.stderr[-1500:]}
    locks=json.loads((root/'config/skills-lock.json').read_text(encoding='utf-8'))
    missing=[s['name'] for s in locks if not (root/'.agents/skills'/s['name']/'SKILL.md').is_file()]
    extras={name:(root/path).is_file() for name,path in json.loads((root/'packaging/workbuddy/routes.json').read_text(encoding='utf-8'))['routes'].items()}
    needed=['jsonschema','python-pptx','pillow','lxml','openpyxl','tzdata']
    probe='import importlib.metadata,json;names='+repr(needed)+';d={};\nfor n in names:\n try:d[n]=importlib.metadata.version(n)\n except importlib.metadata.PackageNotFoundError:d[n]=None\nprint(json.dumps(d))'
    versions=subprocess.run([python,'-c',probe],capture_output=True,text=True,timeout=20,check=True)
    dependencies=json.loads(versions.stdout)
    status='ready' if report.get('status')=='ready' and all(extras.values()) and all(dependencies.values()) else 'incomplete'
    return {'stage':'workbuddy_environment','status':status,'timestamp':datetime.now(timezone(timedelta(hours=8))).isoformat(),
            'root':str(root),'python':python,'python_dependencies':dependencies,'missing_skills':missing,'routes':extras,
            'toolchain':report,'workbuddy_ui':'not_verified','changes':[],
            'readiness_scope':'core_toolchain_presence_not_real_render_or_all_optional_skills',
            'optional_skills_status':'incomplete' if missing else 'present',
            'next_action':'Use the explicit project-local installation plan only after approval' if status!='ready' else 'Run the selected workflow; disclose missing optional skills'}


def setup(component):
    if component=='base':
        if not (3,13) <= sys.version_info[:2] < (3,15):raise RuntimeError('Use existing Python 3.13 or 3.14; no global upgrade is performed')
        python=ROOT/'.venv/Scripts/python.exe'
        if not python.exists():subprocess.run([sys.executable,'-m','venv',str(ROOT/'.venv')],check=True)
        subprocess.run([str(python),'-m','pip','install','--only-binary=:all:','-r',str(Path(__file__).with_name('requirements-base.txt'))],check=True)
        subprocess.run([str(python),'-m','pip','check'],check=True)
    elif component=='skills':
        subprocess.run([sys.executable,str(ROOT/'install.py')],check=True)
    else:
        runtime=ROOT/'.runtime/node';config=ROOT/'config/runtime-paths.json'
        expected={'bundled_node_modules':str(runtime/'node_modules')}
        if config.exists() and json.loads(config.read_text(encoding='utf-8'))!=expected:
            raise FileExistsError('Preserve existing runtime-paths.json; reconcile paths explicitly before setup')
        runtime.mkdir(parents=True,exist_ok=True)
        for name in ['package.json','package-lock.json']:
            source=Path(__file__).parent/'runtime'/name;target=runtime/name
            if target.exists() and target.read_bytes()!=source.read_bytes():raise FileExistsError('Preserve existing runtime manifest')
            if not target.exists():shutil.copyfile(source,target)
        ignore=ROOT/'.runtime/.gitignore'
        if not ignore.exists():ignore.write_text('*\n!.gitignore\n',encoding='utf-8')
        subprocess.run([shutil.which('npm.cmd') or 'npm','ci','--prefix',str(runtime),'--ignore-scripts','--no-audit','--no-fund'],
                       env={**os.environ,'PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD':'1'},check=True)
        if not config.exists():config.write_text(json.dumps(expected,indent=2)+'\n',encoding='utf-8')
        assert json.loads(config.read_text(encoding='utf-8'))==expected
    return {'stage':'workbuddy_setup','component':component,'status':'completed','scope':str(ROOT)}


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('operation',choices=['check','base','skills','node']);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--python',type=Path);p.add_argument('--node-modules',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args()
    try:
        result=check(a.root,a.python,a.node_modules) if a.operation=='check' else setup(a.operation)
        if a.output:
            if a.output.exists():raise FileExistsError('Choose a new diagnostic output')
            a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False));raise SystemExit(0 if result['status'] in ('ready','completed') else 2)
    except Exception as error:
        print(json.dumps({'stage':'workbuddy_setup','status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));raise SystemExit(1)
