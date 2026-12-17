"""Optional typed-data analysis; does not change the existing count rendering contract."""
import argparse,hashlib,json,re
from decimal import Decimal,ROUND_HALF_UP
from datetime import datetime,timezone,timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]

def fields(value,keys):
    if not isinstance(value,dict) or set(value)!=set(keys):
        raise ValueError('Missing or unsupported fields; never silently discard confirmed data')

def label(value,limit=100):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError('Use bounded, nonempty plain-text labels')

def number(value,decimals):
    if not isinstance(value,str) or not re.fullmatch(r'(0|[1-9][0-9]{0,11})(\.[0-9]{1,4})?',value):
        raise ValueError('Use a nonnegative decimal string, no exponents, signs or floating-point JSON numbers')
    if '.' in value and len(value.split('.')[1])>decimals:
        raise ValueError('Decimal precision exceeds the explicitly selected scale')
    return Decimal(value)

def validate(data):
    fields(data,('title','metric','rows'));label(data['title'],100)
    metric=data['metric'];fields(metric,('kind','unit','decimals','target','direction','target_scope','basis'))
    if metric['kind'] not in ('amount','ratio'):raise ValueError('Select amount or ratio explicitly')
    label(metric['unit'],12);label(metric['basis'],600)
    if type(metric['decimals']) is not int or not 0<=metric['decimals']<=4:raise ValueError('Explicit scale requires0-4 decimal places')
    if metric['direction'] not in ('at_least','at_most') or metric['target_scope']!='record':
        raise ValueError('Declare record-level target and at_least/at_most direction')
    target=number(metric['target'],metric['decimals'])
    if metric['kind']=='ratio' and (metric['unit']!='%' or target>100):raise ValueError('Ratio is a percentage with a target from0 to100')
    if not isinstance(data['rows'],list) or not 1<=len(data['rows'])<=48:raise ValueError('Provide1-48 explicitly scoped records')
    seen=set();periods=set();groups=set()
    for row in data['rows']:
        fields(row,('period','group','value') if metric['kind']=='amount' else ('period','group','numerator','denominator'))
        for key in ('period','group'):label(row[key],32)
        pair=(row['period'],row['group'])
        if pair in seen:raise ValueError('Duplicate period/group requires reconciliation')
        seen.add(pair);periods.add(row['period']);groups.add(row['group'])
        if metric['kind']=='amount':number(row['value'],metric['decimals'])
        elif (any(type(row[k]) is not int or not 0<=row[k]<=10**12 for k in ('numerator','denominator'))
              or row['numerator']>row['denominator']):
            raise ValueError('Ratio requires integer counts with0<=numerator<=denominator;0/0 is undefined')
    if len(periods)>12 or len(groups)>4:raise ValueError('Split data beyond12 periods or4 groups explicitly')

def analyze(data):
    validate(data);metric=data['metric'];target=Decimal(metric['target']);scale=Decimal(1).scaleb(-metric['decimals'])
    def display(value):return format(value.quantize(scale,rounding=ROUND_HALF_UP),'f')
    def met(row):
        if metric['kind']=='amount':left,right=Decimal(row['value']),target
        elif row['denominator']==0:return None
        else:left,right=Decimal(row['numerator'])*100,target*row['denominator']
        return left>=right if metric['direction']=='at_least' else left<=right
    def summarize(rows):
        statuses=[met(r) for r in rows];defined=sum(s is not None for s in statuses)
        result={'records':len(rows),'comparable_records':defined,'met_records':sum(s is True for s in statuses),'undefined_records':len(rows)-defined}
        if metric['kind']=='amount':result['total_amount']=display(sum((Decimal(r['value']) for r in rows),Decimal(0)))
        else:
            numerator=sum(r['numerator'] for r in rows);denominator=sum(r['denominator'] for r in rows)
            result.update(numerator=numerator,denominator=denominator,weighted_percent=display(Decimal(numerator)*100/denominator) if denominator else None)
        return result
    statuses=[]
    for row in data['rows']:
        percent=display(Decimal(row['numerator'])*100/row['denominator']) if metric['kind']=='ratio' and row['denominator'] else None
        statuses.append({**row,'display_value':display(Decimal(row['value'])) if metric['kind']=='amount' else percent,'met':met(row)})
    return {'title':data['title'],'metric':dict(metric),'summary':summarize(data['rows']),
            'periods':[{'period':p,**summarize([r for r in data['rows'] if r['period']==p])} for p in dict.fromkeys(r['period'] for r in data['rows'])],
            'groups':[{'group':g,**summarize([r for r in data['rows'] if r['group']==g])} for g in dict.fromkeys(r['group'] for r in data['rows'])],
            'rows':statuses,'limitations':['nonnegative amounts only; no FX conversion or profit/loss','ratio aggregation assumes the explicitly supplied common basis and non-overlapping cohorts','record-level targets are never applied to aggregate sums','data-layer result only; rendering and formal delivery integration remain separate']}

def run(source,output):
    source=Path(source).resolve();destination=Path(output)
    if not destination.is_absolute():destination=Path.cwd()/destination
    for part in [destination,*destination.parents]:
        if part==ROOT:break
        if part.is_symlink() or (hasattr(part,'is_junction') and part.is_junction()):raise ValueError('Linked analysis outputs are unsupported')
    output=destination.resolve()
    if not output.is_relative_to(ROOT/'projects') or output==ROOT/'projects':raise ValueError('Write only to a new private project output')
    if output.exists():raise FileExistsError('Preserve existing output; use a new filename')
    if source.stat().st_size>1024*1024:raise ValueError('Selected data file exceeds1MiB')
    raw=source.read_bytes();result=analyze(json.loads(raw))
    receipt={'stage':'typed_metric_analysis','status':'passed','created_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),
             'source_sha256':hashlib.sha256(raw).hexdigest(),'engine_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'approval':False,'analysis':result}
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8') as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2)
    if json.loads(output.read_text(encoding='utf-8'))!=receipt:raise ValueError('Metric result read-back mismatch')
    return receipt

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--input',required=True,type=Path);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args()
    try:
        receipt=run(args.input,args.output);print(json.dumps({'stage':receipt['stage'],'status':'passed','records':receipt['analysis']['summary']['records'],'output':str(args.output)},ensure_ascii=False));return 0
    except (ValueError,OSError) as error:
        print(json.dumps({'stage':'typed_metric_analysis','status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False));return 1

if __name__=='__main__':raise SystemExit(main())
