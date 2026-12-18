"""Build a movable, offline employee showcase from an explicit rights-reviewed manifest."""
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED
from zoneinfo import ZoneInfo
from PIL import Image
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[2]
KINDS = {'pptx', 'html', 'component', 'reference', 'ppt_reference'}


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def bounded(path):
    original = Path(path).absolute()
    for part in (original, *original.parents):
        if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()):
            raise ValueError('Linked paths are unsupported')
        if part == ROOT:
            break
    if not original.resolve().is_relative_to(ROOT):
        raise ValueError('Select an explicit resource inside this project')
    return original.resolve()


def entry(value):
    if not isinstance(value, dict) or set(value) != {'path', 'sha256'}:
        raise ValueError('File requires a path and exact SHA')
    name = value['path']
    pure = PurePosixPath(name)
    if pure.is_absolute() or pure.as_posix() != name or '..' in pure.parts or '\\' in name or ':' in name:
        raise ValueError('Use a canonical project-relative path')
    source = bounded(ROOT / name)
    if not source.is_file() or source.stat().st_size > 64 * 1024 * 1024 or sha(source) != value['sha256']:
        raise ValueError('Resource is missing, oversized or changed: ' + name)
    return source


def text(value, limit=1200):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError('Use bounded nonempty text')
    return value


def image_file(value):
    path = entry(value)
    with Image.open(path) as image:
        if image.format not in ('PNG','JPEG','WEBP') or image.width * image.height > 25_000_000:
            raise ValueError('Preview must be a bounded raster image')
    return path


def export_image(value, target):
    with Image.open(entry(value)) as image:
        img = image.convert('RGB')
        img.thumbnail((1600, 1000))
        img.save(target, quality=88, optimize=True)


