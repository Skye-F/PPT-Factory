(() => {
  'use strict';
  const data = window.CATALOG;
  const $ = id => document.getElementById(id);
  const kinds = {style:'设计风格',method:'表达方法',brand:'品牌示例',layout_set:'版式集合',layout:'页面版式',deck:'整稿模板',chart:'图表',table:'表格',icon_collection:'图标集合',sound_collection:'音效集合',icon:'图标',sound:'音效',enterprise_template:'企业模板'};
  const key = 'ppt-factory.catalog.favorites.v1';
  const known = new Map(data.resources.map(item => [item.id,item]));
  let favorites = new Set(), current = null, origin = null, offset = 0, page = 0, view = 'recommend';
  const PAGE_SIZE = 24;
  function message(text) { $('feedback').textContent = text; $('feedback').hidden = !text; }
  try {
    const saved = JSON.parse(localStorage.getItem(key) || '[]');
    if (!Array.isArray(saved) || saved.some(id => typeof id !== 'string')) throw new Error('Invalid favorites');
    favorites = new Set(saved.filter(id => known.has(id)));
    const stale = saved.filter(id => !known.has(id));
    if (stale.length) message(`有 ${stale.length} 个旧收藏编号已无法匹配：${stale.join('、')}。有效收藏仍保留，可重新选择。`);
  } catch { message('无法读取原有收藏。本次仍可浏览和收藏；其他浏览器数据未改动。'); }
  const filters = ['search','kind','format','language'];
  for (const [kind,label] of Object.entries(kinds)) {
    const option = document.createElement('option'); option.value = kind;
    option.textContent = `${label} (${data.summary.by_kind[kind] || 0})`; $('kind').append(option);
  }
  try {
    const params = new URLSearchParams(location.hash.slice(1));
    for (const id of filters) if (params.has(id)) $(id).value = params.get(id);
    if (['all','favorites'].includes(params.get('view'))) view = params.get('view');
  } catch { /* A malformed hash only resets the view. */ }
  function rememberView() {
    const params = new URLSearchParams();
    for (const id of filters) if ($(id).value) params.set(id,$(id).value);
    params.set('view',view);
    try { history.replaceState(null,'','#'+params.toString()); } catch { /* Browsing also works without URL persistence. */ }
  }
  function filtered() {
    const query = $('search').value.trim().toLocaleLowerCase();
    return data.resources.filter(item => (!query || `${item.name} ${item.id} ${item.source.skill} ${kinds[item.kind] || item.kind}`.toLocaleLowerCase().includes(query))
      && (!$('kind').value || item.kind === $('kind').value)
      && (!$('format').value || item.formats.includes($('format').value))
      && (!$('language').value || ($('language').value === 'unknown' ? !item.languages.length : item.languages.includes($('language').value)))
      && (view !== 'favorites' || favorites.has(item.id)));
  }
  function text(tag,value,className) {
    const node = document.createElement(tag); node.textContent = value;
    if (className) node.className = className; return node;
  }
  function preview(item) {
    const box = document.createElement('div'); box.className = 'preview';
    if (item.preview) {
      const img = document.createElement('img'); img.src = item.preview; img.alt = `${item.name} 的源版式预览`; img.loading = 'lazy';
      img.addEventListener('error',() => { img.remove(); box.replaceChildren(text('div','预览不可用，请查看来源','placeholder')); },{once:true});
      box.append(img);
    } else if (item.palette?.length) {
      const palette = document.createElement('div'); palette.className = 'palette'; palette.setAttribute('aria-label','资源配色示意');
      for (const color of item.palette) { const swatch = document.createElement('span'); swatch.style.backgroundColor = color; palette.append(swatch); }
      box.append(palette);
    } else { box.append(text('div','设计资源\n可查看来源与说明','placeholder')); }
    box.append(text('span',item.preview_label,'preview-label')); return box;
  }
  function render() {
    const matches = filtered();
    page = Math.min(page,Math.max(0,Math.ceil(matches.length / PAGE_SIZE)-1));
    if (offset >= matches.length) offset = 0;
    const visible = view === 'recommend' ? matches.slice(offset,offset+6) : matches.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE);
    $('resources').replaceChildren();
    for (const item of visible) {
      const card = document.createElement('article'); card.className = 'card'; card.dataset.resourceId = item.id;
      card.append(preview(item));
      const body = document.createElement('div'); body.className = 'card-body';
      const meta = document.createElement('div'); meta.className = 'meta-line';
      meta.append(text('span',kinds[item.kind] || item.kind,'tag'),text('span',item.source.skill));
      body.append(meta,text('h3',item.name));
      const actions = document.createElement('div'); actions.className = 'card-actions';
      actions.append(text('span',item.availability === 'local' ? '已收录 · 制作待验证' : '资源缺失','status'));
      const button = text('button','查看详情'); button.setAttribute('aria-label',`查看 ${item.name} 详情`);
      button.addEventListener('click',() => openDetail(item,button)); actions.append(button); body.append(actions); card.append(body); $('resources').append(card);
    }
    $('empty').hidden = matches.length > 0;
    $('view-title').textContent = {recommend:'先看看这些方向',all:'完整资源目录',favorites:'收藏的设计资源'}[view];
    $('count').textContent = `匹配 ${matches.length} 项 / 全库 ${data.resources.length} 项 · 当前显示 ${visible.length} 项`;
    $('favorite-count').textContent = favorites.size;
    for (const [id,name] of [['recommend','recommend'],['all','all'],['favorites','favorites']]) $(id).setAttribute('aria-pressed',String(view === name));
    $('batch').hidden = view !== 'recommend'; $('batch').disabled = matches.length <= 6;
    $('pagination').hidden = view === 'recommend' || matches.length <= PAGE_SIZE;
    $('previous').disabled = page === 0; $('next').disabled = (page+1)*PAGE_SIZE >= matches.length;
    $('page-count').textContent = `第 ${page+1} / ${Math.max(1,Math.ceil(matches.length/PAGE_SIZE))} 页`;
    $('inventory').textContent = `本地目录 ${data.resources.length} 项 · 图标与音效按集合计数 · 外部主题不计入`;
    rememberView();
  }
  function openDetail(item,button) {
    current = item; origin = button; $('detail-feedback').textContent = '';
    $('detail-title').textContent = item.name; $('detail-preview').replaceChildren(preview(item));
    $('detail-state').textContent = item.availability === 'local' ? '已登记，未验证制作 · 语言未验证 · 选中后仍需制作内容样张与检查' : '资源缺失，无法选择；请检查来源并重新构建目录';
    $('detail-meta').replaceChildren();
    const fields = [['类别',kinds[item.kind] || item.kind],['来源',item.source.repo],['版本',item.source.commit],['许可',item.license],['引擎候选',item.engines.join(' / ')],['文件指纹',item.fingerprint || '不可用']];
    if (item.metadata?.count !== undefined) fields.push(['集合文件数',String(item.metadata.count)]);
    for (const [label,value] of fields) {
      const description = text('dd',value);
      if (label === '来源' && /^[\w.-]+\/[\w.-]+$/.test(value)) {
        const link = text('a',value); link.href = 'https://github.com/'+value; link.target = '_blank'; link.rel = 'noopener noreferrer'; description.replaceChildren(link);
      }
      $('detail-meta').append(text('dt',label),description);
    }
    $('detail-id').value = item.id; $('export').disabled = item.availability !== 'local';
    updateSave(); $('detail').showModal(); $('close').focus();
  }
  function updateSave() { $('save').textContent = favorites.has(current.id) ? '取消收藏' : '收藏'; $('save').setAttribute('aria-pressed',String(favorites.has(current.id))); }
  $('save').addEventListener('click',() => {
    if (favorites.has(current.id)) favorites.delete(current.id); else favorites.add(current.id);
    try { localStorage.setItem(key,JSON.stringify([...favorites])); $('detail-feedback').textContent = '收藏已保存在当前浏览器。'; }
    catch { $('detail-feedback').textContent = '本次会话收藏已更新，但浏览器不允许保存；关闭后可能丢失。'; }
    updateSave(); render();
  });
  $('export').addEventListener('click',() => {
    if (!current || current.availability !== 'local') return;
    const payload = {schema_version:1,resource_id:current.id,fingerprint:current.fingerprint};
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));
    const link = document.createElement('a'); link.href = url; link.download = 'ppt-factory-selection.json'; document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url),1000);
    $('detail-feedback').textContent = '已发起选择文件下载。请交给 AI 校验并保存到任务；尚未写入任务或确认设计。';
  });
  $('close').addEventListener('click',() => $('detail').close());
  $('detail').addEventListener('close',() => {
    const replacement = [...document.querySelectorAll('.card')].find(card => card.dataset.resourceId === current?.id)?.querySelector('button');
    if (origin?.isConnected) origin.focus(); else if (replacement) replacement.focus(); else $('resources').focus();
  });
  function reset() { for (const id of filters) $(id).value = ''; view = 'all'; page = 0; offset = 0; render(); }
  for (const id of filters) $(id).addEventListener(id === 'search' ? 'input' : 'change',() => { page=0; offset=0; render(); });
  for (const name of ['recommend','all','favorites']) $(name).addEventListener('click',() => { view=name; page=0; offset=0; render(); });
  $('batch').addEventListener('click',() => { const total=filtered().length; offset=offset+6>=total ? 0 : offset+6; render(); });
  $('previous').addEventListener('click',() => {page--;render();$('resources').focus();});
  $('next').addEventListener('click',() => {page++;render();$('resources').focus();});
  $('reset').addEventListener('click',reset); $('empty-reset').addEventListener('click',reset);
  if (data.slidev_themes) {
    const trigger = text('button','本地网页主题'); trigger.id = 'slidev-themes';
    const panel = document.createElement('dialog'); panel.id = 'slidev-panel';
    panel.append(text('h2','Slidev 网页主题'),text('p','以下主题已接入；导出仍需逐页核对原生对象与栅格化。其他主题可在官方画廊发现，尚未适配。'));
    for (const theme of data.slidev_themes.themes) {
      const button = text('button',`${theme.name} · ${theme.version} · ${theme.license}`);
      button.dataset.themeId = theme.id;
      button.addEventListener('click',() => {
        const payload = {theme:theme.id, version:theme.version, confirmed:false};
        const url = URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));
        const link=document.createElement('a');link.href=url;link.download='ppt-factory-theme.json';link.click();
        setTimeout(()=>URL.revokeObjectURL(url),1000);
        message(`已选择 ${theme.name}；将选择交给 AI，内容与设计确认后再生成。`); panel.close();
      });
      panel.append(button);
    }
    const close=text('button','关闭主题列表');close.addEventListener('click',()=>panel.close());panel.append(close);
    document.body.append(panel);document.querySelector('header').append(trigger);
    trigger.addEventListener('click',()=>panel.showModal());
    panel.addEventListener('close',()=>trigger.focus());
    const note=$('external').querySelector('small');if(note)note.textContent='其他主题 · 外部目录';
  }
  render();
})();
