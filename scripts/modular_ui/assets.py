"""Bounded local assets, embedded byte snapshots and aspect-preserving geometry."""
import base64
import hashlib
import io
import math
import functools
import subprocess
import json
import sys
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
ALLOWED=(ROOT/'projects',ROOT/'tests/e2e/output',ROOT/'examples/modular-ui/assets')


def local_path(value):
    if not isinstance(value,str) or not value or value.startswith(('\\\\','//')) or '://' in value:
        raise ValueError('Use an explicitly selected local asset; no URLs or network shares')
    raw=Path(value)
    raw=raw if raw.is_absolute() else ROOT/raw
    # Check lexical scope before touching a path; then reject links and resolved escapes.
    import os
    raw=Path(os.path.abspath(raw))
    if not any(raw!=b and raw.is_relative_to(b) for b in ALLOWED):raise ValueError('Asset outside approved local input roots')
    for part in [raw,*raw.parents]:
        if part==ROOT:break
        if part.is_symlink() or (hasattr(part,'is_junction') and part.is_junction()):raise ValueError('Linked assets are not supported')
    resolved=raw.resolve()
    if not any(resolved!=b and resolved.is_relative_to(b) for b in ALLOWED):raise ValueError('Resolved asset escaped input roots')
    return resolved


def snapshot(value,kind='image'):
    if value is None:return None
    path=local_path(value)
    if not path.exists():return None
    if not path.is_file():raise ValueError('Asset must be a regular file')
    maximum=8_000_000 if kind=='image' else 20_000_000
    if path.stat().st_size>maximum:raise ValueError('Asset exceeds bounded preview size; supply a smaller local file')
    content=path.read_bytes()
    if kind=='image':
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in ('PNG','JPEG') or image.width*image.height>20_000_000:raise ValueError('Use bounded PNG/JPEG assets')
            if image.getexif().get(274,1)!=1:raise ValueError('Normalize EXIF orientation in an explicit asset preparation step')
            width,height=image.size;mime=Image.MIME[image.format]
        with Image.open(io.BytesIO(content)) as image:image.verify()
        extra={'width':width,'height':height}
    else:
        if len(content)<32 or content[4:8]!=b'ftyp':raise ValueError('Use an MP4 video, not a renamed arbitrary file')
        mime='video/mp4';extra=video_metadata(str(path),hashlib.sha256(content).hexdigest())
    return {'path':path.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(content).hexdigest(),'bytes':len(content),
            'data':'data:'+mime+';base64,'+base64.b64encode(content).decode('ascii'),**extra}


@functools.lru_cache(maxsize=16)
def video_metadata(path,digest):
    sys.path.insert(0,str(ROOT/'scripts'));from doctor import inspect_environment
    environment=inspect_environment();package=environment['node']['packages']['playwright']
    if not package.get('available'):raise ValueError('Existing browser decoder unavailable; video remains unverified')
    result=subprocess.run([environment['node']['executable'],str(Path(__file__).with_name('probe_video.cjs')),package['path'],
                           'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',path],capture_output=True,timeout=25)
    if result.returncode:raise ValueError('Video metadata verification failed: '+result.stderr.decode(errors='replace')[:200])
    data=json.loads(result.stdout)
    if data['duration']>60:raise ValueError('Use an explicitly selected short preview clip up to 60 seconds')
    return data


def contain(width,height,box):
    x,y,w,h=box
    if min(width,height,w,h)<=0:raise ValueError('Nonpositive media geometry')
    scale=min(w/width,h/height)
    return (x+(w-width*scale)/2,y+(h-height*scale)/2,width*scale,height*scale)


def focus(value):
    if not isinstance(value,list) or len(value)!=4 or any(type(n) not in (int,float) or not math.isfinite(n) for n in value):raise ValueError('Focus needs four finite normalized coordinates')
    x,y,w,h=value
    if min(x,y)<0 or min(w,h)<=0 or x+w>1 or y+h>1:raise ValueError('Focus outside original image')
    return value


def coverage(page,body):
    """Rectangle estimate: originals minus later object bounds; inspect pixels separately."""
    bx,by,bw,bh=[body[k] for k in ('x','y','w','h')]
    originals=[];occluders=[]
    for index,n in enumerate(page['elements']):
        if n['type'] in ('picture','video') and n.get('role')=='original':originals.append((index,n))
    def rect(n):return (max(bx,n['x']),max(by,n['y']),min(bx+bw,n['x']+n['w']),min(by+bh,n['y']+n['h']))
    for index,n in enumerate(page['elements']):
        if n['type'] in ('text','shape','picture','video','table'):occluders.append((index,rect(n)))
    xs=sorted({bx,bx+bw,*[v for _,r in occluders for v in (r[0],r[2])]});ys=sorted({by,by+bh,*[v for _,r in occluders for v in (r[1],r[3])]})
    area=0
    for x1,x2 in zip(xs,xs[1:]):
        for y1,y2 in zip(ys,ys[1:]):
            x,y=(x1+x2)/2,(y1+y2)/2
            for index,n in originals:
                a,b,c,d=rect(n)
                if a<=x<c and b<=y<d and not any(j>index and a1<=x<c1 and b1<=y<d1 for j,(a1,b1,c1,d1) in occluders):
                    area+=(x2-x1)*(y2-y1);break
    ratio=area/(bw*bh)
    return {'original_visible_area_ratio':round(ratio,4),'target':[.70,.85],
            'status':'within_target' if .70<=ratio<=.85 else 'aspect_or_layout_exception_keep_original_and_consider_split',
            'method':'rectangle_estimate_excludes_zoom_and_later_text_bounds; thin_lines_and_player_controls_not_subtracted',
            'semantic_visibility':'requires_visual_review'}
