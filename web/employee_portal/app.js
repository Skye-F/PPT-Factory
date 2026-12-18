'use strict';
function localPath(relative){const u=new URL(relative,location.href);return u.protocol==='file:'?decodeURIComponent(u.pathname).replace(/^\/([a-zA-Z]:)/,'$1'):u.href;}
function engineHint(){const m=catalog.tool_metadata;if(!m)return '模板目录只是素材，请明确关联已有制作工作区及其运行环境，不使用旧f917464副本。';return '模板网页目录不是制作根目录。配套引擎源码版本：'+m.source_commit+'，工具ZIP SHA256：'+m.sha256+'。先读取本包“AI工具/开始制作.md”；接续工具：'+localPath(m.startup)+'。明确使用已就绪的工作副本/factory及其已核对Python；未建立时仅从固定工具ZIP创建全新工作副本，不安装依赖、不覆盖旧目录，不静默改用已安装f917464。';}
function renderSources() {
  const area = $('source-libraries');
  for (const item of catalog.source_libraries || []) {
    const tile = el('article',undefined,'source-library');
    tile.append(el('span',item.kind==='catalog'?'远程目录':'固定来源','eyebrow'),el('h3',item.name),
      el('p',`${item.count} 份原始文件或目录条目 · ${item.license}`),el('p',item.status));
    if (['slide-forge','beautiful-html'].includes(item.id)) {
      const browse = button('按分类浏览此来源',()=>{
        const format = item.id==='slide-forge'?'pptx':'html';
        document.querySelector(`[data-section="${format}"]`).click();
        $('reset').click();
        const field = $('provider');
        field.value = item.id==='slide-forge'?'SlideForge':'Beautiful HTML';
        field.dispatchEvent(new Event('change'));
      });
      tile.append(browse);
    }
    tile.append(officialLink({official_url:item.source_url},'查看源站 ↗'));
    if (item.archive) {
      const link = el('a','下载完整原始库 ↓');
      link.href = item.archive;
      link.download = item.id+'.zip';
      tile.append(link);
    }
    tile.append(el('small',`源码版本 ${item.commit.slice(0,12)} · ${item.attribution}`));
    area.append(tile);
  }
}
const catalog=window.EMPLOYEE_CATALOG,assets=catalog.assets,$=id=>document.getElementById(id);
const labels={pptx:'可编辑PPT',raw_ppt:'原始PPT源文件',html:'本地HTML',component:'信息组件',reference:'HTML源码参考',ppt_reference:'PPT视觉参考 · 图片稿',official_ppt:'PPT官网',official_html:'HTML官网'};
const state={section:'all',mode:'all',personal:'favorites',search:'',purpose:'',provider:'',industry:'',style:'',color:'',availability:'',favorites:false,page:1,sort:'default'},selected=new Map();
const cardPages = new Map();
const isOfficial = asset => Boolean(asset.official_url);
let favorites=new Set(),active=null,pageIndex=0;
try{favorites=new Set(JSON.parse(localStorage.getItem('ppt-factory-employee-favorites')||'[]'));}catch{}
const el=(tag,value,cls)=>{const n=document.createElement(tag);if(value!==undefined)n.textContent=value;if(cls)n.className=cls;return n;};

const sectionKinds = {pptx:['pptx','ppt_reference','official_ppt','raw_ppt'], html:['html','reference','official_html'], component:['component']};
const facetKeys = {purpose:'scenarios', provider:'provider', industry:'industries', style:'styles'};
const colors = {'黑色':'#191922','白色':'#FFFDFC','灰色':'#8A8C96','米色':'#DDD0A9','棕色':'#866044','红色':'#BC3B42',
  '橙色':'#DF8935','黄色':'#E7BB38','绿色':'#428768','蓝色':'#4083BD','紫色':'#795FAD','粉色':'#D184A7'};
