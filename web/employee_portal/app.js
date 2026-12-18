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
const state={section:'all',mode:'all',facetOpen:false,personal:'favorites',search:'',purpose:'',provider:'',industry:'',style:'',color:'',availability:'',page:1,sort:'default'},selected=new Map();
const cardPages = new Map();
const isOfficial = asset => Boolean(asset.official_url);
let favorites=new Set(),active=null,pageIndex=0;
try{favorites=new Set(JSON.parse(localStorage.getItem('ppt-factory-employee-favorites')||'[]'));}catch{}
const el=(tag,value,cls)=>{const n=document.createElement(tag);if(value!==undefined)n.textContent=value;if(cls)n.className=cls;return n;};

const sectionKinds = {pptx:['pptx','ppt_reference','official_ppt','raw_ppt'], html:['html','reference','official_html'], component:['component']};
const facetKeys = {purpose:'scenarios', provider:'provider', industry:'industries', style:'styles'};
const assetPurposes = {
  'orbit-project':'项目推进', 'evidence-review':'经营汇报', 'workshop-training':'培训教学',
  'mirror-product':'产品与提案', 'budget-story':'数据与关系', 'common-foundation':'经营汇报',
  'open-minimal-elegant':'品牌与通用',
};
const purposeAliases = {
  '教学演示':'培训教学', '知识讲解':'培训教学', '技术教学':'培训教学',
  '作品展示':'作品与案例', '竞赛答辩':'研究答辩', '数据看板':'数据与关系',
  '创意提案':'产品与提案', '年度复盘':'经营汇报', '市场分析':'营销与发布',
  '网页演示':'网页版PPT汇报', '阅读长页':'阅读分享',
};
const colors = {'黑色':'#191922','白色':'#FFFDFC','灰色':'#8A8C96','米色':'#DDD0A9','棕色':'#866044','红色':'#BC3B42',
  '橙色':'#DF8935','黄色':'#E7BB38','绿色':'#428768','蓝色':'#4083BD','紫色':'#795FAD','粉色':'#D184A7'};
const styleGroups = {'开放排版':'简约留白','简约专业':'简约留白','几何现代':'现代几何','编辑排版':'杂志叙事','创意展示':'创意表达',
  '学术分栏':'学术严谨','专业蓝图':'学术严谨','轻盈网格':'简约留白','绿白留白':'简约留白','复古像素':'复古怀旧',
  '编辑叙事':'杂志叙事','瑞士秩序':'现代几何','渐变视野':'现代几何','粗体构建':'现代几何','自然有机':'自然有机',
  '蒸汽霓虹':'复古怀旧','孔版印刷':'复古怀旧','代码终端':'科技数字'};

function formatMatches(asset) {
  return state.section === 'all' || sectionKinds[state.section].includes(asset.kind);
}

function facetValues(asset, key) {
  if (key === 'color') return asset.variants.map(variant=>variant.preview_color).filter(Boolean);
  if (key === 'provider') return [asset.provider || 'PPT-Factory'];
  if (key === 'style') return asset.styles.map(value => styleGroups[value] || value);
  if (key === 'purpose') return assetPurposes[asset.id] ? [assetPurposes[asset.id]] :
    asset.scenarios.map(value => purposeAliases[value] || value);
  return asset[facetKeys[key]] || [];
}

