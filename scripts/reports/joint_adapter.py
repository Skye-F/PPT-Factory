"""Joint renderer plugged into the existing fixed-SHA task delivery protocol."""
import hashlib,json,shutil
from pathlib import Path
from .joint_preview import build as preview_build,engine_digest as preview_digest
from .metric_pptx import inspect
from ..html_reports.metric_views import layout_data
from ..preview.powerpoint import run_worker

def engine_digest():return hashlib.sha256(Path(__file__).read_bytes()+preview_digest().encode()).hexdigest()

def build(source,output,*,synthetic=False,design=None,hero_path=None):
    if hero_path is not None:raise ValueError('Joint hero image adaptation is unsupported; do not discard it')
    output=Path(output)
    if output.exists():raise FileExistsError('Use fresh joint views output')
    preview_build(source,output/'joint',synthetic=synthetic,design=design)
    receipt=json.loads((output/'joint/manifest.json').read_bytes())
    for name in ('deck.html','analysis.html','report.html'):shutil.copyfile(output/'joint/html'/name,output/name)
    shutil.copyfile(output/'joint/native/presentation.pptx',output/'presentation.pptx')
    for name in ('source.json','analysis.json','plan.json'):shutil.copyfile(output/'joint'/name,output/name)
    result={'engine':'operations-metrics-joint','source_sha256':receipt['source_sha256'],'design':receipt['design'],'files':[{'path':name,'sha256':hashlib.sha256((output/name).read_bytes()).hexdigest()} for name in ('deck.html','analysis.html','report.html','presentation.pptx','source.json','analysis.json','plan.json')],'approval':False}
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
