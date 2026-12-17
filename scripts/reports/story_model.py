"""Exact budget semantics, independent of the host model and visual layout."""
from decimal import Decimal,ROUND_HALF_UP
from ..html_reports.metrics import analyze
from ..html_reports.design import resolve

VARIANT='budget-story-v1'

def supported(data):
    analyze(data)
    return data['metric']['kind']=='amount' and data['metric']['direction']=='at_most'

def make_model(data,design=None,*,synthetic=False,source_sha256='unknown'):
    if not supported(data):raise ValueError('budget-story-v1 requires nonnegative amounts with a record-level upper limit; ratios and higher-is-better keep their existing route')
    if len(data['title'])>48:raise ValueError('Use at most48 characters in a fixed-canvas report title')
    theme=resolve(design)
    if design and design.get('palette')=='custom' and len(design.get('colors',{}).get('series',[]))<len({r['group'] for r in data['rows']}):
        raise ValueError('Every confirmed group needs an explicit custom series color')
    a=analyze(data);metric=data['metric'];scale=Decimal(1).scaleb(-metric['decimals']);target=Decimal(metric['target'])
    def fixed(n):return format(n.quantize(scale,rounding=ROUND_HALF_UP),'f')
    rows=[]
    for index,r in enumerate(a['rows']):
        delta=Decimal(r['value'])-target;over=max(delta,Decimal(0))
        rows.append({**r,'index':index,'delta':fixed(delta),'over':fixed(over),'over_percent':format((over*100/target).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'f') if target else None})
    over=[r for r in rows if r['met'] is False];total=Decimal(a['summary']['total_amount'])
    groups=[{**g,'share_percent':format((Decimal(g['total_amount'])*100/total).quantize(Decimal('.1'),rounding=ROUND_HALF_UP),'f') if total else None} for g in a['groups']]
    peak=max(a['periods'],key=lambda p:Decimal(p['total_amount']))
    return {'variant':VARIANT,'data':data,'analysis':a,'records':rows,'exceptions':over,'groups':groups,'peak_period':peak,'positive_excess_only':fixed(sum((Decimal(r['over']) for r in rows),Decimal(0))),'theme':theme,'source_sha256':source_sha256,'synthetic':bool(synthetic),'approval':False,'definition':'仅累计每条超出上限的部分，未抵扣其他条目节余，不代表整体预算超支。','asset_policy':'No decorative image generation was requested or used; native data exhibits remain editable','model_provenance':'Host/model selection and actual image-tool use must be recorded by the host operator; no model is embedded in this renderer'}

def chunks(text,limit=180):
    """Bound mixed-script text without dropping characters or orphaning Latin clauses."""
    out=[];start=0;weight=0
    for i,char in enumerate(text):
        cost=.5 if ord(char)<128 else 1
        if weight+cost>limit:out.append(text[start:i]);start=i;weight=0
        weight+=cost
    if start<len(text):out.append(text[start:])
    return out or ['']

def make_plan(data,design=None,*,synthetic=False,source_sha256='unknown'):
    m=make_model(data,design,synthetic=synthetic,source_sha256=source_sha256);metric=data['metric'];slides=[]
    notes=('公开合成数据，非业务成绩。' if synthetic else '输入数据，业务口径仍需核实。')+'\n原始SHA256：'+source_sha256+'\n原始标题：'+data['title']+'\n'+metric['basis']+'\n'+m['definition']+'\n原生图形未绑定Excel，字体不嵌入。'
    def add(role,title,body,**extra):slides.append({'role':role,'title':title,'body':body,'notes':notes,**extra})
    add('cover','先看支出规模，\n再聚焦'+('超限记录。' if m['exceptions'] else '预算内记录。'),[data['title'],'总额 '+m['analysis']['summary']['total_amount']+metric['unit']])
    add('periods','把期间变化与单条预算，分开看清。',[p['period']+' / '+p['total_amount']+metric['unit'] for p in m['analysis']['periods']])
    if m['exceptions']:
        for start in range(0,len(m['exceptions']),3):
            selected=m['exceptions'][start:start+3]
            add('exceptions',f"{len(m['exceptions'])}笔超限，回到具体期间与分区。",[r['period']+' / '+r['group']+' 超出 '+r['over']+metric['unit'] for r in selected],exception_indices=[r['index'] for r in selected],part=start//3+1)
    else:add('exceptions','提供的记录，均未超过单条上限。',['这只说明本组记录的上限判断，不代表已证明投入效率或数据完整。'],exception_indices=[])
    add('groups','看见分区贡献，也保留比较边界。',[g['group']+' / '+g['total_amount']+metric['unit'] for g in m['groups']])
    headers=['期间','分区','金额（'+metric['unit']+'）','单条上限','较上限差额','状态']
    for start in range(0,len(m['records']),6):
        selected=m['records'][start:start+6];rows=[[r['period'],r['group'],r['display_value'],metric['target'],r['delta'],'预算内' if r['met'] else '超限'] for r in selected]
        add('records',f"每条记录，都可回查。 {start+1}—{start+len(rows)} / {len(m['records'])}",[' / '.join(r) for r in rows],headers=headers,table=rows)
    for part in chunks(metric['basis']):add('basis','口径和来源，跟着结果一起交付。',[part,m['definition']])
    add('closing','核对记录，确认方案，再形成交付。',['核对原始记录','确认费用归属','记录处理结论','建议路径尚未执行，不代表已确认原因或处置成果。'])
    return {'version':1,'variant':VARIANT,'source_sha256':source_sha256,'synthetic':bool(synthetic),'approval':False,'analysis':m['analysis'],'design':m['theme'],'story':m,'slides':slides,'limitations':['Budget upper-limit amounts only; unsupported semantics rejected','Full records and basis preserved; display labels may abbreviate with notes/table retaining originals','Host model can plan/adjust supported visual scenes; deterministic rendering is not an autonomous design model']}
