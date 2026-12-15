"""First six component builders. Both renderers consume the resulting shared scene."""
import math
from modular_ui.scene import Page, plain,LayoutFitError


def array(value,low,high):
    if not isinstance(value,list) or not low<=len(value)<=high:
        raise ValueError(f'Use {low}–{high} items; split dense content into another slide')
    return value


def tree_data(data):
    nodes=array(data['nodes'],2,10); by_id={};children={};root=[]
    for n in nodes:
        identity=plain(n['id'],24);plain(n['label'],12)
        if identity in by_id:raise ValueError('Duplicate hierarchy node')
        by_id[identity]=n;children[identity]=[]
    for n in nodes:
        parent=n.get('parent')
        if parent is None:root.append(n['id'])
        elif parent not in by_id:raise ValueError('Unknown parent')
        else:children[parent].append(n['id'])
    if len(root)!=1:raise ValueError('Hierarchy needs exactly one root')
    seen=set();active=set();depth={};leaves=[]
    def visit(identity,level):
        if identity in active:raise ValueError('Hierarchy contains a cycle')
        if level>2:raise ValueError('At most three levels; split the hierarchy')
        active.add(identity);seen.add(identity);depth[identity]=level
        for c in children[identity]:visit(c,level+1)
        if not children[identity]:leaves.append(identity)
        active.remove(identity)
    visit(root[0],0)
    if len(seen)!=len(nodes):raise ValueError('Hierarchy contains disconnected nodes or a cycle')
    if len(leaves)>6:raise ValueError('At most six leaf nodes; split the hierarchy')
    return by_id,children,root[0],depth,leaves


def hierarchy(page,data,horizontal=False):
    nodes,children,root,depth,leaves=tree_data(data)
    slots={k:i+.5 for i,k in enumerate(leaves)}
    def slot(k):
        if k not in slots:slots[k]=sum(slot(c) for c in children[k])/len(children[k])
        return slots[k]
    slot(root);max_depth=max(depth.values());pos={};ids={};visible={}
    for k in nodes:
        if horizontal:
            w,h=240,min(72,440/len(leaves)-8);x=64+depth[k]*(1152-w)/max_depth;y=188+slots[k]*440/len(leaves)-h/2
        else:
            w,h=min(250,1152/len(leaves)-16),76;x=64+slots[k]*1152/len(leaves)-w/2;y=190+depth[k]*330/max_depth
        pos[k]=(x,y,w,h)
    # Draw edges first so labels and filled nodes stay legible.
    for k,n in nodes.items():
        if n.get('parent') is None:continue
        ax,ay,aw,ah=pos[n['parent']];bx,by,bw,bh=pos[k]
        if horizontal:
            mid=(ax+aw+bx)/2;segments=[(ax+aw,ay+ah/2,mid,ay+ah/2),(mid,ay+ah/2,mid,by+bh/2),(mid,by+bh/2,bx,by+bh/2)]
        else:
            mid=(ay+ah+by)/2;segments=[(ax+aw/2,ay+ah,ax+aw/2,mid),(ax+aw/2,mid,bx+bw/2,mid),(bx+bw/2,mid,bx+bw/2,by)]
        visible[k]=[page.line(*s) for s in segments]
    for k,n in nodes.items():ids[k]=page.box(n['label'],*pos[k],size=17)
    for k,n in nodes.items():
        if n.get('parent') is not None:page.data['edges'].append({'from':ids[n['parent']],'to':ids[k],'arrow':False,'line_ids':visible[k]})


