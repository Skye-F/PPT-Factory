"""Shared native/PPT and fixed-canvas HTML scene for the approved visual family."""
from decimal import Decimal,ROUND_HALF_UP
from ..html_reports.design import text_color

def short(value,n=12):return value if len(value)<=n else value[:n-1]+'…'
def money(value):
    if value is None:return '—'
    return format(Decimal(value),',f')
def compact(value):
    n=Decimal(value)
    for scale,label in [(Decimal('1000000000000'),'万亿'),(Decimal('100000000'),'亿'),(Decimal('10000'),'万')]:
        if abs(n)>=scale:return format((n/scale).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'f')+label
    return format(n,'f')

def attach_scene(plan):
    model=plan['story'];a=model['analysis'];metric=a['metric'];theme=plan['design'];c=theme['colors'];unit=metric['unit'];target=Decimal(metric['target'])
    ink=c['ink'];muted=c['muted'];paper=c['paper'];accent=c['accent'];accent_text=c['accent_text'];primary=c['primary'];on=c['on_primary'];on_muted=c['on_primary_muted'];line=c['line'];series=c['series'];label_colors=[text_color(color,paper) for color in series]
    for page_index,page in enumerate(plan['slides']):
        nodes=[]
        def node(kind,**fields):nodes.append({'id':'metric-evidence' if kind=='table' else f"n{len(nodes)+1}",'type':kind,**fields})
        def t(text,x,y,w,h,size=18,color=ink,bold=False,align='left',font='Microsoft YaHei',valign='middle'):node('text',text=str(text),x=x,y=y,w=w,h=h,size=size,color=color,bold=bold,align=align,font=font,valign=valign)
        def box(x,y,w,h,color):node('rect',x=x,y=y,w=w,h=h,fill=color)
        def ln(x1,y1,x2,y2,color=line,width=1,dash=False):node('line',x=x1,y=y1,x2=x2,y2=y2,color=color,width=width,dash=dash)
        def dot(x,y,color,r=.06):node('ellipse',x=x-r,y=y-r,w=r*2,h=r*2,fill=paper,line=color,width=2)
        role=page['role'];is_cover=role=='cover';dark=is_cover and theme['look']=='navy'
        if dark:box(0,0,5.45,7.5,primary)
        t(theme['brand'],.65,.34,4.15 if dark else 8,.28,8 if dark and len(theme['brand'])>28 else 10,on_muted if dark else muted)
        t(f"{page_index+1:02} / {len(plan['slides']):02}",11.2,.34,1.45,.28,10,muted,align='right')
        if not is_cover:
            t(f'{page_index+1:02} / '+{'periods':'期间与记录','exceptions':'重点记录','groups':'分区构成','records':'完整证据','basis':'口径与来源','closing':'建议与交付'}[role],.68,.94,11.8,.3,11,accent_text)
            t(page['title'],.68,1.42,12.0,.72,29,ink,True)
        ln(.65,7.02,12.68,7.02)
        t('公开合成数据 · 非业务成绩' if model['synthetic'] else '输入数据 · 业务口径待核实',.65,7.15,4.5,.18,8.5,on_muted if dark else muted)
        if not is_cover:t('同源数据 / 原生可编辑',10,7.15,2.68,.18,8.5,muted,align='right')
        if role=='cover':
            fg=on if dark else ink;sub=on_muted if dark else muted
            box(.65,1.1,.55,.035,accent);t(short(a['title'],42),.65,1.37,4.16,.5,11,sub)
            t(page['title'],.65,2.05,4.15,1.0,27,fg,True,valign='top')
            value=compact(a['summary']['total_amount']);t(value,.65,3.35,4.12,.92,52 if len(value)<9 else 35,fg,True,font='Arial');t(unit,.68,4.32,4.05,.34,15,sub)
            t('完整金额 '+money(a['summary']['total_amount']),.68,4.78,4.12,.36,12,sub,font='Arial');ln(.68,5.35,4.72,5.35,sub)
            t(f"{a['summary']['met_records']} / {len(model['records'])}",.7,5.6,2,.55,28,fg,True,font='Arial');t(str(len(model['exceptions']))+' 笔',3.08,5.6,1.6,.55,25,fg,True)
            t('可判定记录达标',.7,6.21,2,.28,11,sub);t('超出单条预算',3.08,6.21,1.95,.28,11,sub)
            t('逐条预算对照',5.95,.96,6.3,.35,11,accent_text);t('同一组记录，同一条判断标准。',5.95,1.43,6.3,.48,20,ink,True)
            display=model['records'][:6];maximum=max([Decimal(r['value']) for r in display]+[target,Decimal(1)])*Decimal('1.12');x=7.86;w=3.26;tx=x+float(target/maximum)*w
            t('上限 '+compact(metric['target'])+' '+unit+' / 条',8.5,1.99,3.99,.28,10.5,accent_text,align='right')
            ln(tx,2.36,tx,5.92,accent_text,.9,True)
            for i,r in enumerate(display):
                yy=2.5+i*.55;label=short(r['period'],5)+' / '+short(r['group'],5)
                t(label,5.98,yy,1.76,.3,11.5);box(x,yy+.07,w,.16,line);box(x,yy+.07,float(Decimal(r['value'])/maximum)*w,.16,series[0] if r['met'] else accent)
                t(compact(r['display_value']),11.27,yy-.01,1.34,.32,11.5,ink if r['met'] else accent_text,not r['met'],'right','Arial')
            t('金额单位：'+unit+('；本页显示前6条，完整记录见证据页。' if len(model['records'])>6 else '；完整值见证据页。'),5.98,5.98,6.65,.3,10,muted)
            ln(5.95,6.42,12.68,6.42);t('超限条目超出额合计',5.98,6.57,3.15,.28,11,muted)
            total_label=compact(model['positive_excess_only'])+('\n' if len(unit)>6 else ' ')+unit
            t(total_label,9.1,6.48,3.55,.48,12 if len(unit)>6 else 22 if len(unit)<5 else 17,accent_text,True,'right','Arial')
            t('仅累计超出部分；不抵扣节余，不代表整体预算超支。',5.98,7.13,6.7,.22,9,muted)
        elif role=='periods':
            t('输入期间顺序对照；缺失组合不补0，期间合计不与单条上限混用。',.7,2.18,11.8,.34,13,muted)
            periods=[p['period'] for p in a['periods']];groups=[g['group'] for g in a['groups']];values=[Decimal(r['value']) for r in model['records']]+[target];low=max(Decimal(0),min(values)*Decimal('.85'));high=max(values)*Decimal('1.1');high=max(high,low+Decimal(1));x=1.35;w=6.35;top=3.12;bottom=5.88
            def yy(v):return bottom-float((v-low)/(high-low))*(bottom-top)
            def xx(i):return x+w/2 if len(periods)==1 else x+i*w/(len(periods)-1)
            for k in range(5):
                v=low+(high-low)*Decimal(k)/4;ln(x,yy(v),x+w,yy(v),line,.7);t(compact(v.quantize(Decimal('.01'))),.65,yy(v)-.13,.58,.25,8.5,muted,align='right',font='Arial')
            ln(x,yy(target),x+w,yy(target),accent_text,.8,True)
            for j,g in enumerate(groups):
                color=series[j];label_color=label_colors[j];t(short(g,9),1.35+j*1.7,2.7,1.5,.28,11,label_color,True)
                previous=None
                for i,p in enumerate(periods):
                    r=next((r for r in model['records'] if r['group']==g and r['period']==p),None)
                    if r is None:previous=None;continue
                    point=(xx(i),yy(Decimal(r['value'])));dot(*point,color)
                    if previous:ln(*previous,*point,color,2)
                    previous=point
                    if len(periods)<=4 and len(groups)<=2:
                        below=(j==0 and i<len(periods)-1) or (j==1 and i==len(periods)-1)
                        t(compact(r['value']),point[0]-.62,point[1]+(.16 if below else -.4),1.24,.28,10.5,label_color,True,'center','Arial')
            for i,p in enumerate(periods):t(p if len(p)<=5 and len(periods)<=6 else f'{i+1:02}',xx(i)-.32,6.07,.64,.3,10,muted,align='center')
            t('纵轴 '+compact(low.quantize(Decimal('.01')))+'—'+compact(high.quantize(Decimal('.01')))+' '+unit+'；期间简称/序号对应原始顺序。',.95,6.6,6.85,.32,9.5,muted)
            box(8.72,2.67,3.94,4.15,line);t('各期支出合计',9.0,2.94,3.2,.35,17,ink,True)
            max_total=max(Decimal(p['total_amount']) for p in a['periods']) or Decimal(1)
            if len(periods)<=4:
                for i,p in enumerate(a['periods']):
                    by=3.55+i*.67;t(short(p['period'],6),9,by,1.1,.28,10.5,muted);t(compact(p['total_amount']),10.2,by,2.1,.28,13,ink,True,'right','Arial');box(9,by+.36,3.2,.1,paper);box(9,by+.36,float(Decimal(p['total_amount'])/max_total)*3.2,.1,accent if p==model['peak_period'] else series[0])
            else:
                for i,p in enumerate(a['periods']):
                    by=3.52+i*.225;t(f'{i+1:02}',9,by,.27,.18,8.5,muted);box(9.48,by+.04,float(Decimal(p['total_amount'])/max_total)*1.55,.08,accent if p==model['peak_period'] else series[0]);t(compact(p['total_amount']),11.2,by,1.12,.18,8.5,ink,align='right',font='Arial')
            t('期间规模比较 / 单位：'+unit,9,6.47,3.28,.25,8.5 if len(unit)>6 else 10,muted)
        elif role=='exceptions':
            indices=page['exception_indices'];selected=[model['records'][i] for i in indices]
            t('完整金额、单条上限与差额并列；原因和处置结果仍需业务核查。',.7,2.18,11.8,.34,13,muted)
            if not selected:
                t('未发现超出上限的提供记录',.85,3.0,11.5,.75,29,ink,True);t('这不代表已证明投入效率、数据完整或每项费用合理。',.85,4.15,11.5,.65,19,muted)
            for j,r in enumerate(selected):
                by=2.82+j*1.13;box(.7,by,.045,.81,accent);t(f'{r["index"]+1:02}',.95,by+.1,.48,.35,14,accent_text,True,font='Arial')
                label=short(r['group'],7)+' · '+short(r['period'],6)
                t(label,1.6,by,3.2,.42,14 if len(label)>12 else 20,ink,True)
                t('单条上限 '+compact(metric['target'])+' '+unit,1.6,by+.51,3.2,.28,10.5,muted);t(money(r['value']),5.15,by+.02,3.1,.42,21 if len(r['value'])<14 else 16,ink,True,font='Arial');t('记录金额 / '+unit,5.15,by+.51,3,.28,10.5,muted)
                t('+'+money(r['over']),9.2,by,3.1,.47,26 if len(r['over'])<14 else 18,accent_text,True,'right','Arial');t('超出 '+r['over_percent']+'%' if r['over_percent'] is not None else '上限为0，不计算超出比例',9.12,by+.52,3.2,.28,10.5,accent_text,align='right');ln(.95,by+.96,12.55,by+.96)
            t('建议核查路径（尚未执行，不代表已确认原因）',.7,6.35,11.8,.28,10.5,muted)
            for j,label in enumerate(['核对原始记录','确认费用归属','记录处理结论']):t(f'{j+1:02}　'+label,.8+j*4.1,6.67,3.75,.28,13,ink,True)
        elif role=='groups':
            t('同单位金额贡献；份额不直接代表效率或绩效。',.7,2.18,11.8,.34,13,muted);total=Decimal(a['summary']['total_amount']) or Decimal(1)
            for j,g in enumerate(model['groups']):
                by=2.85+j*.85;t(short(g['group'],16),.8,by,3.0,.5,15 if len(g['group'])>16 else 20,ink,True);t(money(g['total_amount']),4.2,by,4.0,.5,23 if len(g['total_amount'])<17 else 17,ink,True,'right','Arial');t((g['share_percent']+'%' if g['share_percent'] is not None else '—')+' / '+str(g['records'])+'条',9.0,by,3.1,.5,14,label_colors[j],align='right');box(.82,by+.61,11.3,.06,line);box(.82,by+.61,float(Decimal(g['total_amount'])/total)*11.3,.06,series[j])
            t('总额 '+money(a['summary']['total_amount'])+' '+unit,.8,6.57,11.3,.3,13,muted)
        elif role=='records':
            node('table',x=.65,y=2.38,w=12.0,h=4.55,headers=page['headers'],rows=page['table'],widths=[2.1,2.1,2.25,2.0,2.0,1.55],size=10.5,fill=paper,headerFill=primary,headerText=on,color=ink,line=line)
        elif role=='basis':
            box(.72,2.49,.05,3.8,accent);t(page['body'][0],1.02,2.5,11.25,2.7,20,ink,valign='top');t(model['definition'],1.02,5.55,11.25,.65,14,muted,valign='top');t('输入SHA256 / '+model['source_sha256'],1.02,6.57,11.3,.23,8.3,muted,font='Arial')
        else:
            t('从数据判断走向可追溯的下一步。',.72,2.45,11.8,.55,23,ink,True)
            for j,label in enumerate(page['body'][:3]):
                by=3.45+j*.75;t(f'{j+1:02}',.8,by,.6,.4,18,accent_text,True,font='Arial');t(label,1.7,by,7.0,.42,22,ink,True);ln(1.7,by+.58,12.1,by+.58)
            t(page['body'][3],.8,6.38,11.4,.48,15,muted)
        page['nodes']=nodes;page['background']=paper
    return plan
