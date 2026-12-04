"""Build a local approximate preview; actual PowerPoint images remain authoritative."""

import html
import json


def scene_html(scene):
    pages = []
    for index, page in enumerate(scene["slides"]):
        nodes = []
        for node in page["elements"]:
            style = node["style"]
            css = f"left:{node['x']*96}px;top:{node['y']*96}px;width:{node['w']*96}px;height:{node['h']*96}px;"
            css += f"color:#{style['color']};font-size:{style['fontSize']*96/72}px;font-family:{html.escape(style['fontFace'], quote=True)};"
            css += f"font-weight:{700 if style.get('bold') else 400};text-align:{style.get('align', 'left')};"
            if "fill" in style:
                css += f"background:#{style['fill']};"
            if node["type"] == "text":
                value = html.escape(node["value"])
            elif node["type"] == "shape":
                value = ""
                if node["shape"] == "ellipse":
                    css += "border-radius:50%;"
                if style.get("lineColor"):
                    css += f"border:{style.get('lineWidth', 1)*96/72}px solid #{style['lineColor']};"
            elif node["type"] == "table":
                value = '<table>' + ''.join('<tr>'+''.join('<td>'+html.escape(cell)+'</td>' for cell in row)+'</tr>' for row in node["value"])+'</table>'
            else:
                chart = node["value"]
                maximum = max(max(chart["values"]), 1)
                value = '<div class="bars">' + ''.join(f'<div><span>{html.escape(label)}</span><i style="width:{value/maximum*65}%;background:#{style["color"]}"></i><b>{value}</b></div>' for label, value in zip(chart["labels"], chart["values"])) + '</div>'
            nodes.append(f'<div class="element" style="{css}">{value}</div>')
        pages.append(f'<section aria-label="第{index+1}页"><h2>{index+1}. {html.escape(page["id"])}</h2><div class="frame"><div class="canvas" style="background:#{page["background"]}">'+''.join(nodes)+'</div></div></section>')
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'">
<title>内容样张 · PPT-Factory</title><style>body{margin:0;background:#e9eef5;color:#142236;font:16px/1.5 "Microsoft YaHei",sans-serif}header,main{max-width:1280px;margin:auto;padding:20px}header{background:white}h1{font-size:24px;margin:0}p{margin:8px 0}h2{font-size:16px}.frame{width:100%;aspect-ratio:16/9;overflow:hidden;position:relative;border:1px solid #bcc9da}.canvas{width:1280px;height:720px;transform-origin:top left;position:relative}.element{position:absolute;box-sizing:border-box;white-space:pre-wrap;line-height:1.25}table{border-collapse:collapse;width:100%;height:100%}td{border:1px solid #a4b4c8;padding:8px}.bars{display:flex;flex-direction:column;gap:16px}.bars>div{display:flex;align-items:center;gap:16px}.bars span{width:20%}.bars i{display:block;height:28px}.bars b{font-weight:400}section{margin-bottom:24px}</style><header><h1>使用实际内容的参数样张</h1><p>这是 HTML 近似预览，字体、表格与图表可能有差异；正式确认请查看本轮 PowerPoint 实际渲染。</p><p>制作方式：''' + html.escape(scene["mode"]) + '</p></header><main>'+''.join(pages)+'''</main><script>function resize(){document.querySelectorAll('.frame').forEach(f=>f.firstElementChild.style.transform='scale('+f.clientWidth/1280+')')}addEventListener('resize',resize);resize();</script></html>'''


def rendered_html(images):
    import base64
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PowerPoint 实际渲染</title><style>body{background:#e9eef5;font:16px/1.5 "Microsoft YaHei",sans-serif;margin:24px}main{max-width:1280px;margin:auto}img{width:100%;height:auto;display:block;border:1px solid #a8b7c9;margin-bottom:24px}</style><main><h1>本轮 PowerPoint 实际渲染</h1><p>逐页检查文字、排版、数据和备注后，再确认此版本。</p>']
    for index, path in enumerate(images):
        parts.append(f'<h2>第{index+1}页</h2><img alt="第{index+1}页实际渲染" src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}">')
    return ''.join(parts)+'</main></html>'
