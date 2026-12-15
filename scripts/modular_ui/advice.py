"""Bounded content/material advice; never confirms content or silently selects a style."""
import copy
import hashlib
import json
from pathlib import Path
from jsonschema import Draft202012Validator
from modular_ui.showcase import registry,ROOT,CONFIG
from modular_ui.assets import snapshot,local_path,contain
from modular_ui.scene import BODY
from modular_ui.scene import LayoutFitError
from modular_ui.showcase import component
from modular_ui.palette import resolve

LABELS={'image':'真实截图或成果图片','before':'对比前的真实图片','after':'对比后的真实图片','video':'本地真实视频','poster':'与视频一致的封面','source':'数据或材料来源','unit':'数据单位','focus':'需要放大的明确区域','annotations':'操作位置及标注说明','labels':'分类名称','values':'真实数据','metrics':'真实指标及目标','messages':'已确认的对话内容','sections':'提示词正文','rows':'对比表数据行','headers':'对比维度','widths':'对比表列宽比例','highlight_row':'是否需要强调某行'}


def validate_draft(draft):
    schema=json.loads((ROOT/'schemas/modular-ui.deck.schema.json').read_text(encoding='utf-8'));schema=copy.deepcopy(schema);schema['required']=['slides'];schema['properties']['slides']['items']['required']=['id','page_type','data']
    for error in Draft202012Validator(schema).iter_errors(draft):raise ValueError('Draft '+'.'.join(map(str,error.absolute_path))+': '+str(error.validator))
    ids=[s['id'] for s in draft['slides']]
    if len(set(ids))!=len(ids):raise ValueError('Draft page identities must be unique')


def analyse(draft):
    validate_draft(draft)
    policy=json.loads((CONFIG/'layouts.json').read_text(encoding='utf-8'));specs=registry();missing=[];recommendations=[]
    for slide in draft['slides']:
        allowed=[e for e in policy['entries'] if slide['page_type'] in e['page_types']]
        if 'component' in slide:allowed=[e for e in allowed if e['component']==slide['component']]
        elif 'logic' in slide:allowed=[e for e in allowed if e['logic']==slide['logic']]
        else:allowed=[e for e in allowed if Draft202012Validator(next(c['schema'] for c in specs if c['id']==e['component'])).is_valid(slide['data'])]
        if len(allowed)!=1:
            missing.append({'id':slide['id']+':logic','slide_id':slide['id'],'field':'logic','label':'内容要表达的关系','reason':'内容逻辑不明确，不能任意选择组件'});continue
        entry=allowed[0];spec=next(c for c in specs if c['id']==entry['component']);data=slide['data'];assets=[]
        for field in spec['schema']['required']:
            value=data.get(field)
            if field=='highlight_row' and field in data:continue # null is a deliberate no-emphasis choice.
            if value is None or value=='' or (isinstance(value,(list,dict)) and not value) or (isinstance(value,str) and not value.strip()):
                missing.append({'id':slide['id']+':'+field,'slide_id':slide['id'],'field':field,'label':LABELS.get(field,field+'内容'),'reason':'尚未提供，不能编造'})
        for field in ('image','before','after','video','poster'):
            if field not in data:continue
            if data[field] is None:continue
            if field=='video':
                path=local_path(data[field]);info={'field':field,'status':'provided_playback_unverified'} if path.is_file() else None
            else:
                asset=snapshot(data[field]);info={k:asset[k] for k in ('path','sha256','width','height')} if asset else None
                if info:
                    _,_,w,h=contain(info['width'],info['height'],[BODY[k] for k in ('x','y','w','h')]);info.update(field=field,status='provided',full_body_rectangle_estimate=round(w*h/(BODY['w']*BODY['h']),4))
            if info:assets.append(info)
            elif not any(v['id']==slide['id']+':'+field for v in missing):missing.append({'id':slide['id']+':'+field,'slide_id':slide['id'],'field':field,'label':LABELS[field],'reason':'指定本地素材不存在；保留明确占位'})
        issues=list(Draft202012Validator(spec['schema']).iter_errors(data))
        if issues and not any(v['slide_id']==slide['id'] for v in missing):missing.append({'id':slide['id']+':parameters','slide_id':slide['id'],'field':'parameters','label':'与所选表达一致的材料或数据','reason':'参数不符合组件契约；不静默删字段或补造数据'})
        notes=[]
        if not issues and spec.get('batch') in ('relations','data','time'):
            palette=resolve(json.loads((CONFIG/'theme.json').read_text(encoding='utf-8'))['colors'])['css_variables']
            try:component(spec['id'],data,spec['variants'][0],palette)
            except LayoutFitError:notes.append('当前布局容量不足，后续需要选择同语义布局或拆页，不删减内容。')
            except ValueError as error:
                if not any(v['slide_id']==slide['id'] for v in missing):missing.append({'id':slide['id']+':parameters','slide_id':slide['id'],'field':'parameters','label':'与所选表达一致的真实数据或结构','reason':str(error)})
        if entry['component']=='before-after':notes.append('优先独立大图页，避免把两份成果一起缩小。')
        if entry['component'] in ('interface-annotation','zoom-detail'):notes.append('保留完整原图，标注避开文字；细字使用已确认区域的独立放大。')
        if any(a.get('full_body_rectangle_estimate',1)<.7 for a in assets):notes.append('原图比例限制展示面积；保比例并增加局部或独立页，不裁切拉伸凑比例。')
        recommendations.append({'slide_id':slide['id'],'component':spec['id'],'name':spec['name'],'logic':entry['logic'],'assets':assets,'notes':notes,'selection':'recommendation_only_not_design_confirmation'})
    return {'missing':missing,'recommendations':recommendations,'assets_verified':'local existence/image metadata only; no video playback or business-results claim'}