def build(kind,data,variant,colors,title):
    p=Page(kind,variant,title,colors)
    if kind=='concept-card':
        items=array(data['items'],1,6);cols=min(len(items),3);rows=math.ceil(len(items)/cols);w=(1152-(cols-1)*32)/cols;h=(440-(rows-1)*28)/rows
        for i,v in enumerate(items):
            plain(v['title'],12);plain(v['body'],48);x=64+(i%cols)*(w+32);y=184+(i//cols)*(h+28)
            if variant=='card':p.shape(x,y,w,h,shape='roundRect')
            p.text(f'{i+1:02}',x+16,y+12,w-32,28,13,color=colors['knowledge-text'])
            p.text(v['title'],x+16,y+48,w-32,52,22,bold=True)
            p.text(v['body'],x+16,y+110,w-32,h-118,18,color=colors['muted'])
    elif kind=='process-loop':
        steps=array(data['steps'],2,6);w=(1152-(len(steps)-1)*36)/len(steps);ids=[]
        for i,s in enumerate(steps):
            plain(s,12);x=64+i*(w+36);ids.append(p.box(s,x,280,w,126,size=18))
            p.text(f'{i+1:02}',x,224,w,32,14,color=colors['knowledge-text'])
        for i in range(len(ids)-1):p.edge(ids[i],ids[i+1],[(64+i*(w+36)+w,343,64+(i+1)*(w+36),343)],True)
        if variant=='closed':
            p.edge(ids[-1],ids[0],[(1216-w/2,406,1216-w/2,532),(1216-w/2,532,64+w/2,532),(64+w/2,532,64+w/2,406)],True)
            p.text('反馈后调整输入',440,552,400,40,18,color=colors['execution-text'],align='center')
    elif kind=='radial-relation':
        plain(data['root'],12);children=array(data['children'],2,6)
        for v in children:plain(v,12)
        centers=[]
        if variant=='radial':
            root=(520,362,240,92)
            for i,v in enumerate(children):
                a=-math.pi/2+2*math.pi*i/len(children);centers.append((640+420*math.cos(a)-112,408+170*math.sin(a)-38,224,76))
        else:root=(84,362,280,92);centers=[(780,180+i*(440/len(children)),400,72) for i in range(len(children))]
        root_id='';edges=[];visible=[]
        for rect in centers:
            x,y,w,h=rect;cx,cy=x+w/2,y+h/2;rx,ry=root[0]+root[2]/2,root[1]+root[3]/2
            # Connect at the node boundary rather than drawing through labels.
            dx,dy=cx-rx,cy-ry;t=min(root[2]/2/max(abs(dx),.001),root[3]/2/max(abs(dy),.001));u=min(w/2/max(abs(dx),.001),h/2/max(abs(dy),.001))
            edges.append((rx+t*dx,ry+t*dy,cx-u*dx,cy-u*dy));visible.append(p.line(*edges[-1]))
        root_id=p.box(data['root'],*root,size=21)
        for v,rect,line_id in zip(children,centers,visible):
            child_id=p.box(v,*rect,size=18);p.data['edges'].append({'from':root_id,'to':child_id,'arrow':False,'line_ids':[line_id]})
    elif kind in ('file-hierarchy','org-chart'):
        nodes,children,root,depth,leaves=tree_data(data)
        if kind=='file-hierarchy' and variant=='columns':
            branches=children[root]
            if len(branches)>3:raise LayoutFitError('Columns supports at most three top-level branches')
            root_id=p.box(nodes[root]['label'],416,180,448,66,size=21);w=(1152-(len(branches)-1)*32)/len(branches)
            for i,k in enumerate(branches):
                if len(children[k])>2:raise LayoutFitError('Columns supports two children per branch; split dense content')
                x=64+i*(w+32);child_id=p.box(nodes[k]['label'],x,296,w,72,size=18);p.edge(root_id,child_id,[(640,246,x+w/2,296)])
                for j,c in enumerate(children[k]):
                    cy=400+j*88
                    # An external left gutter keeps every parent-child branch visible.
                    segments=[(x+w/2,368,x+w/2,384),(x+w/2,384,x+16,384),(x+16,384,x+16,cy+34),(x+16,cy+34,x+44,cy+34)]
                    cid=p.box(nodes[c]['label'],x+44,cy,w-44,68,size=17)
                    p.edge(child_id,cid,segments)
                    if children[c]:raise ValueError('Columns supports three levels only')
        else:hierarchy(p,data,variant=='left-right')
    elif kind=='step-ladder':
        steps=array(data['steps'],2,5)
        for i,s in enumerate(steps):
            plain(s,12)
            if variant=='staircase':
                w=min(270,1152/len(steps)-12);x=64+i*(1152-w)/(len(steps)-1);y=508-i*62;h=140+i*62
                p.shape(x,y,w,h);p.text(f'{i+1:02}',x+16,y+12,w-32,28,14,color=colors['knowledge-text']);p.text(s,x+16,y+54,w-32,74,18,bold=True)
            else:
                y=178+i*90;p.text(f'{i+1:02}',96,y+12,80,42,22,color=colors['knowledge-text'],bold=True);p.box(s,212,y,900,74,size=20)
    else:raise ValueError('Unknown component implementation')
    p.data['semantic_data']=data
    return p.finish()