const htmlColors = {'report-deck':'蓝色','report-analysis':'蓝色','report-report':'蓝色','html-8-bit-orbit':'紫色',
  'html-biennale-yellow':'黄色','html-block-frame':'黑色','html-blue-professional':'蓝色','html-bold-poster':'白色',
  'html-broadside':'橙色','html-capsule':'米色','html-cartesian':'米色','html-cobalt-grid':'蓝色','html-coral':'橙色',
  'html-creative-mode':'蓝色','html-daisy-days':'黄色','html-editorial-forest':'绿色','html-editorial-tri-tone':'米色',
  'html-emerald-editorial':'绿色','html-grove':'绿色','html-long-table':'米色','html-mat':'米色','html-monochrome':'米色',
  'html-neo-grid-bold':'黄色','html-peoples-platform':'红色','html-pin-and-paper':'米色','html-pink-script':'粉色',
  'html-playful':'米色','html-raw-grid':'粉色','html-retro-windows':'蓝色','html-retro-zine':'米色','html-sakura-chroma':'粉色',
  'html-scatterbrain':'白色','html-signal':'蓝色','html-soft-editorial':'米色','html-stencil-tablet':'黑色','html-studio':'黑色','html-vellum':'蓝色'};
const styleGroups = {'开放排版':'简约留白','简约专业':'简约留白','几何现代':'现代几何','编辑排版':'杂志叙事','创意展示':'创意表达',
  '学术分栏':'学术严谨','专业蓝图':'学术严谨','轻盈网格':'简约留白','绿白留白':'简约留白','复古像素':'复古怀旧',
  '编辑叙事':'杂志叙事','瑞士秩序':'现代几何','渐变视野':'现代几何','粗体构建':'现代几何','自然有机':'自然有机',
  '蒸汽霓虹':'复古怀旧','孔版印刷':'复古怀旧','代码终端':'科技数字'};

function formatMatches(asset) {
  return state.section === 'all' || sectionKinds[state.section].includes(asset.kind);
}

