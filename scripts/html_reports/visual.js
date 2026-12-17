/* Source-bound visual exhibits. No inferred records, causes or historical baselines. */
function summaryBars(rows,compact=false){
 const periods=S.periods.filter(p=>rows.some(r=>r.period===p)),values=periods.map(p=>rows.filter(r=>r.period===p).reduce((a,r)=>a+r.value,0)),max=Math.max(...values,1);
 if(!rows.length)return '<p class="caption">当前没有记录</p>';
 return `<div class="summary-bars ${compact?'compact':''}" aria-label="当前筛选的期间合计">${periods.map((p,i)=>`<div class="summary-column"><strong>${kpi(values[i])}</strong><div class="summary-track"><span style="height:${values[i]/max*100}%"></span></div><small title="${esc(p)}">${esc(p)}</small></div>`).join('')}</div>`;
}
function ringExhibit(rows,threshold=D.target,mode='groups'){
 const total=rows.reduce((a,r)=>a+r.value,0),met=rows.filter(r=>r.value>=threshold).length;
 const groups=S.groups.filter(g=>rows.some(r=>r.group===g));
 let offset=0;
 const segments=(mode==='groups'?groups.map(g=>({name:g,value:rows.filter(r=>r.group===g).reduce((a,r)=>a+r.value,0),color:palette[S.groups.indexOf(g)]})):[]);
 const arcs=segments.map(s=>{const share=total?s.value/total:0,start=offset;offset+=share;return `<circle cx="100" cy="100" r="76" pathLength="100" fill="none" stroke="${s.color}" stroke-width="22" stroke-dasharray="${share*100} ${100-share*100}" stroke-dashoffset="${-start*100}" transform="rotate(-90 100 100)"/>`;}).join('');
 return `<div class="ring-exhibit"><div class="ring-graphic"><svg viewBox="0 0 200 200" role="img" aria-label="${mode==='groups'?'分区贡献：'+groups.map(g=>g+' '+rows.filter(r=>r.group===g).reduce((a,r)=>a+r.value,0)+D.unit).join('，'):met+' / '+rows.length+'条达标'}"><circle cx="100" cy="100" r="76" fill="none" stroke="currentColor" opacity=".10" stroke-width="22"/>${mode==='groups'?arcs:`<circle cx="100" cy="100" r="76" pathLength="100" fill="none" stroke="#6aa68c" stroke-width="22" stroke-dasharray="${rows.length?met/rows.length*100:0} 100" transform="rotate(-90 100 100)"/>`}</svg><div class="ring-center"><strong>${mode==='groups'?kpi(total):pct(met,rows.length)}</strong><span>${mode==='groups'?'当前合计 / '+esc(D.unit):met+' / '+rows.length+' 条达标'}</span></div></div>${mode==='groups'?`<div class="ring-legend">${segments.map(s=>`<div><i style="background:${s.color}"></i><span>${esc(s.name)}</span><strong title="${nf(s.value)}">${kpi(s.value)}</strong><small>${pct(s.value,total)}</small></div>`).join('')}</div>`:''}</div>`;
}
function matrixExhibit(rows,threshold=D.target){
 const groups=S.groups.filter(g=>rows.some(r=>r.group===g));
 if(!rows.length)return '<p class="empty">当前没有记录；恢复筛选可继续查看。</p>';
 const periods=S.periods.filter(p=>rows.some(r=>r.period===p));
 return `<div class="matrix-scroll"><table class="target-matrix" style="min-width:${Math.max(310,110+periods.length*90)}px"><thead><tr><th>分区 / 期间</th>${periods.map(p=>`<th>${esc(p)}</th>`).join('')}</tr></thead><tbody>${groups.map(g=>`<tr><th scope="row">${esc(g)}</th>${periods.map(p=>{const r=rows.find(r=>r.period===p&&r.group===g);if(!r)return '<td class="missing"><span>—</span><small>未提供</small></td>';const met=r.value>=threshold;return `<td class="${met?'matrix-met':'matrix-low'}"><span title="${nf(r.value)}">${kpi(r.value)}</span><small>${met?'✓ 达标':'低于阈值'}</small></td>`;}).join('')}</tr>`).join('')}</tbody></table></div><p class="exhibit-note">完成量大数以万/亿简写，完整数值见明细；文字与色阶共同标识状态，缺失组合保持空缺。</p>`;
}
function refreshVisualLayers(rows,threshold){
 const contribution=document.getElementById('contribution');if(!contribution)return;
 contribution.innerHTML=ringExhibit(rows,threshold);
 document.getElementById('matrix').innerHTML=matrixExhibit(rows,threshold);
 document.getElementById('achievement').innerHTML=ringExhibit(rows,threshold,'met');
 document.getElementById('mini-periods').innerHTML=summaryBars(rows,true);
 document.getElementById('current-records').textContent=rows.length+'条筛选记录';
}
function mountVisualLayers(){
 if(KIND==='analysis'){
  const title=document.querySelector('.analysis-title');
  title.insertAdjacentHTML('beforeend',`<div class="brief-art"><div><span class="mini-label">PERIOD TOTALS / 期间合计</span><div id="mini-periods">${summaryBars(D.rows,true)}</div></div><div class="brief-stamp"><strong>01—${String(S.periods.length).padStart(2,'0')}</strong><span>输入期间<br>原始口径保留</span></div></div>`);
  const insights=document.querySelector('.insights');
  insights.insertAdjacentHTML('afterbegin','<div class="insight-kicker">AT A GLANCE / 当前筛选</div><div id="achievement"></div>');
  document.querySelector('.analysis-grid').insertAdjacentHTML('afterend',`<div class="exhibit-grid"><section class="visual-exhibit"><div class="exhibit-heading"><span>02 / CONTRIBUTION</span><h2>完成量来自哪里</h2><p>分区结构，按当前筛选记录求和。</p></div><div id="contribution"></div></section><section class="visual-exhibit"><div class="exhibit-heading"><span>03 / TARGET MAP</span><h2>目标，逐条对照</h2><p id="current-records"></p></div><div id="matrix"></div></section></div>`);
  refreshVisualLayers(D.rows,D.target);
 }else if(KIND==='report'){
  document.querySelector('.report-hero').classList.add('rich-report-hero');
  document.querySelector('.report-hero>div:last-child').insertAdjacentHTML('beforeend',`<div class="report-microchart">${summaryBars(D.rows,true)}</div><div class="spread-label">THE OPERATIONS OBSERVER <span>01 / DATA EDITION</span></div>`);
  document.querySelector('.report-hero').insertAdjacentHTML('afterend',`<section class="report-ribbon" aria-label="报告导读"><div><span>01 / CHANGE</span><b>${S.change_percent===null?'首末期对照':nf(S.change_percent)+'%'}</b><small>首末期合计变化，不说明原因</small></div><div><span>02 / COMPOSITION</span><b>${S.groups.length} 个分区</b><small>完整记录 ${S.records} 条</small></div><div><span>03 / TARGET</span><b>${S.met} / ${S.records}</b><small>达到每条 ${nf(D.target)}${esc(D.unit)}目标</small></div><a href="#evidence">查看数据证据 <span aria-hidden="true">↘</span></a></section>`);
  document.querySelector('#regions .region-spread').insertAdjacentHTML('beforebegin',`<div class="report-donut">${ringExhibit(D.rows)}</div>`);
  document.querySelector('#regions').insertAdjacentHTML('beforeend',`<div class="report-matrix"><h3>把目标放回每个期间、每个分区</h3>${matrixExhibit(D.rows)}</div>`);
  document.querySelector('#trend blockquote').insertAdjacentHTML('beforeend','<cite>READ THE CHANGE. KEEP THE CONTEXT.</cite>');
 }else{
  const slides=[...document.querySelectorAll('.slide')];
  const cover=document.querySelector('.cover-art');
  cover.insertAdjacentHTML('beforeend',`<div class="cover-periods">${summaryBars(D.rows,true)}</div>`);
  cover.insertAdjacentHTML('afterbegin','<span class="art-caption">OPERATIONS ATLAS / 数据观察</span>');
  slides[1].classList.add('split-chart-slide');
  slides[1].insertAdjacentHTML('beforeend',`<div class="slide-margin-stat"><span>首末期合计变化</span><strong>${S.change_percent===null?'—':nf(S.change_percent)+'%'}</strong><p>${esc(S.periods[0])} → ${esc(S.periods.at(-1))}<br>数量变化不等于原因</p><div class="mini-rule"></div><small>01 / CHANGE IN FOCUS</small></div>`);
  slides[2].classList.add('composition-slide');
  slides[2].querySelectorAll(':scope > .caption').forEach(p=>p.remove());
  slides[2].querySelector('.region-stage').innerHTML=ringExhibit(D.rows);
  slides[2].querySelector('.region-stage').insertAdjacentHTML('beforeend',`<div class="composition-copy"><span>SHARE OF TOTAL</span><h3>每一份贡献，<br>都回到完整数据。</h3><p>份额描述结构。<br>比较效率，仍需投入和覆盖范围。</p></div>`);
  slides[3].classList.add('bullet-slide');
  slides[3].querySelector('.target-grid').innerHTML=D.rows.slice(0,6).map(r=>`<div class="bullet-row"><span>${esc(r.period)} · ${esc(r.group)}</span><div class="bullet-track"><i style="width:${r.value/Math.max(D.target,...D.rows.map(x=>x.value),1)*100}%;background:${palette[S.groups.indexOf(r.group)]}"></i><b style="left:${D.target/Math.max(D.target,...D.rows.map(x=>x.value),1)*100}%" title="每条目标"></b></div><strong>${nf(r.value)}</strong><small>${r.value>=D.target?'✓ 达标':'未达标'}</small></div>`).join('');
  slides[5].classList.add('findings-slide');
  slides[6].insertAdjacentHTML('beforeend','<div class="closing-path"><div><b>01</b><span>核对口径</span></div><i>→</i><div><b>02</b><span>补齐证据</span></div><i>→</i><div><b>03</b><span>确认行动</span></div></div>');
 }
}
