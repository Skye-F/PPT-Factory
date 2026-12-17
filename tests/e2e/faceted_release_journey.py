"""Run the actual private seed journey through both classic and faceted presentations."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts/catalog'));sys.path.insert(0,str(ROOT/'scripts'))
from asset_release_journey import run
from faceted_gallery import build,collect
from doctor import inspect_environment
from html_reports.adapter import existing_browser

def verify(seed,output):
    result=run(seed,output);output=Path(output);page=output/'faceted.html';build(output/'library',page);c=collect(output/'library',page);a=c['assets'][0]
    expected={'assets':len(c['assets']),'colorways':0,'first':{'id':a['id'],'name':a['name'],'pages':a['preview_count'],'style':a['styles'][0],'ways':[{'selection':a['selection'],'source_sha256':a['source_sha256']}]},'styleCount':len(c['assets']),'fourByThree':0};request=output/'expected-faceted.json';request.write_text(json.dumps(expected,ensure_ascii=False),encoding='utf-8');e=inspect_environment();p=subprocess.run([e['node']['executable'],str(ROOT/'tests/e2e/faceted_browser.cjs'),e['node']['packages']['playwright']['path'],existing_browser(),str(page),str(request),str(output/'faceted-browser')],capture_output=True,timeout=90);(output/'faceted-browser.log').write_bytes(p.stdout+p.stderr)
    if p.returncode:raise RuntimeError('Faceted browser journey failed; inspect log')
    result={**result,'faceted':'passed','private_source_snapshot_download':'SHA verified','new_powerpoint_render':False};(output/'faceted-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seed',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();print(json.dumps(verify(a.seed,a.output),ensure_ascii=False))
