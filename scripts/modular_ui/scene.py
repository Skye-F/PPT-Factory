"""Shared native geometry; pixels for positions, points for text, no legacy engine changes."""
import math

WIDTH, HEIGHT = 1280, 720
BODY = {'x':64, 'y':168, 'w':1152, 'h':480}


class LayoutFitError(ValueError):
    """Content is valid but cannot safely fit this particular layout."""


def plain(value, maximum=80):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum:
        raise ValueError(f'Use nonempty plain text up to {maximum} characters; split dense content')
    if any(ord(c)<32 and c not in '\n\t' for c in value):
        raise ValueError('Control characters are not supported')
    return value


class Page:
    def __init__(self, component, variant, title, colors, font='Microsoft YaHei',part=None):
        self.data={'id':component+'--'+variant+('--'+str(part) if part else ''),'component':component,'variant':variant,
                   'background':colors['paper'],'elements':[],'edges':[],
                   'notes':'公开结构示例，不代表企业数据或实际业务成果。',
                   'sources':['PPT-Factory原创公开组件示例'], 'limits':[]}
        self.colors=colors; self.font=font
        self.text('MODULAR UI / '+component,64,20,1152,22,11,color=colors['muted'])
        self.text(title,64,53,1152,55,32,bold=True)
        self.text('公开组件示例 · '+variant+' · 同一语义数据，原生对象重建',64,115,1152,34,16,color=colors['muted'])

    def add(self, node_type, **fields):
        node={'id':self.data['id']+'-n'+str(len(self.data['elements'])+1),'type':node_type,**fields}
        self.data['elements'].append(node)
        return node['id']

    def text(self,value,x,y,w,h,size=20,color=None,bold=False,align='left'):
        value=plain(value,500)
        # A conservative preflight, followed by real browser and PowerPoint measurement.
        em=size*4/3;lines=1;used=0
        for char in value:
            if char=='\n':lines+=1;used=0;continue
            # One em also bounds wide Latin glyphs; average Latin width could hide clipping.
            advance=em*(.55 if char==' ' else 2.2 if char=='\t' else 1)
            if advance>w:raise LayoutFitError('Text density exceeds layout; split content')
            if used+advance>w:lines+=1;used=0
            used+=advance
        if lines*em*1.2>h+2:raise LayoutFitError('Text density exceeds selected layout; split page or shorten the field')
        return self.add('text',value=value,x=x,y=y,w=w,h=h,
                        fontFace=self.font,fontSize=size,color=color or self.colors['ink'],bold=bold,align=align)

    def shape(self,x,y,w,h,fill=None,shape='rect',stroke=None):
        return self.add('shape',x=x,y=y,w=w,h=h,shape=shape,fill=fill or self.colors['surface'],
                        stroke=stroke or self.colors['border'],radius_px=12 if shape=='roundRect' else 0,
                        trapezoid_inset_px=min(w,h)*.25 if shape=='trapezoid' else 0)

    def box(self,label,x,y,w,h,fill=None,shape='rect',size=18):
        identity=self.shape(x,y,w,h,fill,shape)
        self.text(label,x+12,y+10,w-24,h-20,size,align='center',bold=True)
        return identity

    def line(self,x1,y1,x2,y2,arrow=False,color=None):
        return self.add('line',x1=x1,y1=y1,x2=x2,y2=y2,arrow=arrow,color=color or self.colors['execution-stroke'])

    def chart(self,labels,values,x,y,w,h,kind):
        maximum=max(max(values),1e-9) if any(values) else 1
        raw=maximum/5;base=10**math.floor(math.log10(raw));fraction=raw/base
        step=(1 if fraction<=1.5 else 2 if fraction<=3 else 5 if fraction<=7 else 10)*base
        axis_max=float(f'{math.ceil(maximum/step)*step:.12g}')
        return self.add('chart',x=x,y=y,w=w,h=h,kind=kind,labels=labels,values=values,
                        color=self.colors['ink'],fill=self.colors['knowledge'],border=self.colors['border'],background=self.colors['paper'],fontFace=self.font,fontSize=14,
                        axis_max=axis_max,axis_step=step)

    def edge(self,a,b,segments,arrow=False):
        lines=[]
        for i,(x1,y1,x2,y2) in enumerate(segments):
            lines.append(self.line(x1,y1,x2,y2,arrow and i==len(segments)-1))
        self.data['edges'].append({'from':a,'to':b,'arrow':arrow,'line_ids':lines})

    def finish(self):
        self.text('MODULAR UI · '+self.data['variant']+' · 可编辑线条不自动吸附/重排',64,672,1152,24,11,color=self.colors['muted'])
        validate_page(self.data)
        return self.data


def validate_page(page):
    ids=set()
    for node in page['elements']:
        if node['id'] in ids:raise ValueError('Duplicate object identity')
        ids.add(node['id'])
        if node['type']=='line':
            for k,limit in [('x1',WIDTH),('x2',WIDTH),('y1',HEIGHT),('y2',HEIGHT)]:
                if type(node[k]) not in (int,float) or not math.isfinite(node[k]) or not 0<=node[k]<=limit:
                    raise ValueError('Line outside canvas')
        else:
            x,y,w,h=[node[k] for k in ['x','y','w','h']]
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in (x,y,w,h)) or min(x,y)<0 or min(w,h)<=0 or x+w>WIDTH+.01 or y+h>HEIGHT+.01:
                raise ValueError('Object outside canvas')
    for edge in page['edges']:
        if edge['from'] not in ids or edge['to'] not in ids:raise ValueError('Dangling relationship')
        line_ids={n['id'] for n in page['elements'] if n['type']=='line'}
        if not edge.get('line_ids') or not set(edge['line_ids']).issubset(line_ids):
            raise ValueError('Semantic relationship must have visible native lines')
    return page
