"""Bring a downloaded PPTX into a private task and draft content-driven layouts."""
import argparse
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
from catalog.auto_layout import plan
from catalog.ppt_discovery import read_catalog
from employee_portal.source_audit import inspect_pptx
from modular_ui.assets import local_path
from modular_ui.deck import design_seed
from modular_ui.palette import resolve
from modular_ui.template import palette_from_template


def write_json(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
    if json.loads(path.read_bytes()) != value:
        raise ValueError('Written plan did not match its read-back')


def import_template(source, output, source_id):
    catalogue = read_catalog()
    entry = next((row for row in catalogue['entries'] if row['id'] == source_id), None)
    if entry is None:
        raise ValueError('Select a source from the official catalog')
    if catalogue['providers'][entry['provider']].get('ai_use') == 'manual_only':
        raise ValueError('Use this provider in PowerPoint under its terms. For AI import, choose a template permitted for this use.')
    source = Path(source).absolute()
    if source.suffix.lower() != '.pptx' or not source.is_file() or source.stat().st_size > 64*1024*1024:
        raise ValueError('Choose one downloaded PPTX up to 64 MiB')
    output = local_path(str(output))
    if output.exists():
        raise FileExistsError('Choose a new folder for the private working copy')
    raw = source.read_bytes()
    report = inspect_pptx(raw)
    output.mkdir(parents=True)
    target = output/'source.pptx'
    with target.open('xb') as stream:
        stream.write(raw)
    if target.read_bytes() != raw:
        raise ValueError('Imported source bytes differ')
    with ZipFile(target) as archive:
        themes = sorted(name for name in archive.namelist() if re.fullmatch(r'ppt/theme/theme\d+\.xml', name))
    receipt = {'stage': 'template_import', 'source': entry, 'private': True,
               'template': target.relative_to(ROOT).as_posix(), 'sha256': report['source_sha256'],
               'pages': report['pages'], 'editable_text_runs': report['editable_text_runs'],
               'image_only_pages': report['image_only_pages'], 'inner_structure_sha256': report['inner_structure_sha256'],
               'themes': themes, 'approval': False}
    write_json(output/'template-import.json', receipt)
    return receipt


VISUAL_BRIEFS = {
    'software': '用实际界面截图，局部放大或加操作标注。缺截图时先留明确占位。',
    'comparison': '用同口径的真实前后素材或可比较的数据，说明条件差异。',
    'full-result': '成果、实物或作品以实拍和原件为先。只需要概念表达时，可提供单独标记的示意插画。',
    'data': '使用可追溯数据并标注来源。区分比较、趋势与构成，按数据关系选择原生图表。',
    'knowledge': '根据内容用流程、关系图或短文字。图标只在帮助识别时使用，概念配图可另做。',
}


def creation_draft(deck, template=None, palette=None, font=None):
    layout = plan(deck, output='both')
    deck = layout['deck']
    design, missing = design_seed(deck)
    extracted = None
    if template is not None:
        extracted, _ = palette_from_template(template)
        design['template'] = template
    if palette is not None:
        design['palette'] = palette
    if font is not None:
        design['fontFace'] = font
    fallback = json.loads((ROOT/'design-systems/modular-ui/theme.json').read_bytes())['colors']
    resolved = resolve(fallback, template=extracted, deck=palette)
    briefs = [{'slide_id': slide['id'], 'component': slide['component'], 'direction': VISUAL_BRIEFS[slide['page_type']]}
              for slide in deck['slides']]
    return {'stage': 'new_deck_draft', 'status': 'awaiting_content_and_design_review', 'approval': False,
            'content': {'deck': deck}, 'design': {'spec': design}, 'decisions': layout['decisions'],
            'visual_briefs': briefs, 'missing_media': missing, 'colors': resolved['colors'],
            'style_scope': 'only_explicit_palette_mapping_and_local_font; per-slide_layouts_follow_input'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    importer = commands.add_parser('import')
    importer.add_argument('--source', type=Path, required=True)
    importer.add_argument('--output', type=Path, required=True)
    importer.add_argument('--source-id', required=True)
    draft = commands.add_parser('draft')
    draft.add_argument('--input', type=Path, required=True)
    draft.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'import':
        result = import_template(args.source, args.output, args.source_id)
    else:
        payload = json.loads(args.input.read_bytes())
        if set(payload)-{'deck', 'template', 'palette', 'font'}:
            raise ValueError('Unknown draft input field')
        result = creation_draft(payload['deck'], payload.get('template'), payload.get('palette'), payload.get('font'))
        output = local_path(str(args.output))
        if output.suffix.lower() != '.json':
            raise ValueError('Choose a new JSON draft file')
        write_json(output, result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        main()
    except (ValueError, OSError) as error:
        print(json.dumps({'status': 'failed', 'error': str(error)}, ensure_ascii=False))
        raise SystemExit(1)