def advise(state,payload,previous=None,legacy_asked=(),question_budget=1,decisions_override=None):
    previous=previous or {}
    if not isinstance(payload,dict) or set(payload)-{'draft','style','requested','skip_questions'}:raise ValueError('Unknown Modular guidance fields')
    if state['mode']!='create':raise ValueError('Keep original-deck/translation protection routes; Modular advice is for new-deck composition')
    if any(key in payload and not isinstance(payload[key],bool) for key in ('requested','skip_questions')):raise ValueError('Guidance flags must be boolean')
    confirmed=state['confirmations'].get('content',{}).get('data',{}).get('deck')
    base_hash=hashlib.sha256(json.dumps(confirmed,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()
    saved=next((record for record in [previous,*[e.get('guidance',{}).get('modular',{}) for e in reversed(state['history'])]] if 'draft' in record),None)
    persisted={}
    if 'draft' in payload:
        draft=copy.deepcopy(payload['draft'])
        if draft is not None:validate_draft(draft)
        persisted={'draft':draft,'draft_base_content_hash':base_hash}
        if draft is None:draft=confirmed
        draft_origin='new_unconfirmed_snapshot'
    elif saved is not None and saved.get('draft_base_content_hash')==base_hash:
        draft=saved['draft'] if saved['draft'] is not None else confirmed;draft_origin='recovered_unconfirmed_snapshot'
    else:draft=confirmed;draft_origin='current_confirmed_content' if confirmed is not None else 'no_draft'
    decisions=decisions_override if decisions_override is not None else next((e['guidance'].get('decisions',{}) for e in reversed(state['history']) if e.get('event')=='guidance'),{})
    requested=payload.get('requested',False)
    if decisions.get('modular_ui') in ('declined','skipped') and not requested and (state.get('selection') or {}).get('resource_id')!='modular-ui:v1':return {'status':'declined_not_recommended','questions':[],'missing':[],'recommendations':[],'confirmation':'unchanged',**persisted,'draft_origin':draft_origin}
    style=payload.get('style','known' if state.get('selection') or 'design' in state['confirmations'] else previous.get('style','unknown'))
    if style not in ('unknown','known','template','current','custom','skip'):raise ValueError('Unknown style decision')
    skipped=payload.get('skip_questions',previous.get('questions_skipped',False));asked=list(dict.fromkeys([*previous.get('asked',[]),*legacy_asked]))
    analysis=analyse(draft) if draft is not None else {'missing':[],'recommendations':[],'assets_verified':'no draft supplied'}
    candidates=[]
    if not state['audience'].strip():candidates.append({'id':'audience','text':'主要听众是谁？'})
    # Reopening component advice must not reopen a separately declined style gallery.
    style_declined=decisions.get('gallery') in ('declined','skipped')
    if style=='unknown' and not style_declined:candidates.append({'id':'modular_style','text':'这份PPT要沿用已有模板或整稿风格，还是先看几种视觉预览？'})
    candidates += [{'id':'material:'+item['id'],'text':'请补充“'+item['slide_id']+'”的'+item['label']+'；暂时没有时会保留明确占位。'} for item in analysis['missing']]
    questions=[]
    if not skipped and question_budget and candidates:
        pending=candidates[0]
        if pending['id'] not in asked:questions=[pending];asked.append(pending['id'])
    return {'status':'advice_not_confirmation',**persisted,'draft_origin':draft_origin,'style':style,'style_preview_needed':style=='unknown' and not style_declined,'style_actions':['build_local_visual_options','browse_existing_full_gallery'] if style=='unknown' and not style_declined else [],
            'questions':questions,'asked':asked,'questions_skipped':skipped,**analysis,'confirmation':'unchanged; user instruction/evidence must be recorded separately',
            'next_action':('prepare representative preview with current confirmed style' if 'design' in state['confirmations'] else 'make an explicitly unapproved representative preview using declared assumptions') if not questions and draft is not None else 'continue from the one missing question',
            'quality_reminder':'实际PowerPoint、可读性、布局和可编辑性分层检查；缺素材、未测播放及字体替代应如实说明。'}
