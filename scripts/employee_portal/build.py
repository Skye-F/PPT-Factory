"""Build a movable, offline employee showcase from an explicit rights-reviewed manifest."""
import argparse
from datetime import datetime
import hashlib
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
KINDS = {'pptx', 'html', 'component', 'reference'}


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


def validate(spec):
    if not isinstance(spec, dict) or set(spec) != {'schema_version', 'title', 'assets', 'licenses', 'tool_package'} or spec['schema_version'] != 1:
        raise ValueError('Invalid employee manifest')
    text(spec['title'], 100)
    if not isinstance(spec['assets'], list) or not spec['assets'] or len(spec['assets']) > 500:
        raise ValueError('Use 1—500 explicit asset groups')
    ids, files, whole_sources = set(), [], set()
    for asset in spec['assets']:
        if set(asset) - {'bundle'} != {'id', 'name', 'kind', 'description', 'styles', 'industries', 'scenarios', 'license', 'attribution',
                          'redistribution', 'private', 'status', 'source_url', 'total_pages', 'variants', 'evidence'}:
            raise ValueError('Unknown or missing asset field')
        if not re.fullmatch('[a-z][a-z0-9-]{0,70}', str(asset['id'])) or asset['id'] in ids:
            raise ValueError('Asset ID is invalid or repeated')
        ids.add(asset['id'])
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
        if not isinstance(asset['variants'], list) or not 1 <= len(asset['variants']) <= 12:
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
            if not 1 <= len(variant['previews']) <= 100 or len(variant['page_labels']) != len(variant['previews']):
                raise ValueError('Preview labels must bind actual saved pages')
            for label in variant['page_labels']:
                text(label, 100)
            for preview in variant['previews']:
                path = entry(preview); files.append(path)
                with Image.open(path) as image:
                    if image.width * image.height > 25000000:
                        raise ValueError('Bound preview pixels')
        if asset['kind'] == 'reference' and any(v['file'] for v in asset['variants']):
            raise ValueError('A design reference cannot be offered as an adapted downloadable template')
    for license_file in spec['licenses']:
        files.append(entry(license_file))
    if not spec['licenses']:
        raise ValueError('Keep actual license text')
    if spec['tool_package']:
        package = entry(spec['tool_package']); files.append(package)
        if package.suffix.lower() != '.zip':
            raise ValueError('Tool package must be an explicitly verified ZIP')
    if sum(p.stat().st_size for p in files) > 600 * 1024 * 1024:
        raise ValueError('Split an oversized employee library')


def build(manifest_path, output):
    manifest_path = bounded(manifest_path)
    raw = manifest_path.read_bytes(); spec = json.loads(raw)
    validate(spec)
    output = bounded(output)
    if output == ROOT / 'projects' or not output.is_relative_to(ROOT / 'projects') or output.exists() or output.with_suffix('.zip').exists():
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
                source = entry(preview)
                with Image.open(source) as image:
                    img = image.convert('RGB'); img.thumbnail((1600, 1000))
                    img.save(target / f'page-{i+1}.jpg', quality=88, optimize=True)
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
    tool = None
    if spec['tool_package']:
        tool = output / 'AI工具' / 'PPT-Factory-Skill.zip'; tool.parent.mkdir()
        shutil.copyfile(entry(spec['tool_package']), tool)
        if sha(tool) != spec['tool_package']['sha256']:
            raise ValueError('Skill ZIP changed while copying')
        tool = tool.relative_to(output).as_posix()
    catalog = {'schema_version': 1, 'title': spec['title'], 'assets': assets, 'tool_package': tool,
               'policy': 'offline_browsing_and_download; AI_generation_requires_existing_host_and_environment'}
    template = (ROOT / 'web/employee_portal/index.html').read_text(encoding='utf-8')
    encoded = json.dumps(catalog, ensure_ascii=False).replace('<', '\\u003c').replace('&', '\\u0026')
    if template.count('__CATALOG__') != 1:
        raise ValueError('Ambiguous portal template')
    (output / '开始使用.html').write_text(template.replace('__CATALOG__', encoded), encoding='utf-8')
    for name in ('app.css', 'app.js'):
        shutil.copyfile(ROOT / 'web/employee_portal' / name, output / name)
    (output / 'README.txt').write_text('解压整个目录后双击“开始使用.html”。浏览/预览/下载无需安装。AI制作需现有WorkBuddy/Codex与对应运行环境，不能只凭此页面自动生成。私人材料不要上传。所有样例为合成或占位；许可见licenses和详情。保留完整目录，不只拷贝HTML。\n', encoding='utf-8')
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
               'component_classes': sum(a['kind'] == 'component' for a in assets),
               'manifest_sha256': hashlib.sha256(raw).hexdigest(), 'build_tool_sha256': sha(Path(__file__)),
               'ui_source_sha256': {name: sha(ROOT/'web/employee_portal'/name) for name in ('index.html', 'app.css', 'app.js')},
               'files': inventory, 'private_materials': 'excluded_by_explicit_reviewed_allowlist',
               'host_acceptance': False, 'clean_receiving_pc': False}
    (output / 'PACKAGE.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if json.loads((output / 'PACKAGE.json').read_bytes()) != receipt:
        raise ValueError('Package inventory read-back failed')
    package = output.with_suffix('.zip')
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
