"""CLI -> six-layer profile -> gallery export -> approved exact native copy.

Uses an explicitly supplied synthetic seed with existing real render evidence.
Never starts PowerPoint or infers host/user acceptance from this engineering fixture.
"""
import argparse,importlib.util,json,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/catalog'));sys.path.insert(0,str(ROOT/'scripts'))
from assets import Library,TaskStore,bounded,read,write,sha
from asset_gallery import build as gallery
from doctor import inspect_environment
from html_reports.adapter import existing_browser

def run(seed,output):
    seed=bounded(seed);out=bounded(output)
    if out.exists():raise FileExistsError('Use a new journey output')
    shutil.copytree(seed,out/'seed');source=out/'seed/candidate.pptx';before=sha(source)
    spec=importlib.util.spec_from_file_location('release_profile',ROOT/'scripts/native/design_profile.py');profile=importlib.util.module_from_spec(spec);spec.loader.exec_module(profile)
    p=out/'profile.json';made=profile.build(source,out/'seed/inspection/report.json',out/'seed/review.json',p)
    if len(made['layers'])!=6:raise ValueError('Incomplete design profile')
    rel=lambda p:p.relative_to(ROOT).as_posix()
    previews=[out/'seed/inspection'/entry['path'] for entry in read(out/'seed/inspection/report.json')['render']['files'] if entry['path'].endswith('.PNG')]
    data={'id':'release-fixture','name':'原创模板发布验证','type':'deck_template','description':'公开合成工程模板，复用已保存的真实渲染，非用户业务批准','style':['minimal'],'industry':['general'],'scenario':['training'],'content_relation':['evidence'],'page_function':['cover'],'density':'medium','outputs':['pptx'],'languages':['zh'],'author':'PPT-Factory','origin':'Original synthetic fixture with previous PowerPoint evidence','license':'MIT','attribution':'PPT-Factory contributors','redistribution':'private_only','reuse_approval':'Engineering fixture confirmation only, not human business approval','source':rel(source),'profile':rel(p),'previews':[rel(f) for f in previews],'input_schema':{},'rules':['原版另存；业务内容更新另走受保护路线'],'limitations':['No new render; previous rendered seed evidence reused'],'links':[]}
    library=Library(out/'library');library.create('发布验证私有库');record=library.add(0,data);gallery(library.root,out/'gallery.html')
    store=TaskStore(out/'tasks');state=store.create('copy','工程原版复制验收','测试')
    e=inspect_environment();cmd=[e['node']['executable'],str(ROOT/'tests/e2e/asset_release_browser.cjs'),e['node']['packages']['playwright']['path'],existing_browser(),str(out/'gallery.html'),str(out/'browser')]
    process=subprocess.run(cmd,capture_output=True,timeout=60);(out/'browser.log').write_bytes(process.stdout+process.stderr)
    if process.returncode:raise RuntimeError('Gallery browser failed; inspect browser.log')
    selection=read(out/'browser/selection.json')
    if selection!={k:record[v] for k,v in [('resource_id','id'),('version','version'),('fingerprint','fingerprint')]}:raise ValueError('Browser selection differs from registered version')
    state=library.select(store.workspace,'copy',state['revision'],selection)
    if state['confirmations']:raise ValueError('Selection incorrectly approved production')
    for section,data in [('content',{'synthetic_fixture':True}),('design',selection),('preview',{**selection,'source_sha256':before})]:
        state=store.mutate('copy',state['revision'],'confirm',{'section':section,'evidence':'Explicit engineering fixture, not actual user approval','data':data})
    output=store.directory('copy')/'pptx/exact-copy.pptx';library.copy(store.workspace,'copy',state['revision'],selection,output)
    actual=profile.inspector.inspect(output)
    if sha(output)!=before or sha(source)!=before or len(actual['pages'])!=len(previews):raise ValueError('Native copy or original changed')
    result={'status':'passed','steps':['six_layer_profile','register','offline_gallery','browser_search_preview_download','selection_without_approval','engineering_confirmations','exact_native_copy','native_readback'],'pages':len(previews),'layers':len(made['layers']),'source_sha256':before,'output_sha256':sha(output),'evidence':'reused previous actual PowerPoint render, no new PowerPoint process','host_acceptance':False,'user_visual_approval':False};write(out/'result.json',result,exclusive=True);return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seed',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();print(json.dumps(run(a.seed,a.output),ensure_ascii=False))
