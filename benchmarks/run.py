"""Public pilot inputs and a persistent, provenance-labelled task journal."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
PROTOCOL=ROOT/'benchmarks/protocol.json'
KINDS=('question','confirmation','revision','error','recovery','review')


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def now():return datetime.now(timezone.utc).isoformat()


def bounded(path):
    path=Path(path).resolve()
    if not any(path!=base and path.is_relative_to(base) for base in (ROOT/'projects',ROOT/'tests/e2e/output')):
        raise ValueError('Use a private task or isolated test directory')
    return path


def write(path,data,new=False):
    path=bounded(path);path.parent.mkdir(parents=True,exist_ok=True)
    if new:
        with path.open('x',encoding='utf-8') as stream:json.dump(data,stream,ensure_ascii=False,indent=2)
    else:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix='.json',mode='w',encoding='utf-8') as stream:
            json.dump(data,stream,ensure_ascii=False,indent=2);temporary=Path(stream.name)
        try:os.replace(temporary,path)
        finally:temporary.unlink(missing_ok=True)
    if load(path)!=data:raise ValueError('Journal read-back mismatch')


def prepare(output):
    from pptx import Presentation
    from pptx.util import Inches,Pt
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    output=bounded(output)
    if output.exists():raise FileExistsError('Reuse the exact dataset; do not overwrite it')
    output.mkdir(parents=True)
    deck=Presentation();deck.slide_width=Inches(13.333);deck.slide_height=Inches(7.5)
    for index in range(3):
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        for y,value,size in [(.2,'FACTORY DEMO',12),(.8,'经营计划',28),(1.7,'2027年预算为120 CNY，服务不减少，完成率80%。',20)]:
            box=slide.shapes.add_textbox(Inches(.6),Inches(y),Inches(12),Inches(.7));box.text=value
            box.name='Brand' if y==.2 else 'Title' if y==.8 else 'Body'
            for run in box.text_frame.paragraphs[0].runs:run.font.size=Pt(size);run.font.name='Microsoft YaHei'
        table=slide.shapes.add_table(2,2,Inches(.6),Inches(3),Inches(4),Inches(1.4)).table
        for row,values in enumerate([['项目','金额(CNY)'],['服务','120']]):
            for col,value in enumerate(values):table.cell(row,col).text=value
        data=CategoryChartData();data.categories=['Q1','Q2','Q3'];data.add_series('预算',[80,100,120])
        slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(5),Inches(2.8),Inches(7),Inches(3.3),data)
        slide.notes_slide.notes_text_frame.text='公开合成数据，不代表真实企业业绩。服务不减少。'
    deck.save(output/'public-old-zh.pptx')
    for source in ['authoring-deck.json','glossary.json']:
        (output/source).write_bytes((ROOT/'tests/fixtures/public'/source).read_bytes())
    cases={
      'new_deck':{'task':'面向普通办公同事，根据authoring-deck.json制作三页可编辑工作计划。先确认内容与样张，保留数字、品牌、表格、原生图表与备注。','inputs':['authoring-deck.json'],'pages':3},
      'protected_update':{'task':'另存public-old-zh.pptx，只改第二页：正文预算120 CNY改为150 CNY，日期/服务不减少/80%不变；第二页表格金额120改150，图表系列改90/110/150。第一和第三页、所有Brand对象、母版、版式及备注保护。','inputs':['public-old-zh.pptx'],'pages':3},
      'en_ko_localization':{'task':'按glossary.json，将public-old-zh.pptx分别生成英文和韩文稿。保留FACTORY DEMO、数字、日期、单位、否定含义、原生数据和备注；检查溢出，提供原译对照与语言复核。','inputs':['public-old-zh.pptx','glossary.json'],'pages':3,'languages':['en','ko']}}
    write(output/'cases.json',cases,new=True)
    (output/'protocol.json').write_bytes(PROTOCOL.read_bytes())
    (output/'professional.md').write_bytes((ROOT/'benchmarks/prompts/professional.md').read_bytes())
    inputs={p.name:sha(p) for p in output.iterdir() if p.is_file()}
    write(output/'DATASET.json',{'created_at':now(),'kind':'public_synthetic','files':inputs,'human_trials':0},new=True)
    return {'status':'prepared','output':str(output),'files':len(inputs),'dataset_sha256':sha(output/'DATASET.json'),'human_trials':0}


def dataset(path):
    path=bounded(path);manifest=load(path/'DATASET.json')
    for name,expected in manifest['files'].items():
        target=(path/name).resolve()
        if target.parent!=path or sha(target)!=expected:raise ValueError('Dataset input changed')
    return path,load(path/'protocol.json'),load(path/'cases.json')


def start(data,record,case,arm,model,host,participant,minutes,fixture=False):
    data,protocol,cases=dataset(data);record=bounded(record)
    if case not in cases or arm not in protocol['arms']:raise ValueError('Unknown case/arm')
    if not model.strip() or not host.strip() or re.fullmatch(r'[A-Za-z0-9_-]{1,40}',participant) is None:raise ValueError('Explicit model/host and anonymous participant are required')
    if not 0<minutes<=240:raise ValueError('Freeze a time limit between 0 and 240 minutes')
    value={'schema_version':1,'kind':'test_fixture' if fixture else 'human_pilot','status':'running','case':case,'arm':arm,
           'model':model,'host':host,'participant':participant,'minutes_limit':minutes,'dataset':str(data),
           'dataset_sha256':sha(data/'DATASET.json'),'started_at':now(),'events':[],'cost':None,'outputs':[]}
    write(record,value,new=True);return value


def mutate(record,operation):
    record=bounded(record);lock=record.with_suffix('.lock')
    with lock.open('x'):pass
    try:
        value=load(record)
        if value['status']!='running':raise ValueError('Finished records are immutable')
        if sha(Path(value['dataset'])/'DATASET.json')!=value['dataset_sha256']:raise ValueError('Dataset identity changed')
        dataset(value['dataset']);operation(value);write(record,value)
    finally:lock.unlink(missing_ok=True)
    return value


def event(record,kind):
    if kind not in KINDS:raise ValueError('Unknown event kind')
    return mutate(record,lambda v:v['events'].append({'kind':kind,'at':now()}))


def pptx_evidence(path):
    path=bounded(path)
    with ZipFile(path) as archive:
        pages=[n for n in archive.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)]
        ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
        native=[len(ET.fromstring(archive.read(p)).findall('.//a:t',ns)) for p in pages]
    return {'path':str(path),'sha256':sha(path),'pages':len(pages),'native_text_runs':native}


def finish(record,outcome,artifacts,review,active_minutes,cost=None,cost_currency=None):
    if outcome not in ('usable','failed','incomplete'):raise ValueError('Unknown outcome')
    if cost is not None and (not cost_currency or not re.fullmatch('[A-Z]{3}',cost_currency)):
        raise ValueError('Known cost requires its explicit currency code')
    review_path=bounded(review) if review else None
    def update(value):
        completed=now();elapsed=(datetime.fromisoformat(completed)-datetime.fromisoformat(value['started_at'])).total_seconds()
        if elapsed<0 or not math.isfinite(active_minutes) or active_minutes<0 or active_minutes*60>elapsed+1:raise ValueError('Invalid elapsed/active time')
        if cost is not None and (not math.isfinite(cost) or cost<0):raise ValueError('Costs must be finite and nonnegative')
        outputs=[pptx_evidence(p) for p in artifacts]
        if len({p['path'] for p in outputs})!=len(outputs):raise ValueError('Independent output files are required')
        quality=load(review_path) if review_path else None
        if outcome=='usable':
            count=2 if value['case']=='en_ko_localization' else 1
            if len(outputs)!=count or any(p['pages']!=3 or not all(p['native_text_runs']) for p in outputs):raise ValueError('Usable needs required three-page native files')
            required=('approved','actual_powerpoint','visual_review','semantic_review','protected_unchanged')
            if not quality or any(quality.get(k) is not True for k in required):raise ValueError('Usable needs real human/PowerPoint quality review')
            if not quality.get('reviewer') or any(type(quality.get(k))!=int or quality[k]!=0 for k in ('data_errors','term_errors','major_layout_errors')):raise ValueError('Unresolved errors or missing reviewer')
            if type(quality.get('rating'))!=int or not 1<=quality['rating']<=5:raise ValueError('Record actual user rating 1–5')
            if count==2 and set(quality.get('languages',[]))!={'en','ko'}:raise ValueError('Both language reviews are required')
            if count==2 and len({p['sha256'] for p in outputs})!=2:raise ValueError('English and Korean outputs cannot be identical files')
        value.update(status='finished',outcome=outcome,finished_at=completed,elapsed_seconds=elapsed,
                     active_minutes=active_minutes,cost=cost,cost_currency=cost_currency,outputs=outputs,quality=quality,
                     time_limit_exceeded=elapsed>value['minutes_limit']*60,
                     quality_path=str(review_path) if review_path else None,quality_sha256=sha(review_path) if review_path else None,
                     quality_provenance='operator_declared_not_automatically_verified')
    return mutate(record,update)


def aggregate_cells(runs,cases,arms):
    import statistics
    cells=[]
    for case in cases:
        for arm in arms:
            rows=[r for r in runs if r['case']==case and r['arm']==arm]
            usable=[r['elapsed_seconds'] for r in rows if r['outcome']=='usable' and not r['time_limit_exceeded']]
            costs={}
            for row in rows:
                if row['cost'] is not None:
                    currency=row['cost_currency'];costs[currency]=costs.get(currency,0)+row['cost']
            cells.append({'case':case,'arm':arm,'runs':len(rows),'failures':sum(r['outcome']!='usable' for r in rows),
                          'median_elapsed_seconds':statistics.median([r['elapsed_seconds'] for r in rows]) if rows else None,
                          'median_time_to_usable_seconds':statistics.median(usable) if usable else None,
                          'known_cost_by_currency':costs or None,'unknown_cost_runs':sum(r['cost'] is None for r in rows)})
    return cells


def summary(data,records):
    data,protocol,cases=dataset(data);identity=sha(data/'DATASET.json');groups={};excluded=[]
    for path in sorted(bounded(records).glob('*.json')):
        value=load(path)
        if value.get('kind')!='human_pilot' or value.get('status')!='finished' or value.get('dataset_sha256')!=identity:
            excluded.append(path.name);continue
        key=json.dumps([value['participant'],value['model'],value['host'],value['minutes_limit']],ensure_ascii=False)
        group=groups.setdefault(key,{'participant':value['participant'],'model':value['model'],'host':value['host'],'minutes_limit':value['minutes_limit'],'runs':[]})
        for output in value['outputs']:
            if sha(output['path'])!=output['sha256']:raise ValueError('Recorded output changed')
        if value.get('quality_path') and sha(value['quality_path'])!=value['quality_sha256']:
            raise ValueError('Recorded quality review changed')
        group['runs'].append({'case':value['case'],'arm':value['arm'],'outcome':value['outcome'],'elapsed_seconds':value['elapsed_seconds'],
                              'events':len(value['events']),'revisions':sum(e['kind']=='revision' for e in value['events']),'cost':value['cost'],
                              'cost_currency':value.get('cost_currency'),'time_limit_exceeded':value['time_limit_exceeded'],
                              'rating':(value.get('quality') or {}).get('rating'),'record':path.name})
    for group in groups.values():
        measured={(v['case'],v['arm']) for v in group['runs']}
        group['missing_cells']=[{'case':c,'arm':a} for c in cases for a in protocol['arms'] if (c,a) not in measured]
        group['comparison_ready']=not group['missing_cells'] and group['host'].lower().startswith('workbuddy')
        group['unknown_cost_runs']=sum(v['cost'] is None for v in group['runs'])
        group['cells']=aggregate_cells(group['runs'],cases,protocol['arms'])
    return {'stage':'pilot_summary','human_runs':sum(len(g['runs']) for g in groups.values()),'groups':list(groups.values()),
            'excluded_records':excluded,'planned_cells':len(cases)*len(protocol['arms']),'improvement_claim':'not_established',
            'limitations':['Operator declarations require independent review. No employee efficiency/cost claim from software test timing.']}


if __name__=='__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    a=sub.add_parser('prepare');a.add_argument('--output',type=Path,required=True)
    a=sub.add_parser('start');a.add_argument('--dataset',type=Path,required=True);a.add_argument('--record',type=Path,required=True);a.add_argument('--case',required=True);a.add_argument('--arm',required=True);a.add_argument('--model',required=True);a.add_argument('--host',required=True);a.add_argument('--participant',required=True);a.add_argument('--minutes',type=float,required=True);a.add_argument('--test-fixture',action='store_true')
    a=sub.add_parser('event');a.add_argument('--record',type=Path,required=True);a.add_argument('--kind',choices=KINDS,required=True)
    a=sub.add_parser('finish');a.add_argument('--record',type=Path,required=True);a.add_argument('--outcome',choices=['usable','failed','incomplete'],required=True);a.add_argument('--artifact',type=Path,action='append',default=[]);a.add_argument('--review',type=Path);a.add_argument('--active-minutes',type=float,required=True);a.add_argument('--cost',type=float);a.add_argument('--currency')
    a=sub.add_parser('summary');a.add_argument('--dataset',type=Path,required=True);a.add_argument('--records',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    try:
        if a.action=='prepare':result=prepare(a.output)
        elif a.action=='start':result=start(a.dataset,a.record,a.case,a.arm,a.model,a.host,a.participant,a.minutes,a.test_fixture)
        elif a.action=='event':result=event(a.record,a.kind)
        elif a.action=='finish':result=finish(a.record,a.outcome,a.artifact,a.review,a.active_minutes,a.cost,a.currency)
        else:result=summary(a.dataset,a.records);write(a.output,result,new=True)
        print(json.dumps(result,ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'stage':'pilot_'+a.action,'status':'failed','timestamp':now(),'error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));raise SystemExit(1)
