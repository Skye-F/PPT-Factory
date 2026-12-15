"""Offline fixed-canvas preview of the same nodes used for native PPTX."""
import html


def render(scene,actual_preview=None,exploration=False):
    esc=lambda v:html.escape(str(v),quote=True)
    sections=[]
    for page in scene['slides']:
        nodes=[]
        for n in page['elements']:
            name=esc(n['id'])
            if n['type']=='line':
                marker='arrow-'+name
                nodes.append(f'<svg class="scene-line" viewBox="0 0 1280 720"><defs><marker id="{marker}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10z" fill="{n["color"]}"/></marker></defs><line x1="{n["x1"]}" y1="{n["y1"]}" x2="{n["x2"]}" y2="{n["y2"]}" stroke="{n["color"]}" stroke-width="2"'+(f' marker-end="url(#{marker})"' if n['arrow'] else '')+'/></svg>')
                continue
            style=f'left:{n["x"]}px;top:{n["y"]}px;width:{n["w"]}px;height:{n["h"]}px;'
            if n['type']=='chart':
                width,height=n['w'],n['h'];left,top=68,30;pw,ph=width-100,height-94;maximum=n['axis_max'];parts=[]
                size=n['fontSize']*4/3
                for i in range(round(maximum/n['axis_step'])+1):
                    value=i*n['axis_step'];y=top+ph*(1-value/maximum)
                    parts.append(f'<line x1="{left}" y1="{y}" x2="{left+pw}" y2="{y}" stroke="{n["border"]}"/><text x="{left-10}" y="{y+5}" text-anchor="end" font-size="{size}" fill="{n["color"]}">{value:.3g}</text>')
                points=[]
                for i,(label,value) in enumerate(zip(n['labels'],n['values'])):
                    x=left+(i+.5)*pw/len(n['labels']);y=top+ph-value/maximum*ph;points.append((x,y))
                    if n['kind']=='bar':parts.append(f'<rect x="{x-pw/len(n["labels"])*.275}" y="{y}" width="{pw/len(n["labels"])*.55}" height="{top+ph-y}" fill="{n["fill"]}"/>')
                    else:parts.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{n["fill"]}"/>')
                    parts.append(f'<text x="{x}" y="{y-10}" text-anchor="middle" font-size="{size}" fill="{n["color"]}">{esc(value)}</text><text x="{x}" y="{height-20}" text-anchor="middle" font-size="{size}" fill="{n["color"]}">{esc(label)}</text>')
                if n['kind']=='line':parts.insert(0,'<polyline points="'+' '.join(f'{x},{y}' for x,y in points)+f'" fill="none" stroke="{n["fill"]}" stroke-width="3"/>')
                nodes.append(f'<svg class="scene-shape" data-chart="{name}" viewBox="0 0 {width} {height}" style="{esc(style)}">'+''.join(parts)+'</svg>')
            elif n['type']=='picture':
                image=n['asset'];crop=n.get('crop');inner='width:100%;height:100%;'
                if crop:inner=f'position:absolute;width:{100/crop[2]}%;height:{100/crop[3]}%;left:{-100*crop[0]/crop[2]}%;top:{-100*crop[1]/crop[3]}%;'
                nodes.append(f'<div class="scene-shape scene-picture" data-node="{name}" style="{esc(style)}overflow:hidden"><img alt="本地原始图片" src="{image["data"]}" style="{inner}"></div>')
            elif n['type']=='video':
                nodes.append(f'<video class="scene-shape scene-video" data-node="{name}" style="{esc(style)}" src="{n["asset"]["data"]}" poster="{n["poster"]["data"]}" controls preload="metadata" playsinline></video>')
            elif n['type']=='table':
                cells=[]
                for r,row in enumerate([n['headers'],*n['rows']]):
                    x=0
                    for c,text in enumerate(row):
                        fill=n['header_fill'] if r==0 else n['highlight_fill'] if r-1==n['highlight_row'] else n['fill']
                        cs=f'position:absolute;left:{x}px;top:{r*n["row_height"]}px;width:{n["w"]*n["widths"][c]}px;height:{n["row_height"]}px;padding:10px 12px;border:1px solid {n["border"]};background:{fill};font-family:"{n["fontFace"]}",Arial,sans-serif;font-size:{n["fontSize"]}pt;color:{n["color"]};font-weight:{700 if r==0 else 400};white-space:pre-wrap;line-height:1.2;overflow:hidden;'
                        cells.append(f'<div role="cell" data-cell="{r}-{c}" style="{esc(cs)}">{esc(text)}</div>');x+=n['w']*n['widths'][c]
                nodes.append(f'<div role="table" class="scene-shape scene-table" data-node="{name}" style="{esc(style)}">'+''.join(cells)+'</div>')
            elif n['type']=='text':
                style+=f'font-family:"{esc(n["fontFace"])}",Arial,sans-serif;font-size:{n["fontSize"]}pt;color:{n["color"]};font-weight:{700 if n["bold"] else 400};text-align:{n["align"]};'
                nodes.append(f'<div class="scene-text" data-node="{name}" style="{esc(style)}">{esc(n["value"])}</div>')
            elif n['type']=='shape':
                if n['shape']=='triangle':
                    w,h=n['w'],n['h']
                    nodes.append(f'<svg class="scene-shape" data-node="{name}" viewBox="0 0 {w} {h}" style="{esc(style)}"><polygon points="{w/2},0 {w},{h} 0,{h}" fill="{n["fill"]}" stroke="{n["stroke"]}"/></svg>')
                    continue
                if n['shape']=='trapezoid':
                    w,h=n['w'],n['h']
                    inset=n['trapezoid_inset_px']
                    nodes.append(f'<svg class="scene-shape" data-node="{name}" viewBox="0 0 {w} {h}" style="{esc(style)}"><polygon points="0,0 {w},0 {w-inset},{h} {inset},{h}" fill="{n["fill"]}" stroke="{n["stroke"]}"/></svg>')
                    continue
                radius='50%' if n['shape']=='ellipse' else str(n['radius_px'])+'px' if n['shape']=='roundRect' else '0'
                style+=f'background:{n["fill"]};border:1px solid {n["stroke"]};border-radius:{radius};'
                nodes.append(f'<div class="scene-shape" data-node="{name}" style="{style}"></div>')
            else:raise ValueError('HTML renderer does not support node: '+n['type'])
        heading=page.get("display_title",page["component"]+" / "+page["variant"])
        sections.append(f'<section id="{esc(page["id"])}"><h2>{esc(heading)}</h2><div class="frame"><div class="canvas" data-page="{esc(page["id"])}" style="background:{page["background"]}">'+''.join(nodes)+'</div></div></section>')
    navigation=('<nav aria-label="页面导航">'+''.join(f'<a href="#{esc(p["id"])}">{i+1} · {esc(p.get("display_title",p["id"]))}</a>' for i,p in enumerate(scene['slides']))+'</nav>') if scene.get('mode')=='modular-ui' else ''
    document_title=esc(scene.get('title','Modular UI 预览'))
    preview_message='HTML为近似预览；正式确认前请查看实际PowerPoint渲染。'
    if exploration:preview_message='当前仅为HTML探索稿，尚未完成PowerPoint实际渲染，不能正式交付。'
    if actual_preview is not None:
        if actual_preview!='actual.html':raise ValueError('Actual preview must be the registered local actual.html')
        preview_message+=' <a href="actual.html">查看实际PowerPoint渲染</a>'
    view_title='文稿预览' if scene.get('mode')=='modular-ui' else '组件预览'
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; img-src data:; media-src data:; base-uri 'none'"><title>'''+document_title+'''</title><style>*{box-sizing:border-box}body{margin:0;background:#EDF1F5;color:#203B54;font-family:"Microsoft YaHei",Arial,sans-serif}.toolbar,.pages{max-width:1328px;margin:auto;padding:24px}.toolbar{background:white}.toolbar p{margin:8px 0}nav{display:flex;gap:8px 16px;flex-wrap:wrap;margin-top:16px}nav a{color:inherit}button,select{font:inherit}section{margin-bottom:32px}section h2{font-size:16px}.frame{width:100%;aspect-ratio:16/9;overflow:hidden}.canvas{width:1280px;height:720px;position:relative;transform-origin:0 0}.scene-text,.scene-shape{position:absolute}.scene-text{white-space:pre-wrap;overflow:hidden;line-height:1.2}.scene-line{position:absolute;inset:0;width:1280px;height:720px;pointer-events:none}.frame.natural{height:75vh;aspect-ratio:auto;overflow:auto}@media(max-width:600px){.toolbar,.pages{padding:16px}}</style><div class="toolbar"><b>Modular UI / '''+view_title+'''</b><p>'''+preview_message+'''</p><label>查看尺寸 <select id="view"><option value="fit">适应屏幕（缩略）</option><option value="natural">原始尺寸，可横向查看</option></select></label>'''+navigation+'''</div><div class="pages">'''+''.join(sections)+'''</div><script>function resize(){const natural=document.getElementById('view').value==='natural';document.querySelectorAll('.frame').forEach(f=>{f.classList.toggle('natural',natural);f.firstElementChild.style.transform='scale('+(natural?1:f.clientWidth/1280)+')'})}document.getElementById('view').addEventListener('change',resize);addEventListener('resize',resize);resize();</script></html>'''
