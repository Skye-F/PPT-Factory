"""Explicitly cache one registered immutable public source; never install or execute it."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

ROOT = Path(__file__).resolve().parents[2]
HOSTS = {'api.github.com', 'codeload.github.com'}


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, target):
        link = urlsplit(target)
        if link.scheme != 'https' or link.hostname not in HOSTS or link.username or link.password:
            raise ValueError('Only the registered public GitHub archive redirect is supported')
        return super().redirect_request(request, response, code, message, headers, target)


def cache(source_id, output):
    sources = json.loads((ROOT/'config/template-sources.json').read_bytes())['sources']
    source = next((s for s in sources if s['id'] == source_id), None)
    if source is None:
        raise ValueError('Select a registered public source')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', source['repository']) or not re.fullmatch('[a-f0-9]{40}', source['commit']):
        raise ValueError('Registered repository and fixed commit required')
    original = Path(output).absolute()
    if any(p.is_symlink() or (hasattr(p,'is_junction') and p.is_junction()) for p in (original,*original.parents)):
        raise ValueError('Linked cache paths are unsupported')
    output = original.resolve()
    if not output.is_relative_to(ROOT/'projects') or output == ROOT/'projects' or output.exists():
        raise ValueError('Choose a new source cache directory below projects')
    output.mkdir(parents=True)
    start = time.monotonic()
    result = {'stage':'template_source_download','timestamp':datetime.now(timezone(timedelta(hours=8))).isoformat(),
              'source':source, 'installed':False, 'executed':False, 'gallery_admission':False}
    try:
        url = 'https://api.github.com/repos/'+source['repository']+'/zipball/'+source['commit']
        with build_opener(PublicRedirect()).open(Request(url,headers={'User-Agent':'PPT-Factory public template data cache'}), timeout=35) as response:
            raw = response.read(64*1024*1024+1)
        if len(raw) > 64*1024*1024:
            raise ValueError('Split a source archive larger than 64 MiB')
        path = output/'source.zip'
        with path.open('xb') as stream:
            stream.write(raw)
        wanted = hashlib.sha256(raw).hexdigest()
        if hashlib.sha256(path.read_bytes()).hexdigest() != wanted:
            raise ValueError('Downloaded archive read-back differs')
        result.update(status='downloaded_pending_license_container_and_render_review', sha256=wanted, bytes=len(raw), file='source.zip')
    except Exception as error:
        result.update(status='failed',error_type=type(error).__name__,error=str(error))
    result['elapsed_seconds'] = round(time.monotonic()-start,3)
    with (output/'download.json').open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    if json.loads((output/'download.json').read_bytes()) != result:
        raise ValueError('Download receipt read-back differs')
    return result


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        report=cache(args.source,args.output)
        print(json.dumps(report,ensure_ascii=False))
        raise SystemExit(1 if report['status']=='failed' else 0)
    except Exception as error:
        print(json.dumps({'stage':'template_source_download','status':'failed','error_type':type(error).__name__,'error':str(error)},ensure_ascii=False))
        raise SystemExit(1)