def validate(spec):
    if not isinstance(spec, dict) or set(spec) - {'source_libraries','include_official_examples','official_previews','browse_libraries'} != {'schema_version', 'title', 'assets', 'licenses', 'tool_package'} or spec['schema_version'] != 1:
        raise ValueError('Invalid employee manifest')
    if type(spec.get('include_official_examples', False)) is not bool:
        raise ValueError('Official examples flag must be boolean')
    if type(spec.get('browse_libraries', False)) is not bool:
        raise ValueError('Library browsing flag must be boolean')
    text(spec['title'], 100)
    if not isinstance(spec['assets'], list) or not spec['assets'] or len(spec['assets']) > 500:
        raise ValueError('Use 1—500 explicit asset groups')
    ids, files, whole_sources = set(), [], set()
    for asset in spec['assets']:
        if set(asset) - {'bundle', 'variant_kind'} != {'id', 'name', 'kind', 'description', 'styles', 'industries', 'scenarios', 'license', 'attribution',
                          'redistribution', 'private', 'status', 'source_url', 'total_pages', 'variants', 'evidence'}:
            raise ValueError('Unknown or missing asset field')
        if not re.fullmatch('[a-z][a-z0-9-]{0,70}', str(asset['id'])) or asset['id'] in ids:
            raise ValueError('Asset ID is invalid or repeated')
        ids.add(asset['id'])
        if asset.get('variant_kind', 'color') not in ('color', 'style_and_color'):
            raise ValueError('Declare colorways or explicitly shared style-and-color layouts')
        if asset['private'] is not False or asset['redistribution'] != 'allowed_with_attribution':
            raise ValueError('Private or nonredistributable resource cannot enter the employee ZIP')
        if asset['kind'] not in KINDS or type(asset['total_pages']) is not int or not 1 <= asset['total_pages'] <= 100:
            raise ValueError('Unsupported kind or page count')
        if 'bundle' in asset and (asset['kind'] != 'html' or not re.fullmatch('[a-z][a-z0-9-]{0,60}', str(asset['bundle']))):
            raise ValueError('HTML navigation bundle requires an explicit stable group')
        for key in ('name', 'description', 'license', 'attribution', 'status'):
            text(asset[key])
        for key in ('styles', 'industries', 'scenarios'):
            if not isinstance(asset[key], list) or not asset[key] or len(asset[key]) > 20:
                raise ValueError('Explicit classification is required')
            for label in asset[key]:
                text(label, 80)
        if asset['source_url']:
            url = urlsplit(asset['source_url'])
            if url.scheme != 'https' or not url.netloc or url.username or url.password:
                raise ValueError('External sources must be explicit public HTTPS links')
        files.append(entry(asset['evidence']))
        if not isinstance(asset['variants'], list) or not 1 <= len(asset['variants']) <= 32:
            raise ValueError('Declare actual source variants')
        keys, source_shas = set(), set()
        for variant in asset['variants']:
            if set(variant) != {'id', 'label', 'color', 'file', 'previews', 'page_labels'}:
                raise ValueError('Invalid variant fields')
            if not re.fullmatch('[a-z][a-z0-9-]{0,70}', str(variant['id'])) or variant['id'] in keys:
                raise ValueError('Variant ID is invalid or repeated')
            keys.add(variant['id']); text(variant['label'], 80)
            if variant['color'] is not None and not re.fullmatch('#[0-9A-Fa-f]{6}', variant['color']):
                raise ValueError('Color must identify an actual declared version')
            if len(asset['variants']) > 1 and not variant['file']:
                raise ValueError('A colorway requires an actual source file')
            if variant['file']:
                source = entry(variant['file']); files.append(source)
                if source.suffix.lower() not in ('.pptx', '.html'):
                    raise ValueError('Only native PPTX or reviewed HTML can be downloaded')
                if asset['kind'] in ('pptx', 'component') and source.suffix.lower() != '.pptx':
                    raise ValueError('Native templates require actual PPTX sources')
                if asset['kind'] == 'html' and source.suffix.lower() != '.html':
                    raise ValueError('HTML delivery requires an actual HTML source')
                if variant['file']['sha256'] in source_shas:
                    raise ValueError('Same source file cannot masquerade as another colorway')
                source_shas.add(variant['file']['sha256'])
                if asset['kind'] == 'pptx':
                    if variant['file']['sha256'] in whole_sources:
                        raise ValueError('Same PPTX source cannot inflate independent template counts')
                    whole_sources.add(variant['file']['sha256'])
                    audit = load_module('employee_source_audit', ROOT/'scripts/employee_portal/source_audit.py').inspect_pptx(source)
                    if audit['image_only_pages'] == audit['pages']:
                        raise ValueError('Flattened picture decks cannot masquerade as editable PPT templates')
            if not 1 <= len(variant['previews']) <= 100 or len(variant['page_labels']) != len(variant['previews']):
                raise ValueError('Preview labels must bind actual saved pages')
            for label in variant['page_labels']:
                text(label, 100)
            for preview in variant['previews']:
                path = entry(preview); files.append(path)
                with Image.open(path) as image:
                    if image.width * image.height > 25000000:
                        raise ValueError('Bound preview pixels')
        if asset['kind'] in ('reference', 'ppt_reference') and any(v['file'] for v in asset['variants']):
            raise ValueError('A design reference cannot be offered as an adapted downloadable template')
    for license_file in spec['licenses']:
        files.append(entry(license_file))
    if not spec['licenses']:
        raise ValueError('Keep actual license text')
    if spec['tool_package']:
        package = entry(spec['tool_package']); files.append(package)
        if package.suffix.lower() != '.zip':
            raise ValueError('Tool package must be an explicitly verified ZIP')
        load_module('employee_tool_verify', ROOT/'packaging/workbuddy/build.py').verify(package)
    sources = spec.get('source_libraries', [])
    if not isinstance(sources, list) or len(sources) > 12:
        raise ValueError('Use a small explicit source library registry')
    source_ids = set()
    for library in sources:
        if set(library) != {'id','name','kind','license','attribution','count','commit','source_url','status','archive'}:
            raise ValueError('Unknown source library fields')
        if not re.fullmatch('[a-z][a-z0-9-]{0,70}', str(library['id'])) or library['id'] in source_ids:
            raise ValueError('Invalid source library ID')
        source_ids.add(library['id'])
        for key in ('name','license','attribution','status'):
            text(library[key])
        if library['kind'] not in ('pptx','html','catalog') or type(library['count']) is not int or not 1 <= library['count'] <= 5000:
            raise ValueError('Bounded source count required')
        if not re.fullmatch('[a-f0-9]{40}', str(library['commit'])):
            raise ValueError('Source library needs a fixed commit')
        link = urlsplit(library['source_url'])
        if link.scheme != 'https' or not link.netloc or link.username or link.password:
            raise ValueError('Public HTTPS source link required')
        if library['archive']:
            path = entry(library['archive']); files.append(path)
            if path.suffix.lower() != '.zip':
                raise ValueError('Source library is a data-only ZIP')
            with ZipFile(path) as archive:
                members = archive.infolist()
                if len(members) > 10000 or sum(m.file_size for m in members) > 512*1024*1024:
                    raise ValueError('Source library exceeds bounded extraction size')
                for m in members:
                    p = PurePosixPath(m.filename)
                    if p.is_absolute() or '..' in p.parts or '\\' in m.filename or ':' in m.filename or (m.external_attr >> 16) & 0o170000 == 0o120000:
                        raise ValueError('Unsafe source archive member')
                    if not m.is_dir() and p.suffix.lower() not in ('.pptx','.html','.js','.json','.md','.txt'):
                        raise ValueError('Source archive is for reviewed template data only')
                suffix = {'pptx':'.pptx','html':'.html'}.get(library['kind'])
                if suffix and sum(m.filename.lower().endswith(suffix) for m in members) != library['count']:
                    raise ValueError('Source count differs from actual archive members')
    if spec.get('browse_libraries') and not {'slide-forge','beautiful-html'} <= {item['id'] for item in sources if item['archive']}:
        raise ValueError('Template browsing requires both reviewed original archives')
    originals = spec.get('official_previews', {})
    if not isinstance(originals, dict) or (originals and not spec.get('include_official_examples')):
        raise ValueError('Original previews require an enabled official catalogue')
    if originals:
        preview_module = load_module('employee_official_previews', ROOT/'scripts/employee_portal/official_examples.py')
        for identity, original in originals.items():
            if not isinstance(original, dict) or set(original) != {'license','license_url','credit','source_url','pages','labels'}:
                raise ValueError('Original preview requires rights, source and page metadata')
            if identity not in preview_module.PREVIEW_LICENSES or original['license'] != preview_module.PREVIEW_LICENSES[identity]:
                raise ValueError('Original preview source is not cleared for the shared library')
            for key in ('license_url','source_url'):
                parsed = urlsplit(text(original[key]))
                if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
                    raise ValueError('Preview provenance requires HTTPS links')
            text(original['credit'], 160)
            if not isinstance(original['pages'], list) or not isinstance(original['labels'], list) or len(original['pages']) != len(original['labels']) or not 2 <= len(original['pages']) <= 6:
                raise ValueError('Choose two to six labelled original preview images')
            for label, image in zip(original['labels'], original['pages']):
                text(label, 100)
                files.append(image_file(image))
            if len({value['sha256'] for value in original['pages']}) != len(original['pages']):
                raise ValueError('Original preview images must be distinct')
    if sum(p.stat().st_size for p in files) > 600 * 1024 * 1024:
        raise ValueError('Split an oversized employee library')


