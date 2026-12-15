"""Data components: all inputs retain units, sources and original numeric values."""
import math
from modular_ui.scene import Page, plain,LayoutFitError
from modular_ui.palette import blend, contrast


def number(value,low=0,high=1e9):
    if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
        raise ValueError('Use finite numbers within the component range')
    return value


def series(data):
    if len(data['labels'])!=len(data['values']):raise ValueError('Labels and values need equal lengths')
    if any(any(c in label for c in '\n\r\t') for label in data['labels']):raise ValueError('Series labels must be single-line; place long captions outside the chart')
    for v in data['values']:
        number(v)
        if 0<v<1e-9:raise ValueError('Scale tiny values with an explicit unit before charting')


def build(kind,data,variant,colors,title):
    def validate_text(value):
        if isinstance(value,str):plain(value,500)
        elif isinstance(value,list):
            for item in value:validate_text(item)
        elif isinstance(value,dict):
            for item in value.values():validate_text(item)
    validate_text(data)
    p=Page(kind,variant,title,colors)
    if kind=='data-chart':
        series(data)
        slot=970/len(data['labels'])
        if any(max(len(label),len(str(value)))*14*4/3>slot for label,value in zip(data['labels'],data['values'])):
            raise LayoutFitError('Chart labels exceed layout density; split the series')
        p.chart(data['labels'],data['values'],110,208,1070,368,variant)
    elif kind=='kpi-dashboard':
        metrics=data['metrics'];count=len(metrics)
        for i,m in enumerate(metrics):
            value=number(m['value'],0,10000);target=number(m['target'],0,10000)
            if target==0:raise ValueError('KPI target must be positive')
            ratio=value/target
            if variant=='tiles':
                w=(1152-(count-1)*24)/count;x=64+i*(w+24);p.shape(x,220,w,328)
                p.text(m['label'],x+18,244,w-36,58,18,bold=True);p.text(str(value),x+18,320,w-36,76,40,bold=True)
                p.text(m['unit'],x+18,410,w-36,34,16)
                p.text('目标 '+str(target),x+18,460,w-36,38,15,color=colors['muted'])
                p.shape(x+18,520,w-36,10,fill=colors['border'])
                if ratio>0:p.shape(x+18,520,(w-36)*min(ratio,1),10,fill=colors['knowledge'])
            else:
                gap=420/count;y=188+i*gap;p.text(m['label'],80,y+8,280,48,18,bold=True)
                p.text(str(value),390,y,270,62,30,bold=True);p.text(m['unit'],670,y+12,120,36,16)
                p.text('目标 '+str(target),840,y+12,340,38,16,color=colors['muted'])
                p.shape(80,y+78,1100,8,fill=colors['border'])
                if ratio>0:p.shape(80,y+78,1100*min(ratio,1),8,fill=colors['knowledge'])
        p.data['limits'].append('指标条超过目标时封顶，原始值/目标完整显示；不是绩效判定')
        p.text('目标条只显示至100%；完整值以上述数字为准',64,560,1152,30,12,color=colors['muted'])
    elif kind=='matrix-quadrants':
        points=data['points']
        for v in points:number(v['x'],0,1);number(v['y'],0,1)
        if variant=='quadrants':
            p.shape(190,218,900,350);p.line(640,218,640,568);p.line(190,393,1090,393)
            labels=[]
            for index,point in enumerate(points):
                cx=190+point['x']*900;cy=568-point['y']*350;lx=cx+14 if point['x']<.75 else cx-176;ly=max(228,min(cy-18,514));rect=(lx,ly,162,54)
                if any(not(lx+162<=x or x+w<=lx or ly+54<=y or y+h<=ly) for x,y,w,h in labels):raise LayoutFitError('Dense matrix labels; split or use grouped variant')
                for j,other in enumerate(points):
                    ox,oy=190+other['x']*900,568-other['y']*350
                    if j!=index and lx-6<ox<lx+168 and ly-6<oy<ly+60:
                        raise LayoutFitError('Matrix label would cover a data point; use grouped variant or split')
                labels.append(rect);p.shape(cx-6,cy-6,12,12,fill=colors['knowledge'],shape='ellipse')
                p.shape(*rect,fill=colors['surface'],stroke=colors['surface']);p.text(point['label'],*rect,15)
            p.text(data['x_label']+' →（0—1，中线0.5）',300,578,760,30,14,align='center')
            p.text(data['y_label']+'\n↑ 0—1',64,326,112,110,14)
        else:
            groups=[[],[],[],[]]
            for v in points:groups[(0 if v['y']>=.5 else 2)+(1 if v['x']>=.5 else 0)].append(v)
            for i,group in enumerate(groups):
                x=64+(i%2)*592;y=180+(i//2)*198;p.shape(x,y,560,178)
                p.text(('高' if i<2 else '低')+data['y_label']+' / '+('高' if i%2 else '低')+data['x_label'],x+16,y+12,528,38,17,bold=True)
                value='\n'.join(v['label']+' ('+str(v['x'])+', '+str(v['y'])+')' for v in group) or '无数据点'
                p.text(value,x+16,y+64,528,106,16)
            p.text('按0.5分组；各项保留原始坐标',64,568,1152,28,12,color=colors['muted'])
    elif kind=='funnel':
        series(data)
        p.text('数量映射各层上底宽度；梯形面积不代表数量',64,172,1152,30,12,color=colors['muted'])
        if any(a<b for a,b in zip(data['values'],data['values'][1:])):raise ValueError('Funnel values must be nonincreasing')
        maximum=max(max(data['values']),1);count=len(data['values']);gap=12;h=(370-gap*(count-1))/count
        for i,(label,value) in enumerate(zip(data['labels'],data['values'])):
            y=210+i*(h+gap);p.text(label+'\n'+str(value)+' '+data['unit'],64,y+4,300,h-4,16)
            w=800*value/maximum;x=816-w/2
            if w>0:p.shape(x,y,w,h,fill=colors['surface'],shape='trapezoid' if variant=='trapezoids' else 'rect')
            else:p.line(816,y,816,y+h)
        p.data['limits'].append('数量映射上底宽度；梯形下底按原生预设收窄，面积不是数量编码')
    elif kind=='heatmap':
        rows,cols,values=data['rows'],data['columns'],data['values']
        if len(values)!=len(rows) or any(len(row)!=len(cols) for row in values):raise ValueError('Heatmap needs a rectangular matrix matching labels')
        for row in values:
            for v in row:number(v,0,100)
        gap=12 if variant=='grid' else 28;cgap=12 if variant=='grid' else 0;w=(960-(len(cols)-1)*cgap)/len(cols);h=(330-(len(rows)-1)*gap)/len(rows)
        for j,c in enumerate(cols):p.text(c,256+j*(w+cgap),184,w,38,14,bold=True,align='center')
        for i,(row,values_row) in enumerate(zip(rows,values)):
            y=238+i*(h+gap);p.text(row,64,y+10,176,h-20,15,bold=True)
            for j,value in enumerate(values_row):
                x=256+j*(w+cgap);fill=blend(colors['knowledge'],colors['paper'],value/100)
                ink=max([colors['ink'],colors['paper'],'#000000','#FFFFFF'],key=lambda c:contrast(c,fill))
                p.shape(x,y,w,h,fill=fill);p.text(str(value),x+8,y+10,w-16,h-20,20,color=ink,bold=True,align='center')
        p.data['limits'].append('颜色映射0—100，非自动好坏判定；文字色按单元格填充对比派生')
        p.text('颜色仅映射0—100，不自动判定好坏',64,570,1152,26,12,color=colors['muted'])
    elif kind=='ranking-score':
        items=data['items']
        for v in items:number(v['value'],0,100)
        ordered=sorted(items,key=lambda v:v['value'],reverse=True)
        for i,item in enumerate(ordered):
            y=198+i*(380/len(items));p.text(str(i+1),64,y,52,40,16,color=colors['muted']);p.text(item['label'],132,y,226,42,17)
            length=item['value']/100*650
            if variant=='bars':
                if length:p.shape(390,y+4,length,28,fill=colors['knowledge'])
            else:
                p.line(390,y+20,1040,y+20,color=colors['border']);p.shape(390+length-7,y+13,14,14,fill=colors['knowledge'],shape='ellipse')
            p.text(str(item['value'])+' '+data['unit'],1060,y,156,42,16,bold=True)
        p.data['limits'].append('按原值降序稳定展示；序号为展示位置，不对同分强行判定优劣')
        p.text('评分尺度：0—100；序号仅表示展示位置',64,568,1152,28,12,color=colors['muted'])
    else:raise ValueError('Unknown data component')
    p.text('单位：'+data['unit']+'；来源：'+data['source'],64,602,1152,44,12,color=colors['muted'])
    p.data['semantic_data']=data
    return p.finish()
