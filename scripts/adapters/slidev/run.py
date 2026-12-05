"""Controlled JSON -> local Slidev workspace -> separately labelled PPTX exports."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time
from urllib.request import urlopen
from zipfile import ZipFile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
THEMES = ROOT / 'config/slidev/themes.json'
NS = {'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
      'p': 'http://schemas.openxmlformats.org/presentationml/2006/main'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    assert json.loads(path.read_text(encoding='utf-8')) == value


def bounded(path):
    path = Path(path).resolve()
    if not any(path != base and path.is_relative_to(base) for base in (ROOT/'projects', ROOT/'tests/e2e/output')):
        raise ValueError('Choose a child directory inside projects or tests/e2e/output')
    return path


def runtime_info(runtime):
    runtime = Path(runtime).resolve()
    node = shutil.which('node')
    if not node: raise FileNotFoundError('Node.js is unavailable')
    version = subprocess.check_output([node,'--version'],text=True,timeout=10).strip().lstrip('v')
    if tuple(int(part) for part in version.split('.')[:3]) < (22,22,0):
        raise ValueError('Pinned Slidev requires Node >=22.22.0')
    package = runtime/'node_modules/@slidev/cli/package.json'
    manifest = json.loads(package.read_text(encoding='utf-8'))
    if manifest['version'] != '53.2.1':
        raise ValueError('Runtime does not match the reviewed CLI version 53.2.1')
    cli = runtime/'node_modules/@slidev/cli/bin/slidev.mjs'
    if not cli.is_file():
        raise FileNotFoundError(cli)
    return runtime, [node, str(cli)]


def text(value):
    if not isinstance(value, str) or len(value) > 8000 or '\x00' in value:
        raise ValueError('Expected bounded plain text')
    return html.escape(value).replace('{', '&#123;').replace('}', '&#125;')


def prepare(source, output, runtime):
    source = Path(source).resolve(); output = bounded(output)
    if output.exists():
        raise FileExistsError('Choose a new workspace')
    data = json.loads(source.read_text(encoding='utf-8'))
    if data.get('confirmed') is not True:
        raise ValueError('Content and theme must be confirmed')
    registry = json.loads(THEMES.read_text(encoding='utf-8'))
    theme = next((item for item in registry['themes'] if item['id'] == data.get('theme')), None)
    if not theme or theme['status'] != 'adapted':
        raise ValueError('Theme is discoverable but not adapted')
    runtime, node_command = runtime_info(runtime)
    theme_path = runtime/'node_modules'/theme['package']
    if json.loads((theme_path/'package.json').read_text(encoding='utf-8'))['version'] != theme['version']:
        raise ValueError('Theme version mismatch')
    slides = data.get('slides')
    if not isinstance(slides, list) or not 1 <= len(slides) <= 100:
        raise ValueError('Supply 1–100 slides')
    title = data.get('title', 'Presentation'); text(title)
    parts = ['---\ntheme: '+json.dumps(theme_path.as_posix())+'\ntitle: '+json.dumps(title, ensure_ascii=False)+
             '\nlayout: default\nbackground: "#ffffff"\ncolorSchema: light\nfonts:\n  sans: Microsoft YaHei\n  serif: Georgia\n  mono: Consolas\n  provider: none\n'+
             'favicon: "data:image/svg+xml,<svg xmlns=\'http://www.w3.org/2000/svg\'/>"\n'+
             'mcp: false\nremoteAssets: false\nmonaco: false\nrecord: false\n'+
             'drawings:\n  enabled: false\nexport:\n  withClicks: false\n---\n']
    for index, slide in enumerate(slides):
        if not isinstance(slide, dict) or set(slide)-{'title','body','notes','visual'}:
            raise ValueError('Only title, body, notes and the controlled visual enum are supported')
        if index: parts.append('\n---\nlayout: default\n---\n')
        parts.append('<h1>'+text(slide['title'])+'</h1>\n')
        body = slide.get('body', [])
        if not isinstance(body, list) or len(body) > 20:
            raise ValueError('Expected at most 20 plain text paragraphs')
        for paragraph in body: parts.append('<p>'+text(paragraph)+'</p>\n')
        visual = slide.get('visual','none')
        if visual not in ('none','gradient'): raise ValueError('Unknown visual preset')
        if visual == 'gradient':
            parts.append('<div style="width:400px;height:45px;background:linear-gradient(90deg,#2563eb,#16a34a);border-radius:8px"></div>\n')
        notes = slide.get('notes', ''); text(notes)
        parts.append('\n<!--\n'+notes.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('--','—')+'\n-->\n')
    output.mkdir(parents=True)
    # A Windows junction needs no elevated symlink privilege; no package is copied or installed here.
    subprocess.run([node_command[0],'-e',"require('node:fs').symlinkSync(process.argv[1],process.argv[2],process.platform==='win32'?'junction':'dir')",
                    str(runtime/'node_modules'),str(output/'node_modules')],check=True,capture_output=True,timeout=10)
    md = output/'slides.md'; md.write_text(''.join(parts), encoding='utf-8')
    config = output/'vite.config.mjs'
    config.write_text("export default {server:{host:'127.0.0.1',strictPort:true}};\n",encoding='utf-8')
    receipt = {'stage':'slidev_prepare', 'status':'ready', 'source':str(source), 'source_sha256':sha(source),
               'markdown_sha256':sha(md), 'theme':theme, 'runtime':str(runtime), 'pages':len(slides),
               'timestamp':datetime.now().astimezone().isoformat(), 'registry_sha256':sha(THEMES)}
    receipt['vite_config_sha256'] = sha(config)
    write(output/'prepare.json', receipt)
    return receipt


def verify(workspace):
    workspace = bounded(workspace)
    receipt = json.loads((workspace/'prepare.json').read_text(encoding='utf-8'))
    if receipt.get('stage') != 'slidev_prepare' or receipt.get('status') != 'ready':
        raise ValueError('A successful prepare receipt is required')
    if sha(workspace/'slides.md') != receipt['markdown_sha256'] or sha(receipt['source']) != receipt['source_sha256']:
        raise ValueError('Confirmed source or generated Markdown changed')
    if sha(THEMES) != receipt['registry_sha256']:
        raise ValueError('Theme registry changed; prepare again')
    if sha(workspace/'vite.config.mjs') != receipt['vite_config_sha256']:
        raise ValueError('Generated local server configuration changed')
    if (workspace/'node_modules').resolve() != (Path(receipt['runtime'])/'node_modules').resolve():
        raise ValueError('Runtime dependency link changed')
    return receipt, runtime_info(receipt['runtime'])[1]


@contextmanager
def serve(workspace):
    workspace = bounded(workspace)
    receipt, command = verify(workspace)
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',0)); port = probe.getsockname()[1]
    log = Path(workspace)/'server.log'
    with log.open('wb') as stream:
        command = [command[0],str(Path(__file__).with_name('serve.cjs')),receipt['runtime'],str(workspace/'slides.md'),str(port)]
        process = subprocess.Popen(command,
                                   cwd=receipt['runtime'], stdout=stream, stderr=subprocess.STDOUT)
        url = f'http://127.0.0.1:{port}'
        try:
            deadline = time.monotonic()+70
            while True:
                if process.poll() is not None: raise RuntimeError('Slidev exited; inspect server.log')
                try:
                    with urlopen(url, timeout=1) as response:
                        if response.status == 200: break
                except OSError:
                    if time.monotonic() > deadline: raise TimeoutError('Local Slidev startup timed out')
                    time.sleep(.25)
            yield url
        finally:
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=5)
            with socket.socket() as probe:
                released = probe.connect_ex(('127.0.0.1',port)) != 0
            write(Path(workspace)/'server-state.json', {'pid':process.pid,'port':port,'bind':'127.0.0.1',
                 'exit_code':process.returncode,'port_released':released})
            if not released: raise RuntimeError('Owned server port remains open')


def inspect_pptx(path):
    pages = []
    with ZipFile(path) as package:
        slide_names = sorted((n for n in package.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)),
                             key=lambda n:int(re.search(r'(\d+)\.xml',n).group(1)))
        for name in slide_names:
            root = ET.fromstring(package.read(name))
            pages.append({'part':name,'native_text_runs':len(root.findall('.//a:t',NS)),
                          'pictures':len(root.findall('.//p:pic',NS)), 'shapes':len(root.findall('.//p:sp',NS)),
                          'background_images':len(root.findall('.//p:bg//a:blip',NS)),
                          'text':[n.text or '' for n in root.findall('.//a:t',NS)]})
        notes = [n for n in package.namelist() if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml',n)]
    return {'pages':pages,'note_parts':len(notes),'sha256':sha(path)}


def export(workspace, mode, browser):
    if mode not in ('pptx','pptx-editable'): raise ValueError('Unsupported export format')
    receipt, command = verify(workspace)
    workspace = Path(workspace).resolve(); target = workspace/(mode+'.pptx')
    if target.exists(): raise FileExistsError(target)
    started = time.monotonic()
    command += ['export',str(workspace/'slides.md'),'--format',mode,'--output',str(target),
                '--with-clicks','false','--executable-path',str(browser),
                '--timeout','45000','--wait','500']
    try:
        result = subprocess.run(command,cwd=receipt['runtime'],capture_output=True,timeout=240,
                                env={**os.environ,'PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD':'1','CI':'true'})
    except subprocess.TimeoutExpired as error:
        (workspace/(mode+'.log')).write_bytes((error.stdout or b'')+b'\n'+(error.stderr or b''))
        write(workspace/(mode+'-report.json'),{'stage':'slidev_export','status':'failed','exit_code':124,
              'format':mode,'duration_seconds':round(time.monotonic()-started,3),'error_type':'TimeoutExpired',
              'partial_output_deliverable':False,'cleanup':'Review any remaining owned browser process before retrying'})
        raise
    (workspace/(mode+'.log')).write_bytes(result.stdout+b'\n'+result.stderr)
    evidence = {'stage':'slidev_export','format':mode,'exit_code':result.returncode,
                'duration_seconds':round(time.monotonic()-started,3),'command':command,
                'status':'failed','limitations':['Fonts are referenced, not embedded. Complex effects may rasterize; inspect log and object counts.']}
    if result.returncode == 0 and target.is_file():
        evidence.update(inspect_pptx(target)); evidence['status']='passed' if len(evidence['pages']) == receipt['pages'] else 'failed'
        if mode == 'pptx': evidence['editability']='slides_as_images'
        else: evidence['editability']='mixed_native_and_raster_check_each_page'
    write(workspace/(mode+'-report.json'),evidence)
    if evidence['status'] != 'passed': raise RuntimeError('Export failed; inspect format log/report')
    return evidence


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='operation',required=True)
    create=sub.add_parser('prepare');create.add_argument('--source',type=Path,required=True);create.add_argument('--output',type=Path,required=True);create.add_argument('--runtime',type=Path,required=True)
    emit=sub.add_parser('export');emit.add_argument('--workspace',type=Path,required=True);emit.add_argument('--format',choices=['pptx','pptx-editable'],required=True);emit.add_argument('--browser',type=Path,required=True)
    args=parser.parse_args()
    if args.operation=='prepare':result=prepare(args.source,args.output,args.runtime)
    else:result=export(args.workspace,args.format,args.browser)
    print(json.dumps(result,ensure_ascii=False))
