"""Media-first layouts and native prompt, dialogue and comparison structures."""
import copy
import math
from modular_ui.scene import Page,plain,BODY,LayoutFitError
from modular_ui.assets import snapshot,contain,focus,coverage


def picture(p,asset,box,role='original',crop=None):
    if asset is None:
        x,y,w,h=box;p.shape(x,y,w,h);p.text('素材占位 · 请补充真实图片',x+20,y+h/2-36,w-40,72,20,align='center')
        p.data['limits'].append('缺少素材；占位符不计为实际图片或成果。');return None
    size=(asset['width'],asset['height']) if crop is None else (asset['width']*crop[2],asset['height']*crop[3])
    x,y,w,h=contain(*size,box)
    return p.add('picture',x=x,y=y,w=w,h=h,asset=asset,role=role,crop=crop)


def original(p,asset,box=(64,168,1152,480)):
    return picture(p,asset,box)


def note(p,text):
    p.text(text,64,642,1152,26,11,color=p.colors['muted'])


def finish(p,data):
    p.data['semantic_data']=copy.deepcopy(data);p.data['sources']=[data['source']]
    if any(n['type'] in ('picture','video') or '素材占位' in n.get('value','') for n in p.data['elements']):
        p.data['media_coverage']=coverage(p.data,BODY)
        if p.data['media_coverage']['status']!='within_target':p.data['limits'].append('实际原图可见面积不在70%—85%建议区间：保留原比例，按内容决定留白、换布局或拆页，不拉伸裁切。')
    return p.finish()