def build(manifest_path, output):
    manifest_path = bounded(manifest_path)
    raw = manifest_path.read_bytes(); spec = json.loads(raw)
    validate(spec)
    output = bounded(output)
    if output == ROOT / 'projects' or not output.is_relative_to(ROOT / 'projects') or output.exists() or Path(str(output)+'.zip').exists():
        raise ValueError('Use a new output directory below projects')
    output.mkdir(parents=True)
    assets, html_groups = [], {}
    for asset in spec['assets']:
        public = {k: v for k, v in asset.items() if k not in ('variants', 'evidence', 'private', 'redistribution')}
        public['evidence_sha256'] = asset['evidence']['sha256']; public['variants'] = []
        for variant in asset['variants']:
            target = output / 'assets' / asset['id'] / variant['id']; target.mkdir(parents=True)
            current = {'id': variant['id'], 'label': variant['label'], 'color': variant['color'], 'images': [],
                       'page_labels': variant['page_labels'], 'file': None, 'source_sha256': None, 'dimensions': None}
            if variant['file']:
                source = entry(variant['file']); name = 'template' + source.suffix.lower()
                source_target = target / name
                if asset.get('bundle'):
                    source_target = output / 'html' / asset['bundle'] / source.name
                    source_target.parent.mkdir(parents=True, exist_ok=True)
                    if source_target.exists():
                        raise ValueError('HTML bundle members must have unique names')
                    html_groups.setdefault(asset['bundle'], []).append(source_target)
                shutil.copyfile(source, source_target)
                if sha(source_target) != variant['file']['sha256']:
                    raise ValueError('Copied source SHA differs')
                current.update(file=source_target.relative_to(output).as_posix(), source_sha256=sha(source))
                if source.suffix.lower() == '.pptx':
                    prs = Presentation(source)
                    if len(prs.slides) != asset['total_pages']:
                        raise ValueError('Actual PPT page count differs from manifest')
                    current['dimensions'] = f'{prs.slide_width/360000:.2f} × {prs.slide_height/360000:.2f} cm'
            for i, preview in enumerate(variant['previews']):
                export_image(preview, target / f'page-{i+1}.jpg')
                current['images'].append((target / f'page-{i+1}.jpg').relative_to(output).as_posix())
            public['variants'].append(current)
        assets.append(public)
    for i, license_file in enumerate(spec['licenses']):
        destination = output / 'licenses' / f'{i+1}-LICENSE.txt'; destination.parent.mkdir(exist_ok=True)
        shutil.copyfile(entry(license_file), destination)
    for key, members in html_groups.items():
        package = output / 'html' / (key + '.zip')
        with ZipFile(package, 'x', ZIP_DEFLATED) as archive:
            for member in members:
                archive.write(member, member.name)
            for license_file in sorted((output / 'licenses').iterdir()):
                archive.write(license_file, 'licenses/' + license_file.name)
        for asset in assets:
            if asset.get('bundle') == key:
                for variant in asset['variants']:
                    variant['bundle_download'] = package.relative_to(output).as_posix()
    libraries = []
    for library in spec.get('source_libraries', []):
        item = {k:v for k,v in library.items() if k != 'archive'}
        item.update(archive=None, archive_sha256=None)
        if library['archive']:
            target = output/'开源原始库'/(library['id']+'.zip'); target.parent.mkdir(exist_ok=True)
            shutil.copyfile(entry(library['archive']), target)
            item.update(archive=target.relative_to(output).as_posix(), archive_sha256=sha(target))
        libraries.append(item)
    tool = None
    tool_metadata = None
    if spec['tool_package']:
        tool = output / 'AI工具' / 'PPT-Factory-Skill.zip'; tool.parent.mkdir()
        shutil.copyfile(entry(spec['tool_package']), tool)
        if sha(tool) != spec['tool_package']['sha256']:
            raise ValueError('Skill ZIP changed while copying')
        with ZipFile(tool) as archive:
            manifest = json.loads(archive.read('MANIFEST.json'))
            if manifest.get('release_status') != 'source_locked' or manifest.get('candidate_overlays'):
                raise ValueError('Employee tools require a fixed source package without overlays')
            tool_metadata = {'source_commit':manifest['source_commit'], 'sha256':sha(tool),
                             'startup':'AI工具/接续工具/employee_workspace.py'}
            for name in ('employee_workspace.py','build.py','verify_installation.py'):
                target = output/'AI工具/接续工具'/name; target.parent.mkdir(exist_ok=True)
                target.write_bytes(archive.read('factory/packaging/workbuddy/'+name))
        guide = ('# 第一次使用制作引擎\n\n模板首页是素材库，不是AI引擎。浏览和下载无需安装。\n\n'
                 '配套源码版本：'+tool_metadata['source_commit']+'\n\n工具ZIP SHA256：'+tool_metadata['sha256']+'\n\n'
                 '在 WorkBuddy 关联完整素材目录。复制制作指令后，明确让专家读取本说明并检查引擎版本。浏览器收藏不会传送源文件。\n\n'
                 '将已获准用于 AI 的实际 PPTX 放到关联文件夹，指定文件名或绝对路径。'
                 '保留母版时先在原稿副本中核对可继承对象；参考风格时可按真实内容重新设计全部页面。'
                 'Slidesgo 下载模板在 PowerPoint 手工套版，WorkBuddy 可根据自有资料独立生成文案、图表建议或新稿。\n\n'
                 '已有可用PPT-Factory工作区时，明确选择其根目录和Python，先只读检查。不要重复安装。\n\n'
                 '没有工作区时，用本机已有Python在AI工具目录执行以下命令，仅建立全新副本：\n\n'
                 '    python 接续工具/employee_workspace.py create --package PPT-Factory-Skill.zip --expected-sha256 '
                 +tool_metadata['sha256']+' --output ../制作工作区\n\n'
                 '真正制作根目录为“制作工作区/factory”，产物在factory/projects。已存在目标会拒绝，不能覆盖。\n\n'
                 '    python 接续工具/employee_workspace.py check --workspace ../制作工作区\n\n'
                 '缺依赖先列清单；如有本人已知可用Python和Node模块，可显式bind-runtime复用，不会安装。'
                 '否则先plan-install列出factory内的最小安装范围，征得本人同意后再执行。缺PowerPoint需单独处理。\n\n'
                 '源模板只读，复制进新任务inputs核对SHA。内容、设计、完整预览确认后再正式生成。'
                 '存在性ready不代表PowerPoint/视觉/真实宿主已通过。原始库与已验选编分开，不运行上游安装脚本。\n')
        (output/'AI工具/开始制作.md').write_text(guide, encoding='utf-8')
        tool = tool.relative_to(output).as_posix()
    official = []
    if spec.get('include_official_examples'):
        original_previews = {}
        for identity, item in spec.get('official_previews', {}).items():
            destination = output/'official-previews'/identity
            destination.mkdir(parents=True)
            saved = []
            for i, preview in enumerate(item['pages'], 1):
                jpeg = destination/f'page-{i}.jpg'
                export_image(preview, jpeg)
                saved.append(jpeg.relative_to(output).as_posix())
            original_previews[identity] = {**item, 'images': saved}
        official = load_module('employee_official_examples', ROOT/'scripts/employee_portal/official_examples.py').merge(assets, original_previews)
    browsable = []
    if spec.get('browse_libraries'):
        browsable = load_module('employee_library_catalog', ROOT/'scripts/employee_portal/library_catalog.py').expand(output, libraries, assets)
    load_module('employee_preview_color', ROOT/'scripts/employee_portal/preview_color.py').classify(output, assets + official + browsable)
    catalog = {'schema_version': 1, 'title': spec['title'], 'assets': assets + official + browsable, 'tool_package': tool,
               'tool_metadata':tool_metadata, 'source_libraries':libraries,
               'policy': 'offline_browsing_and_download; AI_generation_requires_existing_host_and_environment'}
    template = (ROOT / 'web/employee_portal/index.html').read_text(encoding='utf-8')
    encoded = json.dumps(catalog, ensure_ascii=False).replace('<', '\\u003c').replace('&', '\\u0026')
    if template.count('__CATALOG__') != 1:
        raise ValueError('Ambiguous portal template')
    (output / '开始使用.html').write_text(template.replace('__CATALOG__', encoded), encoding='utf-8')
    for name in ('app.css', 'app.js'):
        shutil.copyfile(ROOT / 'web/employee_portal' / name, output / name)
    (output / 'README.txt').write_text('解压整个目录后双击“开始使用.html”。浏览与本地下载无需安装。官网链接在主动打开时联网。官网原版预览、同源选编和本地同类案例均在卡片注明出处，许可见licenses和详情。AI制作依赖WorkBuddy/Codex及对应运行环境。保留完整目录。\n', encoding='utf-8')
    # Recheck the explicit input boundary; never scan personal library directories.
    if manifest_path.read_bytes() != raw:
        raise ValueError('Manifest changed during build')
    validate(spec)
    inventory = {p.relative_to(output).as_posix(): sha(p) for p in output.rglob('*') if p.is_file()}
    receipt = {'stage': 'employee_portal_build', 'timestamp': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
               'status': 'built_pending_browser_and_visual', 'groups': len(assets),
               'ppt_families': sum(a['kind'] == 'pptx' for a in assets),
               'ppt_colorway_files': sum(len(a['variants']) for a in assets if a['kind'] == 'pptx'),
               'html_deliveries': sum(a['kind'] == 'html' for a in assets),
               'html_references': sum(a['kind'] == 'reference' for a in assets),
               'ppt_visual_references': sum(a['kind'] == 'ppt_reference' for a in assets),
               'raw_source_libraries': len(libraries),
               'official_entries': len(official),
               'official_originals': sum(a.get('preview_origin') == 'original' for a in official),
               'indexed_ppt_scenarios': len(browsable),
               'indexed_ppt_files': sum(len(a['variants']) for a in browsable),
               'indexed_html_source_packages': sum(bool(a.get('original_archive')) for a in assets),
               'component_classes': sum(a['kind'] == 'component' for a in assets),
               'manifest_sha256': hashlib.sha256(raw).hexdigest(), 'build_tool_sha256': sha(Path(__file__)),
               'ui_source_sha256': {name: sha(ROOT/'web/employee_portal'/name) for name in ('index.html', 'app.css', 'app.js')},
               'files': inventory, 'private_materials': 'excluded_by_explicit_reviewed_allowlist',
               'host_acceptance': False, 'clean_receiving_pc': False}
    (output / 'PACKAGE.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if json.loads((output / 'PACKAGE.json').read_bytes()) != receipt:
        raise ValueError('Package inventory read-back failed')
    package = Path(str(output)+'.zip')
    if package.exists():
        raise FileExistsError('Preserve existing ZIP')
    with ZipFile(package, 'x', ZIP_DEFLATED) as archive:
        for p in sorted(output.rglob('*')):
            if p.is_file():
                archive.write(p, p.relative_to(output.parent).as_posix())
    with ZipFile(package) as archive:
        if archive.testzip() is not None:
            raise ValueError('ZIP read-back failed')
    return {k: v for k, v in receipt.items() if k != 'files'} | {'output': str(output), 'zip': str(package), 'zip_sha256': sha(package)}


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.manifest, args.output), ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'stage': 'employee_portal_build', 'status': 'failed', 'error_type': type(error).__name__, 'error': str(error)}, ensure_ascii=False))
        raise SystemExit(1)
