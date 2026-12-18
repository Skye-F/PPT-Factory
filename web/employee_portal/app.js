'use strict';
function localPath(relative){const u=new URL(relative,location.href);return u.protocol==='file:'?decodeURIComponent(u.pathname).replace(/^\/([a-zA-Z]:)/,'$1'):u.href;}
function engineHint(){const m=catalog.tool_metadata;if(!m)return '模板目录只是素材，请明确关联已有制作工作区及其运行环境，不使用旧f917464副本。';return '模板网页目录不是制作根目录。配套引擎源码版本：'+m.source_commit+'，工具ZIP SHA256：'+m.sha256+'。先读取本包“AI工具/开始制作.md”；接续工具：'+localPath(m.startup)+'。明确使用已就绪的工作副本/factory及其已核对Python；未建立时仅从固定工具ZIP创建全新工作副本，不安装依赖、不覆盖旧目录，不静默改用已安装f917464。';}
function renderSources(){const box=$('source-libraries');if(!box)return;for(const item of catalog.source_libraries||[]){const card=el('article',undefined,'source-library');card.append(el('span',item.kind==='catalog'?'远程目录 · 未全部下载':'固定版本 · 原始库','eyebrow'),el('h3',item.name),el('p',item.count+'份'+(item.kind==='catalog'?'目录条目':'原始文件')+' · '+item.license),el('p',item.status));const upstream=el('a','查看来源（联网） ↗');upstream.href=item.source_url;upstream.target='_blank';upstream.rel='noopener';card.append(upstream);if(item.archive){const link=el('a','下载原始模板库 ↓');link.href=item.archive;link.download=item.id+'.zip';card.append(link);}card.append(el('small','源码版本 '+item.commit.slice(0,12)+' · '+item.attribution));box.append(card);}}
const catalog=window.EMPLOYEE_CATALOG,assets=catalog.assets,$=id=>document.getElementById(id);
const labels={pptx:'可编辑PPT',html:'本地HTML',component:'信息组件',reference:'HTML源码参考',ppt_reference:'PPT视觉参考 · 图片稿',official_ppt:'PPT官网',official_html:'HTML官网'};
const state={section:'all',search:'',industry:'',style:'',color:'',availability:'',favorites:false,page:1,sort:'default'},selected=new Map();
const cardPages = new Map();
const isOfficial = asset => Boolean(asset.official_url);
let favorites=new Set(),active=null,pageIndex=0;
try{favorites=new Set(JSON.parse(localStorage.getItem('ppt-factory-employee-favorites')||'[]'));}catch{}
const el=(tag,value,cls)=>{const n=document.createElement(tag);if(value!==undefined)n.textContent=value;if(cls)n.className=cls;return n;};
function button(label,action,cls){const b=el('button',label,cls);b.type='button';b.addEventListener('click',action);return b;}
function current(a){return a.variants.find(v=>v.id===selected.get(a.id))||a.variants[0];}
function image(src,alt){const i=el('img');i.src=src;i.alt=alt;i.loading='lazy';i.addEventListener('error',()=>{$('notice').textContent='有预览图片无法读取，请保持完整解压目录；对应源文件可在详情核对。';},{once:true});return i;}
function saveFavorite(a){favorites.has(a.id)?favorites.delete(a.id):favorites.add(a.id);try{localStorage.setItem('ppt-factory-employee-favorites',JSON.stringify([...favorites]));}catch{$('notice').textContent='浏览器未允许保存收藏，本次浏览仍可使用。';}render();}
function stats(){const ppt=assets.filter(a=>a.kind==='pptx'),html=assets.filter(a=>a.kind==='html'),refs=assets.filter(a=>a.kind==='reference'),components=assets.filter(a=>a.kind==='component');$('stats').replaceChildren();[[ppt.length,'PPT模板系列',ppt.reduce((n,a)=>n+a.variants.length,0)+'个实际源版本 · '+assets.filter(a=>a.kind==='official_ppt').length+'个官网入口'],[html.length,'本地HTML作品',assets.filter(a=>a.kind==='official_html').length+'个网页官网入口'],[refs.length,'HTML源码参考','待离线/内容适配'],[components.length,'信息组件类别','按内容自动推荐']].forEach(([n,t,d])=>{const item=el('div');item.append(el('strong',String(n)),el('small',t),el('span',d));$('stats').append(item);});}
function fillFilters(){for(const [id,key] of [['industry','industries'],['style','styles']]){const values=[...new Set(assets.flatMap(a=>a[key]))].sort((a,b)=>a.localeCompare(b,'zh'));for(const v of values){const o=el('option',v);o.value=v;$(id).append(o);}}const colorMap=new Map();for(const a of assets.filter(a=>a.kind==='pptx'))for(const v of a.variants)if(v.color)colorMap.set(v.color,v.label);for(const [hex,label] of colorMap){const o=el('option',label+' · '+hex);o.value=hex;$('color').append(o);}}
function choose(a,id){selected.set(a.id,id);if(state.color&&current(a).color!==state.color){state.color=current(a).color||'';$('color').value=state.color;}render();if(active?.id===a.id)openDetail(a);}
function filtered() {
  const kinds = {pptx:['pptx','ppt_reference','official_ppt'], html:['html','reference','official_html'], component:['component']};
  const availability = {
    download: asset => asset.variants.some(variant => variant.file),
    reference: asset => ['reference','ppt_reference'].includes(asset.kind),
    official: isOfficial,
    original: asset => asset.preview_origin === 'original',
  };
  const rows = assets.filter(asset =>
    (state.section === 'all' || kinds[state.section].includes(asset.kind)) &&
    (!state.industry || asset.industries.includes(state.industry)) &&
    (!state.style || asset.styles.includes(state.style)) &&
    (!state.color || asset.variants.some(variant => variant.color === state.color)) &&
    (!state.favorites || favorites.has(asset.id)) &&
    (!state.availability || availability[state.availability](asset)) &&
    (!state.search || [asset.name, asset.description, asset.provider, asset.official_kind, asset.color_label,
      ...asset.industries, ...asset.styles, ...asset.scenarios].join(' ').toLocaleLowerCase().includes(state.search)));
  if (state.sort === 'name') rows.sort((a,b) => a.name.localeCompare(b.name,'zh'));
  if (state.sort === 'pages') rows.sort((a,b) => (b.total_pages || 0)-(a.total_pages || 0));
  return rows;
}

