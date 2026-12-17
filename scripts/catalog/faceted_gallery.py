"""Private faceted presentation over immutable registered sources and explicit colorways."""
import argparse,base64,hashlib,json,re
from pathlib import Path
from PIL import Image
from pptx import Presentation
from assets import Library,ROOT,bounded,dependencies,live_file,sha,read

COLORS={'black':'#20272E','white':'#FFFFFF','gray':'#9BA6AE','purple':'#8D61C7','blue':'#4B8DDD','green':'#50B67B','yellow':'#F4C649','orange':'#EA9145','brown':'#895C42','cream':'#FFF1CE','red':'#E85C60','pink':'#F393B8'}
STYLES={'corporate':'商务专业','minimal':'简约留白','editorial':'杂志叙事','technical':'科技数字','expressive':'创意表达','modular':'信息可视化'}
INDUSTRIES={'general':'通用','manufacturing':'制造业','environment':'环境与安全','training':'教育与培训'}

def plain(value,limit=100):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):raise ValueError('Use a bounded plain-text family label')
    return value

def encoded(value):return json.dumps(value,ensure_ascii=False).replace('<','\\u003c').replace('&','\\u0026').replace('\u2028','\\u2028').replace('\u2029','\\u2029')

def item(library,record,output):
    for dependency in dependencies(record):live_file(dependency)
    source=live_file(record['source']);kind=source.suffix.lower();images=[];pixels=[]
    for preview in record['previews']:
        path=live_file(preview)
        if path.stat().st_size>8*1024*1024:raise ValueError('Split a gallery with oversized previews')
        with Image.open(path) as im:
            if im.format!='PNG':raise ValueError('Preview must be a decoded PNG')
            if im.width*im.height>25000000:raise ValueError('Use bounded preview dimensions')
            pixels.append(hashlib.sha256(im.convert('RGBA').tobytes()).hexdigest())
            if len(images)==0:width,height=im.size
        images.append('data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode())
    native_base64=None
    if kind=='.pptx':
        if source.stat().st_size>16*1024*1024:raise ValueError('Use the classic source workflow for PPTX larger than16MiB')
        raw=source.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=record['source']['sha256']:raise ValueError('Source changed during snapshot')
        native_base64=base64.b64encode(raw).decode()
    dimensions=None;total=None;structure=None
    if kind=='.pptx':
        prs=Presentation(source);w,h=prs.slide_width,prs.slide_height;total=len(prs.slides)
        ratio=w/h;dimensions=f'{w/360000:.2f} × {h/360000:.2f} cm'
        def signature(shape):
            result=[int(shape.shape_type),shape.left,shape.top,shape.width,shape.height]
            if shape.has_table:result.append([len(shape.table.rows),len(shape.table.columns)])
            if shape.has_chart:result.append(str(shape.chart.chart_type))
            if int(shape.shape_type)==6:result.append([signature(child) for child in shape.shapes])
            return result
        structure=hashlib.sha256(json.dumps([[signature(shape) for shape in slide.shapes] for slide in prs.slides]).encode()).hexdigest()
    else:ratio=width/height
    aspect='16:9' if abs(ratio-16/9)<.03 else '4:3' if abs(ratio-4/3)<.03 else '其他'
    selection={k:record[v] for k,v in [('resource_id','id'),('version','version'),('fingerprint','fingerprint')]}
    component=record['type'] in ('page_layout','chart_component','diagram_component')
    return {'id':record['id'],'name':record['name'],'subtitle':record['description'],'format':'PPTX' if kind=='.pptx' else 'PDF参考','kind':'components' if component else 'ppt','mine':record['type'] in ('user_template','business_template'),'industries':[INDUSTRIES.get(v,v) for v in record['industry']],'styles':[STYLES.get(v,v) for v in record['style']],'colors':[],'swatches':[],'aspect':aspect,'aspect_label':'页面比例' if kind=='.pptx' else '代表图比例','dimensions':dimensions,'structure_signature':structure,'images':images,'preview_pixel_sha256':pixels,'image_labels':['已保存代表页 '+str(i+1) for i in range(len(images))],'preview_count':len(images),'total_pages':total,'coverage':'已保存'+str(len(images))+'张代表图；页码以原稿为准','license':record['license'],'source_name':record['author'],'status':record['status']+' · '+('原版副本路径' if record['engine']=='native_exact_copy' else '参考，使用前检查'),'selection':selection,'selection_label':'选择此版本' if record['engine']=='native_exact_copy' else '选作本次参考','scope_note':' '.join(record['limitations'])+' 选择不批准生成；原生复制不自动填充新内容，图片内部文字不因登记而可编辑。','private':True,'created_at':record['created_at'],'download_base64':native_base64,'source_sha256':record['source']['sha256'],'colorways':[],'source_url':None}

def collect(library,output,families=None,include_unassigned=False):
    registry=Library(library);assets=[];assigned=set();ids=set();family_fingerprints=[]
    if families is not None:
        families=bounded(families);raw=families.read_bytes();spec=json.loads(raw)
        if not isinstance(spec,dict) or set(spec)!={'schema_version','groups'} or spec['schema_version']!=1 or not isinstance(spec['groups'],list):raise ValueError('Invalid family manifest')
        for group in spec['groups']:
            if not isinstance(group,dict) or set(group)!={'id','name','evidence','members'}:raise ValueError('Unknown family fields must not be discarded')
            identity=group['id'];plain(group['name'])
            if not isinstance(identity,str) or not re.fullmatch('[a-z][a-z0-9_-]{0,63}',identity) or identity in ids:raise ValueError('Duplicate or invalid family ID')
            ids.add(identity);proof=group['evidence']
            if not isinstance(proof,dict) or set(proof)!={'path','sha256'}:raise ValueError('Family requires explicit source-bound evidence')
            live_file(proof)
            family_fingerprints.append(proof)
            if not isinstance(group['members'],list) or not group['members']:raise ValueError('Family requires actual source versions')
            ways=[];base=None;keys=set();sources=set();render_sets=set()
            for member in group['members']:
                if not isinstance(member,dict) or set(member)!={'resource_id','version','fingerprint','key','label','primary_color','color'}:raise ValueError('Unknown or missing colorway fields')
                plain(member['label'],36);key=member['key']
                if not isinstance(key,str) or not re.fullmatch('[a-z][a-z0-9_-]{0,39}',key) or key in keys:raise ValueError('Duplicate or invalid colorway key')
                keys.add(key)
                if member['color'] not in COLORS or not re.fullmatch('#[0-9a-fA-F]{6}',str(member['primary_color'])):raise ValueError('Declare a real colorway label, not extracted image swatches')
                record=registry.resolve(member['resource_id'],member['version'])
                if record['fingerprint']!=member['fingerprint']:raise ValueError('Colorway selection changed')
                if record['id'] in assigned:raise ValueError('A source version cannot silently belong to multiple families')
                assigned.add(record['id']);current=item(registry,record,output)
                if current['format']!='PPTX' or current['source_sha256'] in sources:raise ValueError('Each colorway requires a distinct actual PPTX source')
                sources.add(current['source_sha256'])
                rendered=tuple(current['preview_pixel_sha256'])
                if rendered in render_sets:raise ValueError('A colorway needs distinct actual preview pixels, not file metadata changes')
                render_sets.add(rendered)
                if base is None:base=current
                if (current['dimensions'],current['total_pages'],current['structure_signature'],current['styles'])!=(base['dimensions'],base['total_pages'],base['structure_signature'],base['styles']):raise ValueError('Colorways require matching canvas, page count, editable structure and style')
                ways.append({**current,'key':key,'label':member['label'],'primary_color':member['primary_color'].upper(),'colors':[member['color']]})
            # Large native/preview snapshots live once per actual colorway, not again on its parent.
            assets.append({**base,'id':identity,'name':group['name'],'images':[],'download_base64':None,'colors':list(dict.fromkeys(w['colors'][0] for w in ways)),'swatches':[w['primary_color'] for w in ways],'colorways':ways})
        if families.read_bytes()!=raw:raise ValueError('Family manifest changed while preparing gallery')
        family_fingerprints.append({'path':families.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(raw).hexdigest()})
    if families is None or include_unassigned:
        for record in registry.query():
            if record['id'] not in assigned:
                if record['id'] in ids:raise ValueError('Family ID collides with an ungrouped asset')
                assets.append(item(registry,record,output))
    return {'assets':assets,'colors':COLORS,'library_id':hashlib.sha256(str(registry.root.relative_to(ROOT)).encode()).hexdigest()[:20],'privacy':'private_local_gallery','family_manifests':family_fingerprints,'note':'Colorways are explicit source versions, not colors found in an image; user approval remains separate'}

def build(library,output,*,families=None,include_unassigned=False):
    output=bounded(output)
    if output.exists():raise FileExistsError('Preserve existing gallery; choose a new output')
    before=read(Library(library).index);catalog=collect(library,output,families,include_unassigned)
    text=(ROOT/'web/catalog/faceted.html').read_text(encoding='utf-8')
    if text.count('__CATALOG__')!=1:raise ValueError('Ambiguous gallery template')
    if read(Library(library).index)!=before:raise ValueError('Library changed while preparing gallery')
    for dependency in catalog['family_manifests']:live_file(dependency)
    # Recheck every selected source/version after encoding previews.
    for asset in catalog['assets']:
        for way in asset['colorways'] or [asset]:
            r=Library(library).resolve(way['selection']['resource_id'],way['selection']['version'])
            if r['fingerprint']!=way['selection']['fingerprint']:raise ValueError('Selection drift')
            for dependency in dependencies(r):live_file(dependency)
    output.parent.mkdir(parents=True,exist_ok=True)
    page=text.replace('__CATALOG__',encoded(catalog))
    if len(page.encode('utf-8'))>96*1024*1024:raise ValueError('Split gallery beyond96MiB')
    with output.open('x',encoding='utf-8') as f:f.write(page)
    if output.read_text(encoding='utf-8')!=page:raise ValueError('Gallery read-back failed')
    return {'status':'passed','output':str(output),'assets':len(catalog['assets']),'colorways':sum(len(a['colorways']) for a in catalog['assets']),'private':True,'approval':False,'library_unchanged':True}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--library',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--families',type=Path);parser.add_argument('--include-unassigned',action='store_true');a=parser.parse_args()
    try:print(json.dumps(build(a.library,a.output,families=a.families,include_unassigned=a.include_unassigned),ensure_ascii=False))
    except Exception as e:print(json.dumps({'status':'failed','error_type':type(e).__name__,'error':str(e)},ensure_ascii=False));raise SystemExit(1)
