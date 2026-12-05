"""Save only approved layout descriptors without source text, media or notes."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('native',ROOT/'scripts/native/inspect.py')
inspector=importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspector)


def save(source,report_path,approval_path,output):
    report_path=Path(report_path)
    report=json.loads(report_path.read_text(encoding='utf-8'))
    approval=json.loads(Path(approval_path).read_text(encoding='utf-8'))
    if (approval.get('confirmed') is not True or approval.get('report_sha256')!=inspector.sha(report_path)
            or inspector.sha(source)!=report['source_sha256'] or not isinstance(approval.get('name'),str)
            or not approval['name'].strip()):
        raise ValueError('Explicit layout-only template approval is required')
    pages=[]
    for page in report['pages']:
        pages.append({'page':page['page'],'objects':[{'type':o['type'],'geometry_emu':o['geometry_emu'],'fonts':o['fonts']}
                                                    for o in inspector.flatten(page['objects'])]})
    output=Path(output).resolve()
    allowed=ROOT/'templates/native'
    if output==allowed or not output.is_relative_to(allowed) or output.suffix!='.json':
        raise ValueError('Layout descriptor must be a new JSON file below templates/native')
    output.parent.mkdir(parents=True,exist_ok=True)
    inspector.write_json(output,{'schema_version':1,'name':approval['name'].strip(),'kind':'layout_descriptor',
                                 'pages':pages,'limitations':['Source text, notes, names, charts, hyperlinks and media are omitted.','This is a layout descriptor; native PPTX template editing uses the privately retained source and protection manifest.']},exclusive=True)
    return str(output)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ['source','report','approval','output']:
        parser.add_argument('--'+key,type=Path,required=True)
    a=parser.parse_args()
    print(save(a.source,a.report,a.approval,a.output))
