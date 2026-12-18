"""Join official destinations to reviewed, already packaged examples."""
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


def merge(packaged):
    discovered = json.loads((ROOT/'config/ppt-discovery.json').read_bytes())
    examples = json.loads((ROOT/'config/employee-official-examples.json').read_bytes())
    entries = []
    for source in discovered['entries']:
        provider = discovered['providers'][source['provider']]
        entries.append({**source, 'example': examples['ppt_examples'][source['id']], 'section': 'ppt',
                        'same_source': source['id'] == 'gh-minimal', 'terms': provider['terms'],
                        'hosts': provider['hosts']})
    html_hosts = {'github.com', 'revealjs.com', 'html5up.net'}
    entries.extend({**source, 'section': 'html', 'terms': None, 'hosts': html_hosts} for source in examples['html_entries'])

    by_id = {asset['id']: asset for asset in packaged}
    seen = set(by_id)
    merged = []
    for source in entries:
        identity = 'official-'+source['id']
        url = urlsplit(source['url'])
        if identity in seen or url.scheme != 'https' or url.netloc not in source['hosts']:
            raise ValueError('Use unique and recognized official template URLs')
        seen.add(identity)
        sample_id, *pages = source['example']
        sample = by_id[sample_id]
        expected_kind = 'html' if source['section'] == 'html' else 'pptx'
        if sample['kind'] != expected_kind:
            raise ValueError('Official entry and preview example need the same format')
        variant = sample['variants'][0]
        if len(pages) < 2 or len(set(pages)) != len(pages) or any(type(n) is not int or not 1 <= n <= len(variant['images']) for n in pages):
            raise ValueError('Choose distinct saved preview pages')
        attribution = '同源选编示例' if source.get('same_source') else '本地同类示例'
        merged.append({'id': identity, 'name': source['name'], 'kind': 'official_'+source['section'],
                       'provider': source['provider'], 'official_url': source['url'], 'terms': source['terms'],
                       'official_kind': source['kind'], 'color_label': source.get('color'), 'canvas': source.get('canvas'),
                       'sample_name': sample['name'], 'sample_attribution': attribution,
                       'description': f"{attribution} · {sample['name']}", 'source_url': source['url'],
                       'styles': [source['style']] if source.get('style') else [],
                       'industries': [source['industry']] if source.get('industry') else [],
                       'scenarios': [source['purpose']] if source.get('purpose') else [],
                       'total_pages': source.get('pages'), 'license': '使用条件见官网', 'attribution': source['provider'],
                       'status': '官网预览与使用', 'variants': [{
                           'id': 'example', 'label': attribution, 'color': None, 'file': None,
                           'source_sha256': None, 'images': [variant['images'][n-1] for n in pages],
                           'page_labels': [f'案例第 {n} 页' for n in pages],
                       }]})
    return merged
