"""Exact shared story plan for native PPT and controlled Slidev comparison."""
from ..html_reports.metric_views import layout_data

def make_plan(data, design=None, *, synthetic=False, source_sha256='unknown'):
    analysis, theme = layout_data(data, design)
    metric = data['metric']; summary = analysis['summary']; unit = metric['unit']
    def result(item):
        value = item.get('total_amount') if metric['kind']=='amount' else item.get('weighted_percent')
        return '未定义（无分母）' if value is None else value+unit
    target = ('不低于 ' if metric['direction']=='at_least' else '不高于 ')+metric['target']+unit
    badge = '合成样例 · 非业务成绩' if synthetic else '输入数据 · 待业务核实'
    rule = '金额十进制精确相加；同一单位；不作汇率换算。' if metric['kind']=='amount' else '加权比例=分子合计/分母合计；不平均百分数。'
    note = f"{badge}\n输入SHA256：{source_sha256}\n{metric['basis']}\n{rule}\n每条目标：{target}。零分母不记0、不记失败；缺失组合不补0。\n原生形状图可编辑，未绑定Excel；改数据应从同一输入重新生成两种产物。"
    slides = []
    def add(role, title, body, **extra):
        slides.append({'role':role,'title':title,'body':body,'notes':note,**extra})
    add('cover',data['title'],[badge,('合计金额：' if metric['kind']=='amount' else '加权比例：')+result(summary),f"{summary['records']}条记录 · {summary['met_records']}/{summary['comparable_records']}条可判定记录达标",f'每条目标：{target}'])
    overview=[f"达标：{summary['met_records']}条 / 可判定：{summary['comparable_records']}条",f"未定义：{summary['undefined_records']}条",rule]
    if metric['kind']=='ratio': overview.append(f"分子合计：{summary['numerator']} / 分母合计：{summary['denominator']}")
    add('overview','先看结果，再说明口径。',overview)
    add('periods','期间变化，保留真实的权重。',[item['period']+'：'+result(item) for item in analysis['periods']])
    add('groups','分区结果，各自保留证据。',[item['group']+'：'+result(item)+(f"；样本 {item['denominator']}" if metric['kind']=='ratio' else '') for item in analysis['groups']])
    add('targets','目标只用于每条记录。',[f'每条目标：{target}',f"{summary['met_records']}/{summary['comparable_records']}条可判定记录达标；{summary['undefined_records']}条未定义。",'状态按未舍入值比较；'+('不把汇总金额与单条预算混用。' if metric['kind']=='amount' else '无分母不记0%，不记失败。')])
    headers=['期间','分区','金额（'+unit+'）','状态'] if metric['kind']=='amount' else ['期间','分区','分子','分母','比例（%）','状态']
    for start in range(0,len(analysis['rows']),6):
        records=analysis['rows'][start:start+6];rows=[]
        for row in records:
            state='未判定' if row['met'] is None else '达标' if row['met'] else '未达标'
            value=row['display_value'] if row['display_value'] is not None else '未定义'
            rows.append([row['period'],row['group'],*([value] if metric['kind']=='amount' else [str(row['numerator']),str(row['denominator']),value]),state])
        add('records',f"每条记录，都可回查。 {start+1}—{start+len(rows)} / {len(analysis['rows'])}",[' / '.join(row) for row in rows],headers=headers,table=rows)
    for start in range(0,len(metric['basis']),180):
        add('basis','口径与边界，和结果一起交代。',[metric['basis'][start:start+180],rule,f'每条目标：{target}','零分母未定义；缺失不补0。完整口径保留在每页备注。'])
    return {'version':1,'source_sha256':source_sha256,'synthetic':bool(synthetic),'approval':False,'analysis':analysis,'design':theme,'slides':slides,'limitations':['Native shape charts are editable but not Excel-bound','Same-source candidate only; complete preview approval and current QA required before formal delivery','Slidev comparison uses the existing plain-text adapter, not full rich-chart feature parity']}

def slidev_input(plan):
    # confirmed is an existing adapter precondition for an engineering fixture,
    # not a user confirmation; provenance and approval=False stay in plan/receipt.
    return {'confirmed':True,'title':plan['analysis']['title'],'theme':'default','slides':[{'title':s['title'],'body':s['body'],'notes':s['notes']} for s in plan['slides']]}