def build(kind,data,variant,colors,title):
    plain(data['source'],70);p=Page(kind,variant,title,colors)
    if kind in ('interface-annotation','zoom-detail','full-result'):
        asset=snapshot(data['image'])
        if kind=='interface-annotation':
            if variant=='sidecar':original(p,asset,(64,168,900,470))
            else:original(p,asset,(64,168,1152,470))
            node=next((n for n in p.data['elements'] if n['type']=='picture'),None)
            badges=[]
            for i,item in enumerate(data['annotations']):
                plain(item['label'],14);x,y=item['point']
                bounds=focus(item['bounds'])
                if not all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in (x,y)):raise ValueError('Annotation point outside image')
                if not(bounds[0]<=x<=bounds[0]+bounds[2] and bounds[1]<=y<=bounds[1]+bounds[3]):raise ValueError('Annotation anchor must lie inside its confirmed control bounds')
                if node:
                    px=node['x']+x*node['w'];py=node['y']+y*node['h']
                    # Keep the full badge inside the image; reject rather than silently move its anchor.
                    if not(node['x']+13<=px<=node['x']+node['w']-13 and node['y']+13<=py<=node['y']+node['h']-13):raise ValueError('Annotation badge too close to image edge')
                    if any(abs(px-a)<28 and abs(py-b)<28 for a,b in badges):raise ValueError('Annotation badges overlap; split or explicitly consolidate the annotations')
                    badges.append((px,py))
                if variant=='sidecar':
                    labelx,labely=990,204+i*112
                    p.text(item['label'],labelx+34,labely,182,90,16)
                else:
                    side=0 if x<.5 else 1;labelx=64 if not side else 1084
                    if node and ((not side and node['x']<202) or (side and node['x']+node['w']>1070)):raise LayoutFitError('Pins need side gutters; choose sidecar or split')
                    labely=190+i*120;p.text(item['label'],labelx,labely+34,132,62,14)
                badge_x=labelx+13;badge_y=labely+13
                if node:
                    ax=node['x']+bounds[0]*node['w'];ay=node['y']+bounds[1]*node['h'];aw=bounds[2]*node['w'];ah=bounds[3]*node['h']
                    if ax+aw+34>node['x']+node['w']:raise ValueError('Control needs space for an external region label; choose a different annotation page')
                    for a,b,c,d in [(ax,ay,ax+aw,ay),(ax+aw,ay,ax+aw,ay+ah),(ax+aw,ay+ah,ax,ay+ah),(ax,ay+ah,ax,ay)]:p.line(a,b,c,d,color=colors['knowledge-stroke'])
                    # A controlled badge stays readable on arbitrary screenshot backgrounds, outside the target.
                    p.line(ax+aw,ay+ah/2,ax+aw+6,ay+ah/2,color=colors['knowledge-stroke'])
                    p.shape(ax+aw+6,ay+ah/2-13,26,26,fill=colors['paper'],stroke=colors['knowledge-stroke'])
                    p.text(str(i+1),ax+aw+10,ay+ah/2-11,18,24,11,bold=True)
                # Numbered opaque labels live in the gutter, never on top of the control text.
                p.shape(badge_x-13,badge_y-13,26,26,fill=colors['paper'],shape='ellipse',stroke=colors['knowledge-stroke'])
                p.text(str(i+1),badge_x-9,badge_y-10,18,22,11,bold=True,align='center')
            note(p,'标注可编辑；图片保持原比例；请根据已确认素材核对操作位置。')
        elif kind=='zoom-detail':
            crop=focus(data['focus']);original(p,asset,(64,168,1152 if variant=='inset' else 880,470))
            zbox=(970,450,246,140) if variant=='inset' else (970,168,246,400)
            zoom_id=picture(p,asset,zbox,'zoom_duplicate',crop)
            p.text('局部放大',1078 if variant=='inset' else 970,590,138 if variant=='inset' else 246,32,12 if variant=='inset' else 16,bold=True)
            if asset:
                node=next(n for n in p.data['elements'] if n['type']=='picture');x=node['x']+crop[0]*node['w'];y=node['y']+crop[1]*node['h'];w=crop[2]*node['w'];h=crop[3]*node['h']
                zoom=next(n for n in p.data['elements'] if n['id']==zoom_id)
                if zoom['w']<=w+1:raise LayoutFitError('Selected focus would not be enlarged; choose a smaller focus or a dedicated detail page')
                p.data['zoom_factor']=zoom['w']/w
                for a,b,c,d in [(x,y,x+w,y),(x+w,y,x+w,y+h),(x+w,y+h,x,y+h),(x,y+h,x,y)]:p.line(a,b,c,d,color=colors['notice-stroke'])
            note(p,'完整原图保留；仅放大用户指定区域，副本不计入原图展示比例。')
        else:
            original(p,asset,(64,168,1152 if variant=='contain' else 900,470))
            if variant=='caption':p.text(data['caption'],990,210,216,340,18)
            else:note(p,data['caption'])
    elif kind=='before-after':
        assets=[snapshot(data[k]) for k in ('before','after')]
        labels=[data['before_label'],data['after_label']]
        if variant=='separate':
            pages=[]
            for i,(asset,label) in enumerate(zip(assets,labels),1):
                pp=Page(kind,variant,title+' · '+label,colors,part=i);original(pp,asset,(64,168,1152,470));note(pp,'独立演示页 '+str(i)+'/2 · '+label+' · 两份素材独立可追溯')
                pages.append(finish(pp,data))
            return pages
        for i,(asset,label) in enumerate(zip(assets,labels)):
            x=64+i*588;p.text(label,x,174,564,40,20,bold=True);picture(p,asset,(x,226,564,400))
        note(p,'同尺度容器、原比例；并排显示空间不足时，选择 separate 拆为两页。')
    elif kind=='prompt-panel':
        sections=data['sections']
        for i,item in enumerate(sections):
            if variant=='blocks':x,y,w,h=64,176+i*112,1152,104
            else:x,y,w,h=64+(i%2)*588,176+(i//2)*232,564,216
            if variant=='annotated':p.shape(x,y,w,h)
            p.text(item['label'],x+16,y+8,w-32,34,17,bold=True,color=colors['knowledge-text'])
            p.text(item['text'],x+16,y+47,w-32,h-51,18)
        p.data['limits'].append('提示词是展示内容，不在组件渲染时执行；密集长文需拆页。')
    elif kind=='ai-conversation':
        messages=data['messages']
        if any(m['role']!=('user' if i%2==0 else 'assistant') for i,m in enumerate(messages)):raise ValueError('Dialogue must start with user and alternate; retain confirmed conversation order')
        for i,item in enumerate(messages):
            if variant=='bubbles':x,y,w,h=64+(80 if i%2 else 0),174+i*112,1072,102
            else:x,y,w,h=64+(i%2)*588,174+(i//2)*232,564,214
            p.shape(x,y,w,h,shape='roundRect');p.text(str(i+1)+' · '+('用户' if item['role']=='user' else 'AI'),x+18,y+8,w-36,28,13,color=colors['knowledge-text'],bold=True)
            p.text(item['text'],x+18,y+42,w-36,h-48,18)
        p.data['limits'].append('对话仅用于展示，不自动执行；是否为真实对话以本页来源和备注为准。')
    elif kind=='video':
        video=snapshot(data['video'],'video');poster=snapshot(data['poster']);box=(64,168,1152 if variant=='poster' else 900,470)
        if video and poster:
            if abs(video['width']/video['height']-poster['width']/poster['height'])>.02:raise ValueError('Poster and decoded video aspect ratios differ')
            x,y,w,h=contain(video['width'],video['height'],box);p.add('video',x=x,y=y,w=w,h=h,asset=video,poster=poster,role='original')
            p.data['limits'].append('本地MP4嵌入；浏览器解码与PowerPoint实际播放分别验收。')
        else:picture(p,None,box);p.data['limits'].append('视频或封面缺失，不编造播放结果。')
        if variant=='caption':p.text(data['caption'],990,210,216,340,18)
        else:note(p,data['caption'])
    elif kind=='comparison-table':
        headers=data['headers'];rows=data['rows'];widths=data['widths'];highlight=data['highlight_row'] if variant=='highlight' else None
        if len(widths)!=len(headers) or abs(sum(widths)-1)>.000001 or any(v<.15 for v in widths):raise ValueError('Column fractions must match headers, sum to 1 and each be >= .15')
        if any(len(row)!=len(headers) for row in rows):raise ValueError('Table rows must be rectangular, never silently pad or omit cells')
        if data['highlight_row'] is not None and not 0<=data['highlight_row']<len(rows):raise ValueError('Highlight row outside table')
        height=420;rowh=height/(len(rows)+1);x=64
        for c,fraction in enumerate(widths):
            for r,row in enumerate([headers,*rows]):
                p.text(row[c],x+12,184+r*rowh+10,1152*fraction-24,rowh-20,17,bold=r==0)
                p.data['elements'].pop() # Preflight only; actual editable text lives inside the table cell.
            x+=1152*fraction
        p.add('table',x=64,y=184,w=1152,h=height,headers=headers,rows=rows,widths=widths,row_height=rowh,
              highlight_row=highlight,fontFace=p.font,fontSize=17,color=colors['ink'],fill=colors['paper'],header_fill=colors['surface'],
              highlight_fill=colors['surface'],border=colors['border'])
        note(p,'原生表格；列宽和单元格内容保留，可在PowerPoint中编辑。')
    else:raise ValueError('Unknown media component')
    return finish(p,data)
