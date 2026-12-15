"""Calendar-accurate plans and explicitly non-quantitative strategy structures."""
from datetime import date,timedelta
from modular_ui.scene import Page,plain,LayoutFitError


def calendar(value):
    plain(value,10)
    return date.fromisoformat(value)


def build(kind,data,variant,colors,title):
    p=Page(kind,variant,title,colors);plain(data['source'],70)
    if kind=='timeline':
        events=data['events'];dates=[calendar(v['date']) for v in events]
        if any(a>b for a,b in zip(dates,dates[1:])):raise ValueError('Confirm chronological order before timeline layout')
        if variant=='horizontal':
            span=(dates[-1]-dates[0]).days
            if not span:raise LayoutFitError('Same-day events need the vertical variant')
            centers=[162+(d-dates[0]).days/span*956 for d in dates]
            if any(b-a<208 for a,b in zip(centers,centers[1:])):raise LayoutFitError('Calendar dates too dense; choose vertical or split')
            p.text('横向位置按日历日期间隔映射',64,172,1152,30,12,color=colors['muted']);p.line(162,360,1118,360)
            for x,event in zip(centers,events):
                p.text(event['date'],x-98,292,196,34,13,align='center')
                p.shape(x-7,353,14,14,fill=colors['knowledge'],shape='ellipse')
                p.text(event['label'],x-98,394,196,98,18,bold=True,align='center')
        else:
            p.text('按事件顺序等距排列，不表示相同时间间隔',64,172,1152,30,12,color=colors['muted'])
            p.line(350,222,350,222+(len(events)-1)*82)
            for i,event in enumerate(events):
                y=188+i*82;p.text(event['date'],64,y+14,240,40,16)
                p.shape(343,y+27,14,14,fill=colors['knowledge'],shape='ellipse');p.text(event['label'],400,y+10,760,64,20,bold=True)
    elif kind=='gantt':
        tasks=data['tasks'];parsed=[]
        for task in tasks:
            start,end=calendar(task['start']),calendar(task['end'])
            if end<start:raise ValueError('Task end precedes its start')
            plain(task['label'],10);plain(task['lane'],8);parsed.append((task,start,end))
        first=min(v[1] for v in parsed);last=max(v[2] for v in parsed);days=(last-first).days+1
        if days>366:raise ValueError('At most 366 calendar days; split the plan')
        p.text('日历日，含结束日 / '+first.isoformat()+' → '+last.isoformat(),64,172,1152,30,12,color=colors['muted'])
        tick_count=min(6,days);ticks=[0] if tick_count==1 else sorted({round(i*(days-1)/(tick_count-1)) for i in range(tick_count)})
        for tick in ticks:
            x=352+(tick+.5)/days*840;p.line(x,238,x,586,color=colors['border'])
            p.text((first+timedelta(days=tick)).strftime('%m-%d'),min(x-50,1116),207,100,28,12,align='center')
        def position(start,end):return 352+(start-first).days/days*840,((end-start).days+1)/days*840
        if variant=='bars':
            for i,(task,start,end) in enumerate(parsed):
                y=246+i*342/len(tasks);x,w=position(start,end)
                p.text(task['lane']+' / '+task['label'],64,y,260,30,15,bold=True)
                p.text(task['start']+'→'+task['end'],64,y+32,260,36,11,color=colors['muted'])
                p.shape(x,y+20,w,24,fill=colors['knowledge'])
        else:
            lanes=list(dict.fromkeys(v[0]['lane'] for v in parsed))
            if len(lanes)>3:raise LayoutFitError('Swimlane supports three lanes; choose bars or split')
            for i,lane in enumerate(lanes):
                row=[v for v in parsed if v[0]['lane']==lane];ordered=sorted(row,key=lambda v:v[1])
                if any(a[2]>=b[1] for a,b in zip(ordered,ordered[1:])):raise LayoutFitError('Overlapping tasks in the same swimlane; choose bars')
                y=246+i*342/len(lanes);p.text(lane,64,y+14,260,50,18,bold=True)
                for task,start,end in row:
                    x,w=position(start,end);p.shape(x,y+6,w,4,fill=colors['knowledge']);p.box(task['label'],x,y+10,w,46,size=15)
                    p.text(task['start']+'→'+task['end'],x,y+64,w,40,11,color=colors['muted'])
        p.data['limits'].append('日历日包含周末，结束日计入宽度；泳道冲突不会自动修改任务日期')
    elif kind=='strategic-roadmap':
        phases=data['phases'];p.text('阶段顺序示意，不按日历或数量比例',64,172,1152,30,12,color=colors['muted']);ids=[];rects=[]
        for i,phase in enumerate(phases):
            plain(phase['label'],12);plain(phase['period'],12)
            if variant=='columns':
                w=(1152-(len(phases)-1)*32)/len(phases);x=64+i*(w+32);y=218;ids.append(p.shape(x,y,w,366));rects.append((x,y,w,366))
                p.text(f'{i+1:02} '+phase['label'],x+16,y+16,w-32,38,18,bold=True)
                p.text(phase['period'],x+16,y+66,w-32,30,14,color=colors['knowledge-text'])
                for j,item in enumerate(phase['items']):p.text(item,x+16,330+j*80,w-32,72,17)
            else:
                y=220+i*360/len(phases);h=min(100,360/len(phases)-12);ids.append(p.shape(64,y,250,h));rects.append((64,y,250,h))
                p.text(f'{i+1:02} '+phase['label'],80,y+6,218,32,16,bold=True);p.text(phase['period'],80,y+44,218,28,12,color=colors['knowledge-text'])
                w=(866-(len(phase['items'])-1)*24)/len(phase['items'])
                for j,item in enumerate(phase['items']):p.box(item,350+j*(w+24),y,w,h,size=16)
        for i in range(len(ids)-1):
            ax,ay,aw,ah=rects[i];bx,by,bw,bh=rects[i+1]
            segment=(ax+aw,ay+42,bx,by+42) if variant=='columns' else (ax+aw/2,ay+ah,bx+bw/2,by)
            p.edge(ids[i],ids[i+1],[segment],True)
    elif kind=='pyramid':
        levels=data['levels'];p.text('层级按输入从上到下；面积不代表业绩或资源数量',64,172,1152,30,12,color=colors['muted'])
        if variant=='triangle':
            p.shape(180,210,460,370,shape='triangle')
            for i in range(1,len(levels)):
                f=i/len(levels);p.line(410-f*230,210+f*370,410+f*230,210+f*370)
            for i,level in enumerate(levels):
                cy=210+(i+.5)/len(levels)*370;right=410+(i+.5)/len(levels)*230
                p.text(str(i+1),394,cy-14,32,28,12,align='center');p.line(right,cy,740,cy)
                p.text(level['label'],760,cy-34,432,32,18,bold=True)
                p.text(level['body'],760,cy+2,432,30,14,color=colors['muted'])
        else:
            for i,level in enumerate(levels):
                w=500+i/(len(levels)-1)*600;y=210+i*370/len(levels);h=370/len(levels)-8;x=640-w/2;top=y+(h-60)/2
                p.shape(x,y,w,h);p.text(level['label'],x+18,top,w-36,30,17,bold=True,align='center')
                p.text(level['body'],x+18,top+34,w-36,26,14,color=colors['muted'],align='center')
    else:raise ValueError('Unknown planning component')
    p.text('来源：'+data['source'],64,602,1152,44,12,color=colors['muted']);p.data['semantic_data']=data
    return p.finish()
