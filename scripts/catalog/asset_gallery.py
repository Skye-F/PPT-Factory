"""Render a private, offline gallery from approved asset records and real page images."""
import argparse
import base64
import json
from pathlib import Path
import sys

from assets import Library, ROOT, VOCAB, bounded, live_file, dependencies, digest
from recommend import POLICY


def build(library, output, reference_gallery=None):
    output=bounded(output)
    registry=Library(library)
    items=[]
    for record in registry.query():
        for entry in dependencies(record):
            live_file(entry)
        item={key:record[key] for key in ('id','name','type','version','fingerprint','description','style','scenario','content_relation','languages','outputs','status','license','attribution','limitations')}
        item['source']={'sha256':record['source']['sha256']}
        item['details']=registry.describe(record['id'],record['version'])['details']
        item['engine']=record['engine']
        item['rules']=record['rules']
        item['business']=record.get('business')
        item['history']={k:record['history'][k] for k in ('confirmation','purpose')} if record.get('history') else None
        item['custom']=record['type'] in ('user_template','business_template')
        item['component']=record['type'] in ('page_layout','chart_component','diagram_component')
        item['preview_label']='历史保存预览 · 本轮未重渲染' if record.get('history') else '源模板实际PowerPoint渲染'
        item['source_kind']=Path(record['source']['path']).suffix.lstrip('.').upper()
        item['images']=['data:image/png;base64,'+base64.b64encode(live_file(page).read_bytes()).decode() for page in record['previews']]
        items.append(item)
    payload={'assets':items,'styles':VOCAB['styles'],'library_id':digest(str(registry.root.relative_to(ROOT)))[:20],
             'recommendation_policy':POLICY}
    if reference_gallery:
        reference_gallery=bounded(reference_gallery)
        if (reference_gallery.parent!=output.parent or reference_gallery.suffix.lower()!='.html'
                or not reference_gallery.is_file() or reference_gallery==output):
            raise ValueError('Reference gallery must be an existing sibling HTML file')
        payload['reference_gallery']=reference_gallery.name
    data=json.dumps(payload,ensure_ascii=False).replace('<','\\u003c').replace('&','\\u0026')
    template=(ROOT/'web/catalog/assets.html').read_text(encoding='utf-8')
    if output.exists():
        raise FileExistsError('Choose a new gallery output')
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8') as stream:
        stream.write(template.replace('__ASSETS__',data).replace('/* RECOMMENDER */',(ROOT/'web/catalog/recommend.js').read_text(encoding='utf-8')))
    return {'status':'passed','output':str(output),'assets':len(items),'private':True}


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--library',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--reference-gallery',type=Path)
    args=parser.parse_args()
    print(json.dumps(build(args.library,args.output,args.reference_gallery),ensure_ascii=False))
