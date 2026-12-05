"""Build an offline source-bound update form from an approved protection list."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('inspector',ROOT/'scripts/native/inspect.py')
inspector=importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspector)


def build(report_path,protection_path,output):
    report_path,protection_path=Path(report_path),Path(protection_path)
    report=json.loads(report_path.read_text(encoding='utf-8'))
    protection=json.loads(protection_path.read_text(encoding='utf-8'))
    if protection['report_sha256']!=inspector.sha(report_path):
        raise ValueError('Protection refers to another inspection')
    output=inspector.output_path(output)
    fields=[]
    for page in report['pages']:
        if page['page'] not in protection['editable_pages']:
            continue
        for node in inspector.flatten(page['objects']):
            identity=node['id']
            if identity in protection['protected_objects'] or any(identity.startswith(p+'/') for p in protection['protected_objects']):
                continue
            common={'id':identity,'name':node['name'],'page':page['page']}
            if node['type']=='text' and len(node['text'])==1:
                fields.append({**common,'type':'text','expected':node['text'][0]})
            elif node['type']=='table':
                for row,cells in enumerate(node['cells']):
                    for column,value in enumerate(cells):
                        if value:
                            fields.append({**common,'type':'table','row':row,'column':column,'expected':value})
            elif node['type']=='chart' and len(node.get('series',[]))==1:
                fields.append({**common,'type':'chart','expected':node['series'][0]['values']})
    data={'source_sha256':report['source_sha256'],'report_sha256':inspector.sha(report_path),
          'protection_sha256':inspector.sha(protection_path),'fields':fields}
    template=(ROOT/'web/native/edit.html').read_text(encoding='utf-8')
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8') as stream:
        stream.write(template.replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')))
    return str(output)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['report','protection','output']:
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    print(build(args.report,args.protection,args.output))
