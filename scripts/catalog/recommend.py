"""Local, explainable template matching. No model calls or aesthetic-quality scores."""
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[2]
POLICY=json.loads((ROOT/'config/asset-recommendation.json').read_text(encoding='utf-8'))
REQUEST_FIELDS={'text','style','scenario','content_relation','output','language','use','limit','scope'}
NEGATION=r'(?:不要|不用|不选|避免|排除|不需要|不想要|不采用|不使用|不含|非)[^，。；、,!?.;\n]{0,4}$'


def criteria(request, policy=POLICY):
    if not isinstance(request,dict) or set(request)-REQUEST_FIELDS:
        raise ValueError('Unknown recommendation request fields')
    result={'text':request.get('text',''),'use':request.get('use','reference'),
            'limit':request.get('limit',3),'output':request.get('output',''),'language':request.get('language',''),
            'scope':request.get('scope','templates')}
    if (not isinstance(result['text'],str) or len(result['text'])>2000
            or result['use'] not in ('reference','native_copy')
            or type(result['limit']) is not int or not 1<=result['limit']<=12
            or result['output'] not in ('','pptx','html') or result['language'] not in ('','zh','en','ko')
            or not isinstance(result['scope'],str) or result['scope'] not in policy['scopes']):
        raise ValueError('Invalid recommendation requirement')
    excluded={}
    for field,values in policy['aliases'].items():
        explicit=request.get(field,[])
        if (not isinstance(explicit,list) or any(not isinstance(v,str) or v not in values for v in explicit)
                or len(set(explicit))!=len(explicit)):
            raise ValueError('Unknown recommendation vocabulary: '+field)
        positive=set(explicit);negative=set()
        for value,aliases in values.items():
            for alias in aliases:
                for match in re.finditer(re.escape(alias.lower()),result['text'].lower()):
                    before=result['text'][max(0,match.start()-16):match.start()]
                    (negative if re.search(NEGATION,before) else positive).add(value)
        if positive & negative:
            raise ValueError('Conflicting positive and negative preferences: '+field)
        result[field]=sorted(positive);excluded[field]=sorted(negative)
    result['excluded']=excluded
    return result


def rank(records, request, policy=POLICY, exclude_id=None):
    intent=criteria(request,policy)
    matches=[]
    for record in records:
        if record['id']==exclude_id or record['type'] not in policy['scopes'][intent['scope']] or record['status']=='Deprecated':
            continue
        if any(set(intent['excluded'][field]) & set(record[field]) for field in policy['aliases']):
            continue
        if (intent['output'] and intent['output'] not in record['outputs']
                or intent['language'] and intent['language'] not in record['languages']
                or intent['use']=='native_copy' and record['engine']!='native_exact_copy'):
            continue
        score=0;reasons=[]
        for field in policy['aliases']:
            for value in intent[field]:
                if value in record[field]:
                    score+=policy['weights'][field]
                    reasons.append({'dimension':field,'value':value,'label':policy['labels'][value]})
        terms=sorted(set(re.findall(r'[\w\u4e00-\u9fff]+',intent['text'].lower(),flags=re.ASCII)))
        haystack=(record['name']+' '+record['description']).lower()
        for term in terms:
            if len(term)>=2 and term in haystack:
                score+=policy['weights']['keyword']
                reasons.append({'dimension':'keyword','value':term,'label':term})
        if not reasons:
            continue
        if record['engine']=='native_exact_copy':
            score+=policy['weights']['native']
        matches.append({'resource_id':record['id'],'version':record['version'],'fingerprint':record['fingerprint'],
                        'score':score,'reasons':reasons,'engine':record['engine'],'status':record['status'],
                        'missing_preferences':[{'dimension':field,'value':value,'label':policy['labels'][value]}
                                               for field in policy['aliases'] for value in intent[field] if value not in record[field]],
                        'source_group':record['source']['sha256'],
                        'warning':('历史参考：先检查原稿，选择不批准生成' if record.get('history') else
                                   '原版可编辑组件样张；新数据需重新生成和确认' if record['type'] in policy['scopes']['components'] else
                                   '仍需本次内容、设计及完整预览确认')})
    matches.sort(key=lambda item:(-item['score'],item['resource_id']))
    distinct=[];sources=set()
    for item in matches:
        if item['source_group'] in sources:
            continue
        sources.add(item['source_group']);distinct.append(item)
    return {'policy_version':policy['version'],'criteria':intent,'matches':distinct[:intent['limit']],
            'matched_records':len(matches),'distinct_sources':len(distinct),
            'empty_reason':None if distinct else '当前库没有满足条件且可解释匹配的模板，请调整要求或补充模板。',
            'method':'local_rules_not_semantic_model'}


def similar(records, seed, limit=3):
    result=rank(records,{'style':seed['style'],'scenario':seed['scenario'],
                       'content_relation':seed['content_relation'],'limit':limit,
                       'scope':'components' if seed['type'] in POLICY['scopes']['components'] else 'templates'},exclude_id=seed['id'])
    for match in result['matches']:
        match['same_source']=match['source_group']==seed['source']['sha256']
    return result
