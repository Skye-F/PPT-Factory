"""Explainable opt-in composition from confirmed content into existing component layouts."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import re
from jsonschema import Draft202012Validator
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from modular_ui.showcase import component,registry,CONFIG,ROOT
from modular_ui.palette import resolve
from modular_ui.scene import Page,plain,validate_page,LayoutFitError
from modular_ui.template import palette_from_template
from modular_ui.assets import snapshot

STYLE_ID='modular-ui:v1'
LAYOUTS=CONFIG/'layouts.json'


def library_fingerprint():
    files=[CONFIG/n for n in ['components.json','theme.json','layouts.json']]+[ROOT/'schemas/modular-ui.deck.schema.json']
    files += [Path(__file__).with_name(n) for n in ['deck.py','run.py','template.py','scene.py','assets.py','relations.py','analytics.py','planning.py','media.py','palette.py','html_scene.py','native.cjs','identities.py']]+[ROOT/'scripts/adapters/approved.py']
    payload=[(p.relative_to(ROOT).as_posix(),hashlib.sha256(p.read_bytes()).hexdigest()) for p in files]
    return hashlib.sha256(json.dumps(payload,separators=(',',':')).encode()).hexdigest()


def preferred(spec,data):
    kind=spec['id'];default=list(spec['variants']);reason='component semantic layout order'
    if kind=='process-loop':default=['horizontal'];reason='linear flow unless a closed loop is explicitly requested'
    elif kind=='concept-card':default=['open','card'] if len(data['items'])<=3 else ['card','open'];reason='concept count and open/card readability'
    elif kind=='interface-annotation':default=['sidecar','pins'];reason='keep annotation labels outside the original screenshot'
    elif kind=='zoom-detail':default=['split','inset'];reason='keep the full original and an independent enlarged focus'
    elif kind=='before-after':default=['separate','side-by-side'];reason='large original images before dense side-by-side comparison'
    elif kind=='prompt-panel':default=['blocks','annotated'] if len(data['sections'])<=2 else ['annotated','blocks'];reason='number of instruction sections'
    elif kind=='ai-conversation':default=['columns','bubbles'] if len(data['messages'])>=4 else ['bubbles','columns'];reason='number of turns and paired reading order'
    elif kind=='comparison-table' and data['highlight_row'] is not None:default=['highlight','plain'];reason='confirmed row emphasis'
    elif kind=='file-hierarchy' and len(data['nodes'])>6:default=['columns','tree'];reason='hierarchy node count'
    return default,reason


def compose(state):
    if state['mode']!='create':raise ValueError('Modular creates a new deck; preserve existing decks with the native-edit route')
    content=state['confirmations'].get('content',{}).get('data',{});design=state['confirmations'].get('design',{}).get('data',{})
    if set(content)!={'deck'} or set(design)!={'spec'}:raise ValueError('Confirm content.deck and design.spec first')
    deck=copy.deepcopy(content['deck']);spec=design['spec']
    for error in Draft202012Validator(json.loads((ROOT/'schemas/modular-ui.deck.schema.json').read_text(encoding='utf-8'))).iter_errors(deck):raise ValueError('Deck '+'.'.join(map(str,error.absolute_path))+': '+str(error.validator))
    if not isinstance(spec,dict) or set(spec)-{'style','library_fingerprint','template','palette','override','fontFace','layouts','asset_bindings'} or spec.get('style')!=STYLE_ID:raise ValueError('Choose the explicit Modular UI style; unsupported design fields are not ignored')
    current=library_fingerprint()
    if spec.get('library_fingerprint')!=current or state.get('selection')!={'resource_id':STYLE_ID,'fingerprint':current}:raise ValueError('Modular resources changed or not explicitly selected; review and reconfirm the design')
    theme=json.loads((CONFIG/'theme.json').read_text(encoding='utf-8'));template_colors=None;template_evidence=None
    if 'template' in spec:template_colors,template_evidence=palette_from_template(spec['template'])
    palette=resolve(theme['colors'],template=template_colors,deck=spec.get('palette'),override=spec.get('override'))
    font=spec.get('fontFace',theme['font']['body'])
    if not isinstance(font,str) or not re.fullmatch(r'[\w -]{1,96}',font):raise ValueError('Use an explicit local font name')
    plain(deck['title'],80);plain(deck['brand'],50)
    identities=[s['id'] for s in deck['slides']]
    if len(set(identities))!=len(identities):raise ValueError('Stable source slide IDs must be unique')
    overrides=spec.get('layouts',{})
    if not isinstance(overrides,dict) or set(overrides)-set(identities):raise ValueError('Layout overrides must refer to existing slides')
    policy=json.loads(LAYOUTS.read_text(encoding='utf-8'));specs=registry();slides=[];decisions=[]
    for slide in deck['slides']:
        plain(slide['notes'],4000)
        for source in slide['sources']:plain(source,200)
        override=overrides.get(slide['id'],{})
        if not isinstance(override,dict) or set(override)-{'component','variant'}:raise ValueError('Unknown page layout override')
        if any(not isinstance(value,str) or not value.strip() for value in override.values()):raise ValueError('Explicit layout choices must be nonempty strings')
        allowed=[e for e in policy['entries'] if slide['page_type'] in e['page_types']]
        requested=override.get('component',slide.get('component'));logic=slide.get('logic')
        if requested:
            allowed=[e for e in allowed if e['component']==requested]
            if not allowed:raise ValueError('Explicit component is incompatible with the declared page type')
        elif logic:
            allowed=[e for e in allowed if e['logic']==logic]
            if not allowed:raise ValueError('Content logic is incompatible with page type')
        matches=[c for c in specs if c['id'] in {e['component'] for e in allowed} and Draft202012Validator(c['schema']).is_valid(slide['data'])]
        if len(matches)!=1:raise ValueError('Choose/repair content logic; compatible component candidates: '+', '.join(c['id'] for c in matches))
        selected=matches[0];variants,reason=preferred(selected,slide['data']);requested_variant=override.get('variant',slide.get('variant'))
        if requested_variant is not None:
            if requested_variant not in selected['variants']:raise ValueError('Unknown explicit variant')
            variants=[requested_variant];reason='explicit user variant'
        rejected=[];result=None
        for variant in variants:
            try:result=component(selected['id'],slide['data'],variant,palette['css_variables']);break
            except LayoutFitError as error:
                rejected.append({'variant':variant,'reason':str(error)})
                if requested_variant is not None:raise
        if result is None:raise ValueError('No safe layout fits '+slide['id']+'; split or revise confirmed content: '+str(rejected))
        pages=result if isinstance(result,list) else [result]
        for index,page in enumerate(pages,1):
            new_id=slide['id']+'--'+str(index);mapping={n['id']:new_id+'-n'+str(i+1) for i,n in enumerate(page['elements'])}
            page.update(id=new_id,source_slide_id=slide['id'],notes=slide['notes'],sources=slide['sources'],confirmed_brand=deck['brand'])
            for n in page['elements']:n['id']=mapping[n['id']]
            for edge in page['edges']:edge['from']=mapping[edge['from']];edge['to']=mapping[edge['to']];edge['line_ids']=[mapping[v] for v in edge['line_ids']]
            texts=[n for n in page['elements'] if n['type']=='text'];texts[0]['value']=deck['brand'];texts[1]['value']=slide['title']+(' · '+slide['data']['before_label' if index==1 else 'after_label'] if len(pages)>1 else '')
            readable=next(e['variant_names'][variant] for e in policy['entries'] if e['component']==selected['id'])
            texts[2]['value']=selected['name']+' · '+readable
            texts[-1]['value']='版式：'+readable+' · 文字与常规图形可编辑'
            page['display_title']=texts[1]['value']
            # Keep every confirmed field and actual text native; do not retain synthetic-example claims.
            for n in page['elements']:
                if 'fontFace' in n:n['fontFace']=font
                if n['type']=='text':
                    probe=Page(selected['id'],variant,selected['name'],palette['css_variables'],font=font)
                    probe.text(n['value'],n['x'],n['y'],n['w'],n['h'],n['fontSize'],color=n['color'],bold=n['bold'],align=n['align'])
            validate_page(page);slides.append(page)
        decisions.append({'source_slide_id':slide['id'],'page_type':slide['page_type'],'logic':logic,'component':selected['id'],'variant':variant,'reason':reason,'rejected_layouts':rejected,'output_pages':[p['id'] for p in pages]})
    if len(slides)>60:raise ValueError('Split this deck into at most60 output pages')
    if sum(len(n['asset']['data'])+len(n.get('poster',{}).get('data','')) for p in slides for n in p['elements'] if n['type'] in ('picture','video'))>40_000_000:raise ValueError('Split media-heavy preview; embedded scene exceeds40MB')
    bindings={a['path']:a['sha256'] for p in slides for n in p['elements'] if n['type'] in ('picture','video') for a in [n['asset'],*([n['poster']] if 'poster' in n else [])]}
    if spec.get('asset_bindings',{})!=bindings:raise ValueError('Actual media changed or is not pinned in the confirmed asset_bindings; inspect and reconfirm design')
    return {'version':1,'title':deck['title'],'width':1280,'height':720,'mode':'modular-ui','palette':palette,'template':template_evidence,'library_fingerprint':current,'decisions':decisions,'slides':slides,'purpose':'confirmed_content_preview_not_automatically_approved'}


def design_seed(deck):
    """Read-only seed; displaying this result is not a user's design confirmation."""
    schema=json.loads((ROOT/'schemas/modular-ui.deck.schema.json').read_text(encoding='utf-8'))
    Draft202012Validator(schema).validate(deck)
    bindings={};missing=[]
    for slide in deck['slides']:
        for key in ('image','before','after','video','poster'):
            if key not in slide['data']:continue
            asset=snapshot(slide['data'][key],'video' if key=='video' else 'image')
            if asset:bindings[asset['path']]=asset['sha256']
            else:missing.append({'slide':slide['id'],'field':key,'status':'explicit_placeholder'})
    return {'style':STYLE_ID,'library_fingerprint':library_fingerprint(),'asset_bindings':bindings},missing