function officialLink(asset, label) {
  const link = el('a', label, 'official-link');
  link.href = asset.official_url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

const sourceButtons = [['show-mixed', ''], ['show-local', 'download'], ['show-official', 'official'], ['show-original', 'original']];
function syncSourceButtons() {
  for (const [id, value] of sourceButtons) {
    $(id).setAttribute('aria-pressed', String(state.availability === value));
  }
}
for (const [id, value] of sourceButtons) {
  $(id).addEventListener('click', () => {
    state.availability = value;
    $('availability').value = value;
    state.page = 1;
    render();
  });
}

function officialCard(asset) {
  const variant = current(asset);
  const article = el('article', undefined, 'card official-card');
  article.dataset.assetId = asset.id;
  const body = el('div', undefined, 'card-body');
  const heading = el('h3');
  heading.append(button(asset.name, () => openDetail(asset)));
  const heart = button(favorites.has(asset.id) ? '♥' : '♡', () => saveFavorite(asset), 'official-favorite');
  heart.setAttribute('aria-label', `收藏 ${asset.name}`);
  heart.setAttribute('aria-pressed', String(favorites.has(asset.id)));
  const header = el('div', undefined, 'official-header');
  const label = el('span', `${asset.provider} / ${asset.official_kind}`);
  if (asset.preview_origin === 'original') {
    label.append(el('span', '原版', 'original-badge'));
  }
  header.append(label, heart);
  body.append(header, heading);

  const preview = el('div', undefined, 'official-preview');
  const hero = button('', () => openDetail(asset), 'official-hero');
  hero.setAttribute('aria-label', `打开 ${asset.name} 的案例预览`);
  const view = image(variant.images[0], variant.page_labels[0]);
  hero.append(view);
  const caption = el('span', '', 'official-caption');
  caption.setAttribute('aria-live', 'polite');
  const thumbs = el('div', undefined, 'official-thumbs');
  const tabs = variant.images.map((src, index) => {
    const thumb = button('', () => selectPreview(index));
    thumb.setAttribute('aria-label', `切换到${variant.page_labels[index]}`);
    thumb.append(image(src, ''));
    thumbs.append(thumb);
    return thumb;
  });
  function selectPreview(index) {
    cardPages.set(asset.id, index);
    view.src = variant.images[index];
    view.alt = `${asset.sample_name} · ${variant.page_labels[index]}`;
    caption.textContent = `${asset.sample_attribution} · ${variant.page_labels[index]}`;
    tabs.forEach((tab, position) => tab.setAttribute('aria-pressed', String(position === index)));
  }
  selectPreview(cardPages.get(asset.id) || 0);
  preview.append(hero, thumbs);
  const tags = [...asset.scenarios, ...asset.industries, ...asset.styles, asset.color_label, asset.canvas].filter(Boolean);
  const actions = el('div', undefined, 'official-actions');
  actions.append(officialLink(asset, '官网预览与使用 ↗'), button('选为参考', () => openDetail(asset)));
  body.append(preview, caption, el('p', asset.sample_name, 'official-sample'), el('p', tags.join(' · ')), actions);
  article.append(body);
  return article;
}
function card(a){if(state.color){const match=a.variants.find(v=>v.color===state.color);if(match)selected.set(a.id,match.id);}const v=current(a),article=el('article',undefined,'card');article.dataset.assetId=a.id;const cover=el('div',undefined,'cover'),open=button('',()=>openDetail(a),'cover-button');open.setAttribute('aria-label','查看 '+a.name);open.append(image(v.images[0],a.name+' '+v.page_labels[0]));const heart=button(favorites.has(a.id)?'♥':'♡',()=>saveFavorite(a),'heart');heart.setAttribute('aria-label','收藏 '+a.name);heart.setAttribute('aria-pressed',String(favorites.has(a.id)));cover.append(open,el('span',labels[a.kind],'kind-tag'),heart);const strip=el('div',undefined,'strip');v.images.slice(0,3).forEach((src,i)=>{const b=button('',()=>{openDetail(a);pageIndex=i;showPage();});b.setAttribute('aria-label',a.name+' '+v.page_labels[i]);b.append(image(src,v.page_labels[i]));strip.append(b);});strip.append(button(v.images.length+'张预览',()=>openDetail(a),'more'));const body=el('div',undefined,'card-body'),h=el('h3');h.append(button(a.name,()=>openDetail(a)));body.append(h,el('p',a.description));const meta=el('div',undefined,'card-meta'),pills=el('div');pills.append(el('span',['reference','ppt_reference'].includes(a.kind)?'参考':a.total_pages+'页'));const sw=el('div',undefined,'swatches');if(a.kind==='pptx'&&a.variants.length>1){a.variants.forEach(way=>{const b=button('',()=>choose(a,way.id),'swatch');b.style.backgroundColor=way.color;b.setAttribute('aria-label',a.name+' '+way.label);b.title=way.label;sw.append(b);});sw.append(el('small',a.variants.length+(a.variant_kind==='style_and_color'?'风格/配色':'配色')));}else{sw.append(el('small',['reference','ppt_reference'].includes(a.kind)?'原始风格参考':'单一源版本'));}meta.append(pills,sw);body.append(meta,el('div',a.status,'card-status'));article.append(cover,strip,body);return article;}
function render(){syncSourceButtons();const rows=filtered(),pages=Math.ceil(rows.length/12);state.page=Math.min(state.page,Math.max(1,pages));$('grid').replaceChildren();$('count').textContent=rows.length+'个资源系列 / 类别';$('scope').textContent=state.section==='html'?'本地网页、源码参考和官网模板同页查找。':'本地可用、视觉参考和官网入口分开标注。';$('section-title').textContent={all:'为内容选结构，为表达选风格',pptx:'PPT 模板与官网案例',html:'HTML 网页、源码与官网案例',component:'信息组件：按内容关系自动匹配'}[state.section];if(!rows.length){const e=el('div',undefined,'empty');e.append(el('h3','没有匹配的资源'),el('p','试着减少一个筛选条件，或清空搜索词。'));$('grid').append(e);}for(const a of rows.slice((state.page-1)*12,state.page*12))$('grid').append(isOfficial(a)?officialCard(a):card(a));$('pagination').replaceChildren();for(let i=1;i<=pages;i++){const b=button(String(i),()=>{state.page=i;render();$('library').scrollIntoView({block:'start'});});if(i===state.page)b.setAttribute('aria-current','page');b.setAttribute('aria-label','资源第'+i+'页');$('pagination').append(b);}}
function fact(label,value){$('facts').append(el('dt',label),el('dd',value));}
function openDetail(a){active=a;pageIndex=isOfficial(a)?cardPages.get(a.id)||0:0;const v=current(a);$('detail-title').textContent=a.name;$('detail-type').textContent=labels[a.kind];$('detail-description').textContent=a.description;$('variant').replaceChildren();a.variants.forEach(w=>{const o=el('option',w.label+(a.variants.length>1?(a.variant_kind==='style_and_color'?'（共用布局的风格文件）':'（实际配色文件）'):''));o.value=w.id;$('variant').append(o);});$('variant').value=v.id;$('facts').replaceChildren();if(isOfficial(a)){fact('案例来源',a.sample_attribution+' · '+a.sample_name);if(a.total_pages)fact('官网标示页数',String(a.total_pages));}else{fact('已保存预览 / 原稿页数',v.images.length+'张 / '+a.total_pages+'页');}if(v.dimensions)fact('实际PowerPoint画布',v.dimensions);fact('适用行业与场景',[...a.industries,...a.scenarios].join(' / '));fact('状态',a.status);fact('许可与署名',a.license+' · '+a.attribution);if(a.terms){const link=el('a','查看来源使用条件');link.href=a.terms;link.target='_blank';link.rel='noopener noreferrer';$('facts').append(el('dt','官网条件'));const value=el('dd');value.append(link);$('facts').append(value);}if(v.source_sha256){const box=el('details'),heading=el('summary','文件版本与校验');box.append(heading,el('p',v.source_sha256,'file-hash'));$('facts').append(box);}const download=$('download');download.hidden=!v.file;if(v.file){download.href=v.file;download.download=a.id+'-'+v.id+(a.kind==='html'?'.html':'.pptx');download.textContent='下载当前'+(a.kind==='html'?'HTML':'PPTX')+'源版本 ↓';}$('download-html-bundle').hidden=!v.bundle_download;if(v.bundle_download)$('download-html-bundle').href=v.bundle_download;$('open-html').hidden=!(a.kind==='html'&&v.file);if(a.kind==='html'&&v.file)$('open-html').href=v.file;$('source-link').hidden=!a.source_url;if(a.source_url){$('source-link').href=a.source_url;$('source-link').textContent=isOfficial(a)?'官网预览与使用 ↗':'查看原始来源（联网） ↗';}$('copy-prompt').textContent=(isOfficial(a)||['reference','ppt_reference'].includes(a.kind))?'复制风格参考需求':'复制制作指令';$('prompt-fallback').hidden=true;$('all-pages').hidden=true;$('all-pages-toggle').textContent='展开全部已保存页面';$('all-pages').replaceChildren();$('thumbs').replaceChildren();v.images.forEach((src,i)=>{const b=button('',()=>{pageIndex=i;showPage();});b.setAttribute('aria-label',v.page_labels[i]);b.append(image(src,v.page_labels[i]),el('small',v.page_labels[i]));$('thumbs').append(b);});showPage();if(!$('detail').open)$('detail').showModal();$('detail').scrollTop=0;}
function showPage(){const v=current(active);pageIndex=(pageIndex+v.images.length)%v.images.length;$('preview-image').src=v.images[pageIndex];$('preview-image').alt=active.name+' '+v.page_labels[pageIndex];$('page-caption').textContent=v.page_labels[pageIndex]+' · 已保存预览 '+(pageIndex+1)+' / '+v.images.length;$('thumbs').querySelectorAll('button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===pageIndex)));}
function prompt(a){if(isOfficial(a)){const format=a.kind==='official_ppt'?'PPTX':'HTML或源码';return '使用 PPT-Factory，参考「'+a.name+'」，官网入口 '+a.official_url+'。我会提供官网取得的'+format+'或指定具体模板。请继承我确认的视觉风格，按本次真实材料重新编排，先提供代表页。';}const v=current(a);let locationText='';if(v.file){const u=new URL(v.file,location.href);locationText=u.protocol==='file:'?decodeURIComponent(u.pathname).replace(/^\/([a-zA-Z]:)/,'$1'):u.href;}return '使用PPT-Factory，'+(['reference','ppt_reference'].includes(a.kind)?'参考“'+a.name+'”的视觉表达，先检查该来源及适配边界。':'以“'+a.name+' / '+v.label+'”为设计起点。')+(locationText?'源文件：'+locationText+'。SHA256：'+v.source_sha256+'。':'原始来源：'+(a.source_url||'本包预览')+'。这是设计参考，不是已适配生成模板。')+engineHint()+'先核对当前工作根目录、实际可访问文件和制作环境，不自动安装。根据我接下来提供的真实内容、受众与材料选择适合的组件；不要求我逐个手选，不强套相同内页。保留原稿，另存到私人projects任务目录。先确认内容与设计、展示完整预览，再按固定版本生成和检查。样例数字与占位内容全部替换，不编造业务结果。每次只问一个缺失的关键问题。';}
async function copyPrompt(){const content=prompt(active);try{if(!navigator.clipboard)throw Error('unavailable');await navigator.clipboard.writeText(content);$('copy-prompt').textContent='已复制，粘贴给WorkBuddy / Codex';}catch{$('prompt-fallback').hidden=false;$('prompt-text').value=content;$('prompt-text').focus();$('prompt-text').select();}}
for(const b of document.querySelectorAll('[data-section]'))b.addEventListener('click',()=>{state.section=b.dataset.section;state.page=1;for(const n of document.querySelectorAll('[data-section]'))n.setAttribute('aria-pressed',String(n===b));render();$('library').scrollIntoView({block:'start'});});
$('search').addEventListener('input',e=>{state.search=e.target.value.trim().toLocaleLowerCase();state.page=1;render();});for(const id of ['industry','style','color','availability','sort'])$(id).addEventListener('change',e=>{state[id]=e.target.value;state.page=1;render();});$('reset').addEventListener('click',()=>{for(const id of ['industry','style','color','availability']){state[id]='';$(id).value='';}state.search='';$('search').value='';state.favorites=false;$('favorites').setAttribute('aria-pressed','false');state.page=1;render();});$('favorites').addEventListener('click',()=>{state.favorites=!state.favorites;state.page=1;$('favorites').setAttribute('aria-pressed',String(state.favorites));render();});$('variant').addEventListener('change',e=>choose(active,e.target.value));$('prev').addEventListener('click',()=>{pageIndex--;showPage();});$('next').addEventListener('click',()=>{pageIndex++;showPage();});$('all-pages-toggle').addEventListener('click',()=>{const hidden=$('all-pages').hidden;$('all-pages').hidden=!hidden;$('all-pages-toggle').textContent=hidden?'收起全部已保存页面':'展开全部已保存页面';if(hidden&&!$('all-pages').children.length)current(active).images.forEach((src,i)=>$('all-pages').append(image(src,current(active).page_labels[i])));});$('copy-prompt').addEventListener('click',copyPrompt);$('close-detail').addEventListener('click',()=>$('detail').close());for(const id of ['help','start-ai','open-about'])$(id).addEventListener('click',()=>$('help-dialog').showModal());$('close-help').addEventListener('click',()=>$('help-dialog').close());$('browse').addEventListener('click',()=>$('library').scrollIntoView({block:'start'}));document.addEventListener('keydown',e=>{if($('detail').open&&!['INPUT','SELECT','TEXTAREA'].includes(document.activeElement.tagName)){if(e.key==='ArrowLeft'){pageIndex--;showPage();}if(e.key==='ArrowRight'){pageIndex++;showPage();}}});if(catalog.tool_package)$('tool-download').href=catalog.tool_package;else $('tool-download').hidden=true;stats();fillFilters();render();renderSources();