function selectMatchingVariant(asset) {
  const possible = asset.variants.filter(v => (!state.style || !v.style_group || v.style_group === state.style) &&
    (!state.color || v.preview_color === state.color));
  if (possible.length && !possible.some(v => v.id === current(asset).id)) selected.set(asset.id,possible[0].id);
}
function button(label,action,cls){const b=el('button',label,cls);b.type='button';b.addEventListener('click',action);return b;}
function current(a){return a.variants.find(v=>v.id===selected.get(a.id))||a.variants[0];}
function image(src,alt){const i=el('img');i.src=src;i.alt=alt;i.loading='lazy';i.addEventListener('error',()=>{$('notice').textContent='有预览图片无法读取，请保持完整解压目录；对应源文件可在详情核对。';},{once:true});return i;}
function saveFavorite(a){favorites.has(a.id)?favorites.delete(a.id):favorites.add(a.id);try{localStorage.setItem('ppt-factory-employee-favorites',JSON.stringify([...favorites]));}catch{$('notice').textContent='浏览器未允许保存收藏，本次浏览仍可使用。';}render();}
function stats(){const ppt=assets.filter(a=>a.kind==='pptx'),html=assets.filter(a=>a.kind==='html'),refs=assets.filter(a=>a.kind==='reference'),components=assets.filter(a=>a.kind==='component');$('stats').replaceChildren();[[ppt.length,'PPT模板系列',ppt.reduce((n,a)=>n+a.variants.length,0)+'个实际源版本 · '+assets.filter(a=>a.kind==='official_ppt').length+'个官网入口'],[html.length,'本地HTML作品',assets.filter(a=>a.kind==='official_html').length+'个网页官网入口'],[refs.length,'HTML源码参考','待离线/内容适配'],[components.length,'信息组件类别','按内容自动推荐']].forEach(([n,t,d])=>{const item=el('div');item.append(el('strong',String(n)),el('small',t),el('span',d));$('stats').append(item);});}
function fillFilters() {
  const scoped = assets.filter(formatMatches);
  for (const key of ['provider','industry']) {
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
  if (state.color && current(asset).preview_color!==state.color) state.color='';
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
    (state.mode !== 'mine' || matchesPersonal(asset.id)) &&
    (!state.availability || availability[state.availability](asset)) &&
    (!state.search || [asset.name, asset.description, asset.provider, asset.official_kind, asset.color_label, ...asset.scenarios,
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
  area.hidden = state.mode==='mine' || !state.facetOpen;
  if (area.hidden) return;
  const key = state.mode==='all'?'purpose':state.mode;
  const values = [...new Set(assets.filter(formatMatches).flatMap(asset=>facetValues(asset,key)))].sort((a,b)=>a.localeCompare(b,'zh'));
  for (const value of ['',...values]) {
    const control = button(value || '全部',()=>{
      state[key]=value;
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
    const nextMode = item.dataset.mode;
    state.facetOpen = nextMode!=='mine' && (nextMode!==state.mode || !state.facetOpen);
    state.mode=nextMode;
    state.page=1;
    if (state.mode==='mine') {
      for (const key of ['purpose','provider','industry','style','color','availability']) {state[key]='';if($(key)) $(key).value='';}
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

const slidesgoColors = {'黑色':'black','白色':'white','灰色':'gray','蓝色':'blue','绿色':'green','黄色':'yellow',
  '橙色':'orange','棕色':'brown','米色':'cream','红色':'red','粉色':'pink','紫色':'purple'};
const slidesgoStyles = {'简约留白':'minimalist','商务专业':'professional','复古怀旧':'vintage','活泼多彩':'cute'};
const slidesgoPurposes = {'经营汇报':'business','培训教学':'education','营销与发布':'marketing','产品与提案':'technology',
  '研究答辩':'research','作品与案例':'portfolio','项目推进':'project-management','数据与关系':'infographics'};

function updateMoreLink() {
  const widget = $('more-sources');
  const link = $('more-source');
  widget.hidden = state.mode==='mine' || state.section==='component';
  if (state.section==='html') {
    link.href = 'https://github.com/zarazhangrui/beautiful-html-templates';
    link.textContent = '更多 HTML 官网模板 ↗';
  } else {
    const destination = slidesgoColors[state.color] || slidesgoStyles[state.style] || slidesgoPurposes[state.purpose] || (state.industry==='医疗健康'?'medical':'');
    link.href = 'https://slidesgo.com/' + destination;
    link.textContent = state.color ? `更多 ${state.color} Slidesgo 模板 ↗` : '更多 Slidesgo 模板 ↗';
  }
  const active = $('active-facets');
  active.replaceChildren();
  for (const key of ['purpose','style','color']) {
    if (!state[key]) continue;
    const tag = button(state[key]+' ×',()=>{state[key]='';state.page=1;render();});
    tag.setAttribute('aria-label',`清除 ${state[key]} 筛选`);
    active.append(tag);
  }
  active.hidden = !active.childElementCount;
}

function showHandoff(asset) {
  const ppt = ['pptx','raw_ppt','official_ppt'].includes(asset.kind);
  const manuallyEdited = asset.ai_use==='manual_only';
  const box = $('handoff-steps');
  box.hidden = !ppt;
  box.replaceChildren();
  const label = $('handoff-label');
  label.hidden = !ppt || manuallyEdited;
  $('handoff-mode').value = 'adapt';
  if (!ppt) return;
  const steps = el('ol');
  if (manuallyEdited) {
    box.append(el('strong','Slidesgo → PowerPoint 手工套版'),
      el('p','Slidesgo 的使用条款限制模板及其元数据用于 AI。'));
    steps.append(el('li','在官网按许可下载 PPTX，用 PowerPoint 打开并保留署名页。'),
      el('li','把自己的资料、受众和想要的通用风格发给 WorkBuddy。需要 AI 自由设计时，复制下方独立制作指令。'),
      el('li','由你在 PowerPoint 里把 AI 产出的文案和独立组件放入官网模板。'));
  } else {
    box.append(el('strong','把已获准用于 AI 的模板交给 WorkBuddy'));
    steps.append(el('li','下载具体的 PPTX 源文件，并核对该份模板的使用条件。'),
      el('li','放入本次任务已关联的本地文件夹，在 PPT-Factory 对话里指出文件名并提交真实资料。'),
      el('li','选沿用模板或参考风格，复制指令，并先看两三页代表预览。'));
  }
  box.append(steps);
  if (manuallyEdited && asset.terms) box.append(officialLink({official_url:asset.terms},'查看 Slidesgo 使用条款 ↗'));
}

function slidesgoContentPrompt() {
  return `使用 PPT-Factory。请只基于我提供的自有资料和通用视觉描述，独立设计一份可编辑的新 PPT，或输出逐页标题、短文案和图表建议。根据内容自由选择版式、原生图表、图标和有许可的配图，图表只使用我给的真实数据。先做三页代表稿。Slidesgo 原稿、截图及原站素材由我自己在 PowerPoint 中排版。`;
}

function licensedPrompt(asset) {
  const {file, source_sha256: sha} = current(asset);
  const instruction = file ? `在 WorkBuddy 的当前关联文件夹内查看 ${localPath(file)}，如文件另存过，请以我明确指定的实际路径为准。SHA256：${sha}。` :
    '我会将取得且许可用于本任务的 PPTX 放在当前关联文件夹，并告诉你具体路径。请先读回实际文件，再制定页型映射。';
  const source = asset.source_url ? `来源 ${asset.source_url}。` : '';
  return `使用 PPT-Factory，沿用「${asset.name}」中我确认的主题、字体、母版和品牌约束。${source}${instruction}${engineHint()} 保留原稿，另存新副本。先检查是否能在原稿副本中沿用母版，并报告需要新做的页面。根据真实材料自由决定页数、标题、结构、布局、原生可编辑图表、图标与配图。可删减示例页、复用合适版式或设计新页，数据须来自已核实材料。先报告继承的规则与素材缺口，展示三页代表稿供确认，再按流程生成。`;
}

const sourceButtons = [['show-mixed', ''], ['show-local', 'download'], ['show-official', 'official'], ['show-original', 'original'], ['show-archive', 'archive'], ['show-reference', 'reference']];
function syncSourceButtons() {
  for (const [id, value] of sourceButtons) {
    $(id).setAttribute('aria-pressed', String(state.availability === value));
  }
}
for (const [id, value] of sourceButtons) {
  $(id).addEventListener('click', () => {
    state.availability = value;
    state.page = 1;
    render();
  });
}

function officialCard(asset) {
  selectMatchingVariant(asset);
  const variant = current(asset);
  const article = el('article', undefined, 'card official-card');
  article.dataset.assetId = asset.id;
  article.dataset.previewColor = variant.preview_color || '';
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
    const thumb = button('', () => {
      if (state.color && variant.preview_page_colors?.[index] !== state.color) {
        state.color='';
        cardPages.set(asset.id,index);
        render();
        document.querySelector(`[data-asset-id="${asset.id}"] .official-thumbs button:nth-child(${index+1})`)?.focus();
        return;
      }
      selectPreview(index);
    });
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
  const savedPage = cardPages.get(asset.id) || 0;
  selectPreview(!state.color || variant.preview_page_colors?.[savedPage] === state.color ? savedPage : 0);
  preview.append(hero, thumbs);
  const tags = [...asset.scenarios, ...asset.industries, ...asset.styles, asset.color_label && `官网颜色：${asset.color_label}`, asset.canvas].filter(Boolean);
  const actions = el('div', undefined, 'official-actions');
  actions.append(officialLink(asset, '官网预览与使用 ↗'), button(asset.ai_use==='manual_only'?'使用步骤':'选为参考', () => openDetail(asset)));
  body.append(preview, caption, el('p', asset.sample_name, 'official-sample'), el('p', tags.join(' · ')), actions);
  article.append(body);
  return article;
}
function card(a){selectMatchingVariant(a);const v=current(a),article=el('article',undefined,'card');article.dataset.assetId=a.id;article.dataset.previewColor=v.preview_color||'';const cover=el('div',undefined,'cover'),open=button('',()=>openDetail(a),'cover-button');open.setAttribute('aria-label','查看 '+a.name);open.append(image(v.images[0],a.name+' '+v.page_labels[0]));const heart=button(favorites.has(a.id)?'♥':'♡',()=>saveFavorite(a),'heart');heart.setAttribute('aria-label','收藏 '+a.name);heart.setAttribute('aria-pressed',String(favorites.has(a.id)));cover.append(open,el('span',labels[a.kind],'kind-tag'),heart);const strip=el('div',undefined,'strip');v.images.slice(0,3).forEach((src,i)=>{const b=button('',()=>{openDetail(a);pageIndex=i;showPage();});b.setAttribute('aria-label',a.name+' '+v.page_labels[i]);b.append(image(src,v.page_labels[i]));strip.append(b);});strip.append(button(v.images.length+'张预览',()=>openDetail(a),'more'));const body=el('div',undefined,'card-body'),h=el('h3');h.append(button(a.name,()=>openDetail(a)));body.append(h,el('p',a.description));const meta=el('div',undefined,'card-meta'),pills=el('div');pills.append(el('span',a.kind==='raw_ppt'?`${a.variants.length}个源版本`:['reference','ppt_reference'].includes(a.kind)?'参考':a.total_pages+'页'));const sw=el('div',undefined,'swatches');if(a.kind==='raw_ppt'){sw.append(button('选风格与下载',()=>openDetail(a),'raw-choose'));}else if(a.kind==='pptx'&&a.variants.length>1){a.variants.forEach(way=>{const b=button('',()=>choose(a,way.id),'swatch');b.style.backgroundColor=way.color;b.setAttribute('aria-label',a.name+' '+way.label);b.title=way.label;sw.append(b);});sw.append(el('small',a.variants.length+(a.variant_kind==='style_and_color'?'风格/配色':'配色')));}else{sw.append(el('small',['reference','ppt_reference'].includes(a.kind)?'原始风格参考':'单一源版本'));}meta.append(pills,sw);body.append(meta,el('div',a.status,'card-status'));article.append(cover,strip,body);return article;}
function render(){document.body.dataset.portalSection=state.section;updateMoreLink();for(const tab of document.querySelectorAll('[data-mode]')){const active=tab.dataset.mode===state.mode;tab.setAttribute('aria-pressed',String(active));if(tab.dataset.mode!=='mine')tab.setAttribute('aria-expanded',String(active&&state.facetOpen));}renderFacet();drawPersonalArea();syncSourceButtons();const rows=filtered(),pages=Math.ceil(rows.length/12);state.page=Math.min(state.page,Math.max(1,pages));$('grid').replaceChildren();$('count').textContent=rows.length+'个资源系列 / 类别';$('scope').textContent=state.color?'颜色按实显封面筛选。更多配色可到原站选。':state.section==='html'?'本地网页、源码参考和官网模板同页查找。':'本地可用、视觉参考和官网入口分开标注。';$('section-title').textContent={all:'全部设计资源',pptx:'PPT 模板',html:'HTML 网页模板',component:'信息组件'}[state.section];if(!rows.length){const e=el('div',undefined,'empty');e.append(el('h3','没有匹配的资源'),el('p',state.mode==='mine'?'打开模板详情后可查看浏览记录，也能收藏或存为沉淀。':'试着减少一个筛选条件，或清空搜索词。'));$('grid').append(e);}for(const a of rows.slice((state.page-1)*12,state.page*12))$('grid').append(isOfficial(a)?officialCard(a):card(a));$('pagination').replaceChildren();for(let i=1;i<=pages;i++){const b=button(String(i),()=>{state.page=i;render();$('library').scrollIntoView({block:'start'});});if(i===state.page)b.setAttribute('aria-current','page');b.setAttribute('aria-label','资源第'+i+'页');$('pagination').append(b);}}
function fact(label,value){$('facts').append(el('dt',label),el('dd',value));}
function openDetail(a){active=a;showHandoff(a);recent=[a.id,...recent.filter(id=>id!==a.id)].slice(0,80);persistList('recent',recent);selectMatchingVariant(a);updateReusableButton();pageIndex=isOfficial(a)?cardPages.get(a.id)||0:0;const v=current(a);$('detail-title').textContent=a.name;$('detail-type').textContent=labels[a.kind];$('detail-description').textContent=a.description;$('variant').replaceChildren();a.variants.forEach(w=>{const o=el('option',w.label+(a.variants.length>1?(a.kind==='raw_ppt'?'':a.variant_kind==='style_and_color'?'（共用布局的风格文件）':'（实际配色文件）'):''));o.value=w.id;$('variant').append(o);});$('variant').value=v.id;$('facts').replaceChildren();if(isOfficial(a)){fact('案例来源',a.sample_attribution+' · '+a.sample_name);if(a.total_pages)fact('官网标示页数',String(a.total_pages));}else if(a.kind==='raw_ppt'){fact('当前预览','同类案例 · 选择后可下载该风格源文件');}else{fact('已保存预览 / 原稿页数',v.images.length+'张 / '+a.total_pages+'页');}if(v.dimensions)fact('实际PowerPoint画布',v.dimensions);fact('适用行业与场景',[...a.industries,...a.scenarios].join(' / '));fact('状态',a.status);fact('许可与署名',a.license+' · '+a.attribution);if(a.terms){const link=el('a','查看来源使用条件');link.href=a.terms;link.target='_blank';link.rel='noopener noreferrer';$('facts').append(el('dt','官网条件'));const value=el('dd');value.append(link);$('facts').append(value);}if(v.source_sha256){const box=el('details'),heading=el('summary','文件版本与校验');box.append(heading,el('p',v.source_sha256,'file-hash'));$('facts').append(box);}const download=$('download');download.hidden=!v.file;if(v.file){download.href=v.file;download.download=a.id+'-'+v.id+(a.kind==='html'?'.html':'.pptx');download.textContent='下载当前'+(a.kind==='html'?'HTML':'PPTX')+'源版本 ↓';}$('download-original-archive').hidden=!a.original_archive;if(a.original_archive)$('download-original-archive').href=a.original_archive;$('download-html-bundle').hidden=!v.bundle_download;if(v.bundle_download)$('download-html-bundle').href=v.bundle_download;$('open-html').hidden=!(a.kind==='html'&&v.file);if(a.kind==='html'&&v.file)$('open-html').href=v.file;$('source-link').hidden=!a.source_url;if(a.source_url){$('source-link').href=a.source_url;$('source-link').textContent=isOfficial(a)?'官网预览与使用 ↗':'查看原始来源（联网） ↗';}$('copy-prompt').textContent=a.ai_use==='manual_only'?'复制独立制作指令':'复制给 WorkBuddy';$('prompt-fallback').hidden=true;$('all-pages').hidden=true;$('all-pages-toggle').textContent='展开全部已保存页面';$('all-pages').replaceChildren();$('thumbs').replaceChildren();v.images.forEach((src,i)=>{const b=button('',()=>{pageIndex=i;showPage();});b.setAttribute('aria-label',v.page_labels[i]);b.append(image(src,v.page_labels[i]),el('small',v.page_labels[i]));$('thumbs').append(b);});showPage();if(!$('detail').open)$('detail').showModal();$('detail').scrollTop=0;}
function showPage(){const v=current(active);pageIndex=(pageIndex+v.images.length)%v.images.length;$('preview-image').src=v.images[pageIndex];$('preview-image').alt=active.name+' '+v.page_labels[pageIndex];$('page-caption').textContent=v.page_labels[pageIndex]+' · 已保存预览 '+(pageIndex+1)+' / '+v.images.length;$('thumbs').querySelectorAll('button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===pageIndex)));}
function prompt(asset) {
  if (asset.ai_use === 'manual_only') return slidesgoContentPrompt();
  const variant = current(asset);
  const {file, source_sha256: sha} = variant;
  if (!$('handoff-label').hidden) {
    if ($('handoff-mode').value === 'adapt') return licensedPrompt(asset);
    const source = file ? `「${localPath(file)}」（SHA256：${sha}）` : '（我会提供实际文件）';
    return `使用 PPT-Factory。只从我指定的可用原稿${source}归纳已确认的配色、字体、留白与整体气质。按本次真实资料重新设计内容、页数、布局、原生图表、图标及配图。原稿保持只读。先确认内容与设计并展示三页代表稿。${engineHint()}`;
  }
  if (isOfficial(asset)) {
    return `使用 PPT-Factory，参考「${asset.name}」，官网入口 ${asset.official_url}。我会提供已获准用于 AI 的 HTML 或源码。请继承我确认的视觉风格，按本次真实材料重新编排，先提供代表页。`;
  }
  const designReference = ['reference','ppt_reference'].includes(asset.kind);
  const direction = designReference ? `参考「${asset.name}」的视觉表达，先检查该来源及适配边界。` :
    `以「${asset.name} / ${variant.label}」为设计起点。`;
  const source = file ? `源文件：${localPath(file)}。SHA256：${sha}。` :
    `原始来源：${asset.source_url || '本包预览'}。请先明确这份资料能参考的范围。`;
  return `使用 PPT-Factory，${direction}${source}${engineHint()}先核对当前工作根目录、实际可访问文件和制作环境。根据我接下来提供的真实内容、受众与材料选择适合的组件，保留原稿，另存到私人 projects 任务目录。先确认内容与设计、展示完整预览，再按固定版本生成和检查。样例数字与占位内容全部用真实材料替换。每次只问一个缺失的关键问题。`;
}
async function copyPrompt(){const content=prompt(active);try{if(!navigator.clipboard)throw Error('unavailable');await navigator.clipboard.writeText(content);$('copy-prompt').textContent='已复制，粘贴给WorkBuddy / Codex';}catch{$('prompt-fallback').hidden=false;$('prompt-text').value=content;$('prompt-text').focus();$('prompt-text').select();}}
for(const b of document.querySelectorAll('[data-section]'))b.addEventListener('click',()=>{state.section=b.dataset.section;state.page=1;state.purpose='';state.style='';state.color='';fillFilters();for(const n of document.querySelectorAll('[data-section]'))n.setAttribute('aria-pressed',String(n===b));render();$('library').scrollIntoView({block:'start'});});
$('search').addEventListener('input',e=>{state.search=e.target.value.trim().toLocaleLowerCase();state.page=1;render();});for(const id of ['provider','industry','sort'])$(id).addEventListener('change',e=>{state[id]=e.target.value;state.page=1;render();});$('reset').addEventListener('click',()=>{for(const id of ['purpose','provider','industry','style','color','availability']){state[id]='';if($(id)) $(id).value='';}state.search='';$('search').value='';state.page=1;render();});$('variant').addEventListener('change',e=>choose(active,e.target.value));$('prev').addEventListener('click',()=>{pageIndex--;showPage();});$('next').addEventListener('click',()=>{pageIndex++;showPage();});$('all-pages-toggle').addEventListener('click',()=>{const hidden=$('all-pages').hidden;$('all-pages').hidden=!hidden;$('all-pages-toggle').textContent=hidden?'收起全部已保存页面':'展开全部已保存页面';if(hidden&&!$('all-pages').children.length)current(active).images.forEach((src,i)=>$('all-pages').append(image(src,current(active).page_labels[i])));});$('copy-prompt').addEventListener('click',copyPrompt);$('close-detail').addEventListener('click',()=>$('detail').close());for(const id of ['help','start-ai','open-about'])$(id).addEventListener('click',()=>$('help-dialog').showModal());$('close-help').addEventListener('click',()=>$('help-dialog').close());$('browse').addEventListener('click',()=>$('library').scrollIntoView({block:'start'}));document.addEventListener('keydown',e=>{if($('detail').open&&!['INPUT','SELECT','TEXTAREA'].includes(document.activeElement.tagName)){if(e.key==='ArrowLeft'){pageIndex--;showPage();}if(e.key==='ArrowRight'){pageIndex++;showPage();}}});if(catalog.tool_package)$('tool-download').href=catalog.tool_package;else $('tool-download').hidden=true;stats();fillFilters();render();renderSources();
