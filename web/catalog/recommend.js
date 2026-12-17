/* Keep rule results equivalent to scripts/catalog/recommend.py; parity is regression-tested. */
(function(root){
  'use strict';
  const fields=new Set(['text','style','scenario','content_relation','output','language','use','limit','scope']);
  const negative=/(?:不要|不用|不选|避免|排除|不需要|不想要|不采用|不使用|不含|非)[^，。；、,!?.;\n]{0,4}$/u;
  function criteria(request,policy){
    if(!request||typeof request!=='object'||Array.isArray(request)||Object.keys(request).some(k=>!fields.has(k)))throw Error('Unknown recommendation request fields');
    const value=(key,fallback)=>Object.prototype.hasOwnProperty.call(request,key)?request[key]:fallback;
    const result={text:value('text',''),use:value('use','reference'),limit:value('limit',3),output:value('output',''),language:value('language',''),scope:value('scope','templates')};
    if(typeof result.text!=='string'||Array.from(result.text).length>2000||!['reference','native_copy'].includes(result.use)||!Number.isInteger(result.limit)||result.limit<1||result.limit>12||!['','pptx','html'].includes(result.output)||!['','zh','en','ko'].includes(result.language)||typeof result.scope!=='string'||!Object.prototype.hasOwnProperty.call(policy.scopes,result.scope))throw Error('Invalid recommendation requirement');
    const excluded={};
    for(const [field,values] of Object.entries(policy.aliases)){
      const explicit=value(field,[]);
      if(!Array.isArray(explicit)||explicit.some(v=>typeof v!=='string'||!Object.prototype.hasOwnProperty.call(values,v))||new Set(explicit).size!==explicit.length)throw Error('Unknown recommendation vocabulary: '+field);
      const positive=new Set(explicit),negatives=new Set();
      for(const [value,aliases] of Object.entries(values))for(const alias of aliases){
        const text=result.text.toLowerCase(),term=alias.toLowerCase();let start=0,at;
        while((at=text.indexOf(term,start))!==-1){
          const before=Array.from(result.text.slice(0,at)).slice(-16).join('');
          (negative.test(before)?negatives:positive).add(value);start=at+term.length;
        }
      }
      if([...positive].some(value=>negatives.has(value)))throw Error('Conflicting positive and negative preferences: '+field);
      result[field]=[...positive].sort();excluded[field]=[...negatives].sort();
    }
    result.excluded=excluded;return result;
  }
  function rank(records,request,policy,excludeId=null){
    const intent=criteria(request,policy),matches=[];
    for(const record of records){
      if(record.id===excludeId||!policy.scopes[intent.scope].includes(record.type)||record.status==='Deprecated')continue;
      if(Object.keys(policy.aliases).some(field=>intent.excluded[field].some(v=>record[field].includes(v))))continue;
      if((intent.output&&!record.outputs.includes(intent.output))||(intent.language&&!record.languages.includes(intent.language))||(intent.use==='native_copy'&&record.engine!=='native_exact_copy'))continue;
      let score=0;const reasons=[];
      for(const field of Object.keys(policy.aliases))for(const value of intent[field])if(record[field].includes(value)){score+=policy.weights[field];reasons.push({dimension:field,value,label:policy.labels[value]});}
      const terms=[...new Set(intent.text.toLowerCase().match(/[\w\u4e00-\u9fff]+/g)||[])].sort(),haystack=(record.name+' '+record.description).toLowerCase();
      for(const term of terms)if(term.length>=2&&haystack.includes(term)){score+=policy.weights.keyword;reasons.push({dimension:'keyword',value:term,label:term});}
      if(!reasons.length)continue;
      if(record.engine==='native_exact_copy')score+=policy.weights.native;
      const missing_preferences=Object.keys(policy.aliases).flatMap(field=>intent[field].filter(value=>!record[field].includes(value)).map(value=>({dimension:field,value,label:policy.labels[value]})));
      matches.push({resource_id:record.id,version:record.version,fingerprint:record.fingerprint,score,reasons,engine:record.engine,status:record.status,missing_preferences,source_group:record.source.sha256,warning:record.history?'历史参考：先检查原稿，选择不批准生成':policy.scopes.components.includes(record.type)?'原版可编辑组件样张；新数据需重新生成和确认':'仍需本次内容、设计及完整预览确认'});
    }
    matches.sort((a,b)=>b.score-a.score||(a.resource_id<b.resource_id?-1:a.resource_id>b.resource_id?1:0));
    const sources=new Set(),distinct=matches.filter(m=>{if(sources.has(m.source_group))return false;sources.add(m.source_group);return true;});
    return {policy_version:policy.version,criteria:intent,matches:distinct.slice(0,intent.limit),matched_records:matches.length,distinct_sources:distinct.length,empty_reason:distinct.length?null:'当前库没有满足条件且可解释匹配的模板，请调整要求或补充模板。',method:'local_rules_not_semantic_model'};
  }
  function similar(records,seed,policy,limit=3){
    const result=rank(records,{style:seed.style,scenario:seed.scenario,content_relation:seed.content_relation,limit,scope:policy.scopes.components.includes(seed.type)?'components':'templates'},policy,seed.id);
    result.matches.forEach(m=>m.same_source=m.source_group===seed.source.sha256);return result;
  }
  const api={criteria,rank,similar};if(typeof module==='object'&&module.exports)module.exports=api;else root.AssetRecommendation=api;
})(typeof globalThis!=='undefined'?globalThis:this);
