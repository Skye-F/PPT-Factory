"""Joint renderer plugged into the existing fixed-SHA task delivery protocol."""
import hashlib,json,shutil
from pathlib import Path
from .joint_preview import build as preview_build,engine_digest as preview_digest
from .metric_pptx import inspect,new_output,build as native_build,write_json
from ..html_reports.metric_views import layout_data
from ..preview.powerpoint import run_worker

def engine_digest():
    from .story_views import engine_digest as story_digest
    return hashlib.sha256(Path(__file__).read_bytes()+preview_digest().encode()+story_digest().encode()).hexdigest()

def build(source,output,*,synthetic=False,design=None,hero_path=None,variant=None):
    if hero_path is not None:raise ValueError('Joint hero image adaptation is unsupported; do not discard it')
    output=new_output(output)
    if variant is None:
        preview_build(source,output/'joint',synthetic=synthetic,design=design)
        receipt=json.loads((output/'joint/manifest.json').read_bytes())
        for name in ('deck.html','analysis.html','report.html'):shutil.copyfile(output/'joint/html'/name,output/name)
        shutil.copyfile(output/'joint/native/presentation.pptx',output/'presentation.pptx')
        for name in ('source.json','analysis.json','plan.json'):shutil.copyfile(output/'joint'/name,output/name)
    else:
        from .story_model import VARIANT
        from .story_views import build as story_build
        if variant!=VARIANT:raise ValueError('Unsupported joint design variant')
        output.mkdir(parents=True);raw=Path(source).read_bytes();(output/'source.json').write_bytes(raw)
        if (output/'source.json').read_bytes()!=raw:raise ValueError('Joint source read-back mismatch')
        native_build(output/'source.json',output/'native',design=design,synthetic=synthetic,variant=variant)
        plan=json.loads((output/'native/plan.json').read_bytes())
        receipt=story_build(output/'source.json',output/'html',design=design,synthetic=synthetic,plan=plan)
        shutil.copyfile(output/'native/presentation.pptx',output/'presentation.pptx')
        for name in ('deck.html','analysis.html','report.html'):shutil.copyfile(output/'html'/name,output/name)
        write_json(output/'plan.json',plan);write_json(output/'analysis.json',plan['analysis'])
    result={'engine':'operations-metrics-joint','source_sha256':receipt['source_sha256'],'design':receipt['design'],'files':[{'path':name,'sha256':hashlib.sha256((output/name).read_bytes()).hexdigest()} for name in ('deck.html','analysis.html','report.html','presentation.pptx','source.json','analysis.json','plan.json')],'approval':False}
    if variant:result.update(variant=variant,pages=receipt['pages'])
    (output/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    if json.loads((output/'manifest.json').read_bytes())!=result:raise ValueError('Joint view manifest read-back failed')
    return result

def powerpoint_check(job):
    code,report=run_worker(job/'views/presentation.pptx',job/'powerpoint')
    if code:raise RuntimeError('Joint PowerPoint validation failed/busy; inspect powerpoint/readback.json')
    bad=[{'page':slide['slide'],**m} for slide in report['slides'] for m in slide['measurements'] if m['overflow']]
    if bad:
        (job/'powerpoint/overflow.json').write_text(json.dumps(bad,ensure_ascii=False,indent=2),encoding='utf-8')
        raise ValueError('Joint PowerPoint text overflow; preserve evidence and revise layout')
    plan=json.loads((job/'views/plan.json').read_bytes());native=inspect(job/'views/presentation.pptx',plan)
    if report['slide_count']!=native['pages'] or report['png_count']!=native['pages']:raise ValueError('Joint PowerPoint page count mismatch')
    if report['source_sha256'].lower()!=native['sha256']:raise ValueError('Rendered native file SHA mismatch')
    return report
