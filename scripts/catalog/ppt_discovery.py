"""Build the shared offline index of official PowerPoint template entry points."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


def read_catalog():
    catalog = json.loads((ROOT/'config/ppt-discovery.json').read_bytes())
    ids = set()
    for entry in catalog['entries']:
        provider = catalog['providers'][entry['provider']]
        url = urlsplit(entry['url'])
        if url.scheme != 'https' or url.hostname not in provider['hosts'] or url.username or url.password:
            raise ValueError('Use official provider pages')
        if entry['id'] in ids:
            raise ValueError('Duplicate discovery entry')
        ids.add(entry['id'])
    return catalog


def build(output, local_previews=None):
    output = Path(output).resolve()
    if output.suffix.lower() != '.html' or not output.is_relative_to(ROOT/'projects'):
        raise ValueError('Choose a new HTML file in the task directory')
    catalog = read_catalog()
    if local_previews:
        previews = json.loads(Path(local_previews).read_bytes())
        for entry_id, info in previews.items():
            entry = next((entry for entry in catalog['entries'] if entry['id'] == entry_id), None)
            if not entry or set(info) != {'image', 'page', 'pages'} or type(info['pages']) is not int or info['pages'] < 1:
                raise ValueError('Provide actual local preview metadata for a known entry')
            for field, suffix in [('image', '.jpg'), ('page', '.html')]:
                value = Path(info[field])
                actual = (output.parent/value).resolve()
                if value.is_absolute() or '..' in value.parts or not actual.is_relative_to(output.parent) or actual.suffix != suffix or not actual.is_file():
                    raise ValueError('Preview files must be supplied beside the discovery page')
                info[field] = value.as_posix()
            entry['local'] = info
        catalog['entries'].sort(key=lambda item: 'local' not in item)
    payload = json.dumps(catalog, ensure_ascii=False).replace('<', '\\u003c')
    template = (ROOT/'web/catalog/ppt-discovery.html').read_text(encoding='utf-8')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        stream.write(template.replace('__PPT_DISCOVERY__', payload))
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--local-previews', type=Path)
    args = parser.parse_args()
    print(build(args.output, args.local_previews))