function colorFamily(hex) {
  if (!/^#[\da-f]{6}$/i.test(hex || '')) return undefined;
  const [r,g,b] = hex.slice(1).match(/../g).map(value => parseInt(value,16)/255);
  const max = Math.max(r,g,b), min = Math.min(r,g,b), delta = max-min;
  if (max < .20) return '黑色';
  if (min > .93) return '白色';
  if (delta < .10) return '灰色';
  const hue = ((max===r ? (g-b)/delta : max===g ? 2+(b-r)/delta : 4+(r-g)/delta)*60+360)%360;
  if (hue > 25 && hue < 70 && delta < .3 && max > .65) return '米色';
  if (hue >= 20 && hue < 55 && max < .58) return '棕色';
  if (hue < 18 || hue >= 348) return '红色';
  if (hue < 44) return '橙色';
  if (hue < 68) return '黄色';
  if (hue < 171) return '绿色';
  if (hue < 254) return '蓝色';
  return hue < 296 ? '紫色' : '粉色';
}

function facetValues(asset, key) {
  if (key === 'color') return [asset.color_label,htmlColors[asset.id],...asset.variants.map(v=>colorFamily(v.color))].filter(Boolean);
  if (key === 'provider') return [asset.provider || 'PPT-Factory'];
  if (key === 'style') return asset.styles.map(value => styleGroups[value] || value);
  return asset[facetKeys[key]] || [];
}

function selectMatchingVariant(asset) {
  const possible = asset.variants.filter(v => (!state.style || !v.style_group || v.style_group === state.style) &&
    (!state.color || !v.color || colorFamily(v.color) === state.color));
  if (possible.length && !possible.some(v => v.id === current(asset).id)) selected.set(asset.id,possible[0].id);
}
function button(label,action,cls){const b=el('button',label,cls);b.type='button';b.addEventListener('click',action);return b;}
function current(a){return a.variants.find(v=>v.id===selected.get(a.id))||a.variants[0];}
function image(src,alt){const i=el('img');i.src=src;i.alt=alt;i.loading='lazy';i.addEventListener('error',()=>{$('notice').textContent='有预览图片无法读取，请保持完整解压目录；对应源文件可在详情核对。';},{once:true});return i;}
function saveFavorite(a){favorites.has(a.id)?favorites.delete(a.id):favorites.add(a.id);try{localStorage.setItem('ppt-factory-employee-favorites',JSON.stringify([...favorites]));}catch{$('notice').textContent='浏览器未允许保存收藏，本次浏览仍可使用。';}render();}
function stats(){const ppt=assets.filter(a=>a.kind==='pptx'),html=assets.filter(a=>a.kind==='html'),refs=assets.filter(a=>a.kind==='reference'),components=assets.filter(a=>a.kind==='component');$('stats').replaceChildren();[[ppt.length,'PPT模板系列',ppt.reduce((n,a)=>n+a.variants.length,0)+'个实际源版本 · '+assets.filter(a=>a.kind==='official_ppt').length+'个官网入口'],[html.length,'本地HTML作品',assets.filter(a=>a.kind==='official_html').length+'个网页官网入口'],[refs.length,'HTML源码参考','待离线/内容适配'],[components.length,'信息组件类别','按内容自动推荐']].forEach(([n,t,d])=>{const item=el('div');item.append(el('strong',String(n)),el('small',t),el('span',d));$('stats').append(item);});}
function fillFilters() {
  const scoped = assets.filter(formatMatches);
  for (const key of ['purpose','provider','industry','style','color']) {
    const select = $(key);
    const all = select.options[0];
    const values = [...new Set(scoped.flatMap(asset=>facetValues(asset,key)))].sort((a,b)=>a.localeCompare(b,'zh'));
    select.replaceChildren(all,...values.map(value=>new Option(value,value)));
    if (!values.includes(state[key])) state[key]='';
    select.value=state[key];
  }
}
function choose(asset,id) {
  selected.set(asset.id,id);
  if (state.color && current(asset).color && colorFamily(current(asset).color)!==state.color) {
    state.color='';
    $('color').value='';
  }
  render();
  if (active?.id===asset.id) openDetail(asset);
}
function filtered() {
  const availability = {
    download: asset => asset.variants.some(variant => variant.file),
    reference: asset => ['reference','ppt_reference'].includes(asset.kind),
    official: isOfficial,
    original: asset => asset.preview_origin === 'original',
    archive: asset => asset.kind === 'raw_ppt' || Boolean(asset.original_archive),
  };
  const rows = assets.filter(asset =>
    formatMatches(asset) &&
    ['purpose','provider','industry','style','color'].every(key=>!state[key] || facetValues(asset,key).includes(state[key])) &&
    (!state.favorites || favorites.has(asset.id)) &&
    (state.mode !== 'mine' || matchesPersonal(asset.id)) &&
    (!state.availability || availability[state.availability](asset)) &&
    (!state.search || [asset.name, asset.description, asset.provider, asset.official_kind, asset.color_label,
      ...Object.keys(facetKeys).flatMap(key=>facetValues(asset,key)), ...facetValues(asset,'color'),
      ...asset.variants.map(variant=>variant.label)].join(' ').toLocaleLowerCase().includes(state.search)));
  if (state.sort === 'name') rows.sort((a,b) => a.name.localeCompare(b.name,'zh'));
  if (state.sort === 'pages') rows.sort((a,b) => (b.total_pages || 0)-(a.total_pages || 0));
  if (state.mode === 'mine' && state.personal === 'recent') rows.sort((a,b) => recent.indexOf(a.id)-recent.indexOf(b.id));
  return rows;
}

function readList(key) {
  try {
    const result = JSON.parse(localStorage.getItem(`ppt-factory-library-${key}`) || '[]');
    return Array.isArray(result) ? result : [];
  } catch { return []; }
}
function persistList(key, value) {
  try { localStorage.setItem(`ppt-factory-library-${key}`, JSON.stringify(value)); }
  catch { $('notice').textContent = '浏览器不允许保存本机记录。'; }
}
let recent = readList('recent').filter(value=>typeof value==='string');
let reusable = readList('reusable').filter(value=>typeof value==='string');
let manual = readList('manual').filter(row=>row && ['pptx','html'].includes(row.format) && typeof row.name==='string' && typeof row.location==='string');

function matchesPersonal(id) {
  if (state.personal === 'recent') return recent.includes(id);
  if (state.personal === 'reusable') return reusable.includes(id);
  return favorites.has(id);
}

function updateReusableButton() {
  const saved = reusable.includes(active.id);
  $('save-reusable').textContent = saved ? '移出沉淀' : '存为沉淀';
  $('save-reusable').setAttribute('aria-pressed',String(saved));
}

function safeExternalAddress(value) {
  try {
    const address = new URL(value);
    if (address.protocol === 'https:' && !address.username && !address.password) return address.href;
  } catch {}
  return null;
}

function drawPersonalArea() {
  const area = $('personal-area');
  area.hidden = state.mode !== 'mine';
  if (area.hidden) return;
  const modes = $('personal-modes');
  modes.replaceChildren();
  for (const [id,label] of [['favorites','收藏'],['recent','最近浏览'],['reusable','沉淀与历史模板']]) {
    const selector = button(label, () => {state.personal=id;state.page=1;render();});
    selector.setAttribute('aria-pressed',String(state.personal===id));
    modes.append(selector);
  }
  const allowRegister = state.personal === 'reusable' && ['pptx','html'].includes(state.section);
  $('personal-add').hidden = !allowRegister;
  const records = $('personal-records');
  records.replaceChildren();
  if (state.personal !== 'reusable') return;
  for (const row of manual) {
    if (state.section !== 'all' && state.section !== row.format) continue;
    if (state.search && ![row.name,row.note,row.location].join(' ').toLowerCase().includes(state.search)) continue;
    const record = el('article',undefined,'personal-record');
    record.append(el('strong',row.name),el('p',row.note || ''),el('small',row.location));
    const address = safeExternalAddress(row.location);
    if (address) record.append(officialLink({official_url:address},'打开模板链接 ↗'));
    else if (/^[a-zA-Z]:[\\/]/.test(row.location)) {
      const parts = row.location.replaceAll('\\','/').split('/');
      const local = 'file:///' + parts[0] + '/' + parts.slice(1).map(encodeURIComponent).join('/');
      record.append(officialLink({official_url:local},'打开本机模板 ↗'));
    }
    record.append(button('移除记录',()=>{manual=manual.filter(item=>item!==row);persistList('manual',manual);render();}));
    records.append(record);
  }
  records.append(el('p','在详情点「存为沉淀」，或登记以前的本地文件路径和网页链接。记录保存在本机浏览器。','personal-tip'));
}

function renderFacet() {
  const area = $('browse-facet');
  area.replaceChildren();
  area.hidden = !['color','style'].includes(state.mode);
  if (area.hidden) return;
  const key = state.mode;
  const values = [...new Set(assets.filter(formatMatches).flatMap(asset=>facetValues(asset,key)))].sort((a,b)=>a.localeCompare(b,'zh'));
  for (const value of ['',...values]) {
    const control = button(value || '全部',()=>{
      state[key]=value;
      $(key).value=value;
      state.page=1;
      render();
    },'facet-chip');
    if (key==='color' && colors[value]) {
      const dot = el('span',undefined,'color-dot');
      dot.style.backgroundColor=colors[value];
      control.prepend(dot);
    }
    control.setAttribute('aria-pressed',String(state[key]===value));
    area.append(control);
  }
}

for (const item of document.querySelectorAll('[data-mode]')) {
  item.addEventListener('click',()=>{
    state.mode=item.dataset.mode;
    state.page=1;
    if (state.mode==='mine') {
      for (const key of ['purpose','provider','industry','style','color','availability']) {state[key]='';$(key).value='';}
      state.favorites=false;
      $('favorites').setAttribute('aria-pressed','false');
    }
    if (state.mode==='all') {
      for (const key of ['color','style']) {state[key]='';$(key).value='';}
    }
    render();
  });
}

$('personal-add').addEventListener('click',()=>{
  $('personal-form').reset();
  $('personal-error').textContent='';
  $('personal-dialog').showModal();
});
$('close-personal').addEventListener('click',()=>$('personal-dialog').close());
$('toggle-filters').addEventListener('click',()=>{
  const control = $('toggle-filters');
  const visible = control.getAttribute('aria-expanded') !== 'true';
  control.setAttribute('aria-expanded',String(visible));
  control.textContent = visible ? '收起细分筛选' : '展开细分筛选';
});
$('personal-form').addEventListener('submit',event=>{
  event.preventDefault();
  const fields = new FormData(event.currentTarget);
  const name = String(fields.get('name')).trim();
  const location = String(fields.get('location')).trim();
  if (!name || !(safeExternalAddress(location) || /^[a-zA-Z]:[\\/][^<>|?*\u0000-\u001f]+$/.test(location))) {
    $('personal-error').textContent = '请输入模板名称和本机绝对路径，或 HTTPS 链接。';
    return;
  }
  if (manual.some(row=>row.format===state.section && row.location===location)) {
    $('personal-error').textContent = '这个地址已经登记。';
    return;
  }
  manual.unshift({format:state.section,name,location,note:String(fields.get('note')).trim()});
  persistList('manual',manual);
  $('personal-dialog').close();
  render();
});
$('save-reusable').addEventListener('click',()=>{
  reusable = reusable.includes(active.id) ? reusable.filter(id=>id!==active.id) : [...reusable,active.id];
  persistList('reusable',reusable);
  updateReusableButton();
  render();
});

function officialLink(asset, label) {
  const link = el('a', label, 'official-link');
  link.href = asset.official_url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

const sourceButtons = [['show-mixed', ''], ['show-local', 'download'], ['show-official', 'official'], ['show-original', 'original'], ['show-archive', 'archive']];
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
function card(a){selectMatchingVariant(a);const v=current(a),article=el('article',undefined,'card');article.dataset.assetId=a.id;const cover=el('div',undefined,'cover'),open=button('',()=>openDetail(a),'cover-button');open.setAttribute('aria-label','查看 '+a.name);open.append(image(v.images[0],a.name+' '+v.page_labels[0]));const heart=button(favorites.has(a.id)?'♥':'♡',()=>saveFavorite(a),'heart');heart.setAttribute('aria-label','收藏 '+a.name);heart.setAttribute('aria-pressed',String(favorites.has(a.id)));cover.append(open,el('span',labels[a.kind],'kind-tag'),heart);const strip=el('div',undefined,'strip');v.images.slice(0,3).forEach((src,i)=>{const b=button('',()=>{openDetail(a);pageIndex=i;showPage();});b.setAttribute('aria-label',a.name+' '+v.page_labels[i]);b.append(image(src,v.page_labels[i]));strip.append(b);});strip.append(button(v.images.length+'张预览',()=>openDetail(a),'more'));const body=el('div',undefined,'card-body'),h=el('h3');h.append(button(a.name,()=>openDetail(a)));body.append(h,el('p',a.description));const meta=el('div',undefined,'card-meta'),pills=el('div');pills.append(el('span',a.kind==='raw_ppt'?`${a.variants.length}个源版本`:['reference','ppt_reference'].includes(a.kind)?'参考':a.total_pages+'页'));const sw=el('div',undefined,'swatches');if(a.kind==='raw_ppt'){sw.append(button('选风格与下载',()=>openDetail(a),'raw-choose'));}else if(a.kind==='pptx'&&a.variants.length>1){a.variants.forEach(way=>{const b=button('',()=>choose(a,way.id),'swatch');b.style.backgroundColor=way.color;b.setAttribute('aria-label',a.name+' '+way.label);b.title=way.label;sw.append(b);});sw.append(el('small',a.variants.length+(a.variant_kind==='style_and_color'?'风格/配色':'配色')));}else{sw.append(el('small',['reference','ppt_reference'].includes(a.kind)?'原始风格参考':'单一源版本'));}meta.append(pills,sw);body.append(meta,el('div',a.status,'card-status'));article.append(cover,strip,body);return article;}
function render(){document.body.dataset.portalSection=state.section;for(const tab of document.querySelectorAll('[data-mode]'))tab.setAttribute('aria-pressed',String(tab.dataset.mode===state.mode));renderFacet();drawPersonalArea();syncSourceButtons();const rows=filtered(),pages=Math.ceil(rows.length/12);state.page=Math.min(state.page,Math.max(1,pages));$('grid').replaceChildren();$('count').textContent=rows.length+'个资源系列 / 类别';$('scope').textContent=state.section==='html'?'本地网页、源码参考和官网模板同页查找。':'本地可用、视觉参考和官网入口分开标注。';$('section-title').textContent={all:'全部设计资源',pptx:'PPT 模板',html:'HTML 网页模板',component:'信息组件'}[state.section];if(!rows.length){const e=el('div',undefined,'empty');e.append(el('h3','没有匹配的资源'),el('p',state.mode==='mine'?'打开模板详情后可查看浏览记录，也能收藏或存为沉淀。':'试着减少一个筛选条件，或清空搜索词。'));$('grid').append(e);}for(const a of rows.slice((state.page-1)*12,state.page*12))$('grid').append(isOfficial(a)?officialCard(a):card(a));$('pagination').replaceChildren();for(let i=1;i<=pages;i++){const b=button(String(i),()=>{state.page=i;render();$('library').scrollIntoView({block:'start'});});if(i===state.page)b.setAttribute('aria-current','page');b.setAttribute('aria-label','资源第'+i+'页');$('pagination').append(b);}}
function fact(label,value){$('facts').append(el('dt',label),el('dd',value));}
function openDetail(a){active=a;recent=[a.id,...recent.filter(id=>id!==a.id)].slice(0,80);persistList('recent',recent);selectMatchingVariant(a);updateReusableButton();pageIndex=isOfficial(a)?cardPages.get(a.id)||0:0;const v=current(a);$('detail-title').textContent=a.name;$('detail-type').textContent=labels[a.kind];$('detail-description').textContent=a.description;$('variant').replaceChildren();a.variants.forEach(w=>{const o=el('option',w.label+(a.variants.length>1?(a.kind==='raw_ppt'?'':a.variant_kind==='style_and_color'?'（共用布局的风格文件）':'（实际配色文件）'):''));o.value=w.id;$('variant').append(o);});$('variant').value=v.id;$('facts').replaceChildren();if(isOfficial(a)){fact('案例来源',a.sample_attribution+' · '+a.sample_name);if(a.total_pages)fact('官网标示页数',String(a.total_pages));}else if(a.kind==='raw_ppt'){fact('当前预览','同类案例 · 选择后可下载该风格源文件');}else{fact('已保存预览 / 原稿页数',v.images.length+'张 / '+a.total_pages+'页');}if(v.dimensions)fact('实际PowerPoint画布',v.dimensions);fact('适用行业与场景',[...a.industries,...a.scenarios].join(' / '));fact('状态',a.status);fact('许可与署名',a.license+' · '+a.attribution);if(a.terms){const link=el('a','查看来源使用条件');link.href=a.terms;link.target='_blank';link.rel='noopener noreferrer';$('facts').append(el('dt','官网条件'));const value=el('dd');value.append(link);$('facts').append(value);}if(v.source_sha256){const box=el('details'),heading=el('summary','文件版本与校验');box.append(heading,el('p',v.source_sha256,'file-hash'));$('facts').append(box);}const download=$('download');download.hidden=!v.file;if(v.file){download.href=v.file;download.download=a.id+'-'+v.id+(a.kind==='html'?'.html':'.pptx');download.textContent='下载当前'+(a.kind==='html'?'HTML':'PPTX')+'源版本 ↓';}$('download-original-archive').hidden=!a.original_archive;if(a.original_archive)$('download-original-archive').href=a.original_archive;$('download-html-bundle').hidden=!v.bundle_download;if(v.bundle_download)$('download-html-bundle').href=v.bundle_download;$('open-html').hidden=!(a.kind==='html'&&v.file);if(a.kind==='html'&&v.file)$('open-html').href=v.file;$('source-link').hidden=!a.source_url;if(a.source_url){$('source-link').href=a.source_url;$('source-link').textContent=isOfficial(a)?'官网预览与使用 ↗':'查看原始来源（联网） ↗';}$('copy-prompt').textContent=(isOfficial(a)||['reference','ppt_reference'].includes(a.kind))?'复制风格参考需求':'复制制作指令';$('prompt-fallback').hidden=true;$('all-pages').hidden=true;$('all-pages-toggle').textContent='展开全部已保存页面';$('all-pages').replaceChildren();$('thumbs').replaceChildren();v.images.forEach((src,i)=>{const b=button('',()=>{pageIndex=i;showPage();});b.setAttribute('aria-label',v.page_labels[i]);b.append(image(src,v.page_labels[i]),el('small',v.page_labels[i]));$('thumbs').append(b);});showPage();if(!$('detail').open)$('detail').showModal();$('detail').scrollTop=0;}
function showPage(){const v=current(active);pageIndex=(pageIndex+v.images.length)%v.images.length;$('preview-image').src=v.images[pageIndex];$('preview-image').alt=active.name+' '+v.page_labels[pageIndex];$('page-caption').textContent=v.page_labels[pageIndex]+' · 已保存预览 '+(pageIndex+1)+' / '+v.images.length;$('thumbs').querySelectorAll('button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===pageIndex)));}
function prompt(a){if(isOfficial(a)){const format=a.kind==='official_ppt'?'PPTX':'HTML或源码';return '使用 PPT-Factory，参考「'+a.name+'」，官网入口 '+a.official_url+'。我会提供官网取得的'+format+'或指定具体模板。请继承我确认的视觉风格，按本次真实材料重新编排，先提供代表页。';}const v=current(a);let locationText='';if(v.file){const u=new URL(v.file,location.href);locationText=u.protocol==='file:'?decodeURIComponent(u.pathname).replace(/^\/([a-zA-Z]:)/,'$1'):u.href;}return '使用PPT-Factory，'+(['reference','ppt_reference'].includes(a.kind)?'参考“'+a.name+'”的视觉表达，先检查该来源及适配边界。':'以“'+a.name+' / '+v.label+'”为设计起点。')+(locationText?'源文件：'+locationText+'。SHA256：'+v.source_sha256+'。':'原始来源：'+(a.source_url||'本包预览')+'。这是设计参考，不是已适配生成模板。')+engineHint()+'先核对当前工作根目录、实际可访问文件和制作环境，不自动安装。根据我接下来提供的真实内容、受众与材料选择适合的组件；不要求我逐个手选，不强套相同内页。保留原稿，另存到私人projects任务目录。先确认内容与设计、展示完整预览，再按固定版本生成和检查。样例数字与占位内容全部替换，不编造业务结果。每次只问一个缺失的关键问题。';}
async function copyPrompt(){const content=prompt(active);try{if(!navigator.clipboard)throw Error('unavailable');await navigator.clipboard.writeText(content);$('copy-prompt').textContent='已复制，粘贴给WorkBuddy / Codex';}catch{$('prompt-fallback').hidden=false;$('prompt-text').value=content;$('prompt-text').focus();$('prompt-text').select();}}
for(const b of document.querySelectorAll('[data-section]'))b.addEventListener('click',()=>{state.section=b.dataset.section;state.page=1;fillFilters();for(const n of document.querySelectorAll('[data-section]'))n.setAttribute('aria-pressed',String(n===b));render();$('library').scrollIntoView({block:'start'});});
$('search').addEventListener('input',e=>{state.search=e.target.value.trim().toLocaleLowerCase();state.page=1;render();});for(const id of ['purpose','provider','industry','style','color','availability','sort'])$(id).addEventListener('change',e=>{state[id]=e.target.value;state.page=1;render();});$('reset').addEventListener('click',()=>{for(const id of ['purpose','provider','industry','style','color','availability']){state[id]='';$(id).value='';}state.search='';$('search').value='';state.favorites=false;$('favorites').setAttribute('aria-pressed','false');state.page=1;render();});$('favorites').addEventListener('click',()=>{state.favorites=!state.favorites;state.page=1;$('favorites').setAttribute('aria-pressed',String(state.favorites));render();});$('variant').addEventListener('change',e=>choose(active,e.target.value));$('prev').addEventListener('click',()=>{pageIndex--;showPage();});$('next').addEventListener('click',()=>{pageIndex++;showPage();});$('all-pages-toggle').addEventListener('click',()=>{const hidden=$('all-pages').hidden;$('all-pages').hidden=!hidden;$('all-pages-toggle').textContent=hidden?'收起全部已保存页面':'展开全部已保存页面';if(hidden&&!$('all-pages').children.length)current(active).images.forEach((src,i)=>$('all-pages').append(image(src,current(active).page_labels[i])));});$('copy-prompt').addEventListener('click',copyPrompt);$('close-detail').addEventListener('click',()=>$('detail').close());for(const id of ['help','start-ai','open-about'])$(id).addEventListener('click',()=>$('help-dialog').showModal());$('close-help').addEventListener('click',()=>$('help-dialog').close());$('browse').addEventListener('click',()=>$('library').scrollIntoView({block:'start'}));document.addEventListener('keydown',e=>{if($('detail').open&&!['INPUT','SELECT','TEXTAREA'].includes(document.activeElement.tagName)){if(e.key==='ArrowLeft'){pageIndex--;showPage();}if(e.key==='ArrowRight'){pageIndex++;showPage();}}});if(catalog.tool_package)$('tool-download').href=catalog.tool_package;else $('tool-download').hidden=true;stats();fillFilters();render();renderSources();
