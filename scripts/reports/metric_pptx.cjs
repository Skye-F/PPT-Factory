/* One native PptxGenJS engine. No full-slide rasterization or network assets. */
const fs=require('node:fs');const [library,input,output]=process.argv.slice(2);
const PptxGenJS=require(library),p=JSON.parse(fs.readFileSync(input,'utf8')),a=p.analysis,m=a.metric,c=p.design.colors;
const pptx=new PptxGenJS();pptx.defineLayout({name:'METRIC_WIDE',width:13.333333,height:7.5});pptx.layout='METRIC_WIDE';
pptx.author='PPT-Factory';pptx.subject='Same-source preview; approval pending';pptx.title=a.title;pptx.company=p.design.brand;pptx.lang='zh-CN';
pptx.theme={headFontFace:'Microsoft YaHei',bodyFontFace:'Microsoft YaHei',lang:'zh-CN'};
const col=x=>x.replace('#',''),val=s=>m.kind==='amount'?s.total_amount:s.weighted_percent,unit=m.unit;
const fmt=v=>v===null?'未定义':v,short=(s,n=10)=>s.length>n?s.slice(0,n)+'…':s;
function compact(v){if(v===null)return '未定义';const n=Number(v);return n>=1e12?(n/1e12).toFixed(2)+'万亿':n>=1e8?(n/1e8).toFixed(2)+'亿':n>=1e4?(n/1e4).toFixed(2)+'万':v;}
function text(s,t,x,y,w,h,size=20,color=c.ink,bold=false,extra={}){s.addText(String(t),{x,y,w,h,fontFace:'Microsoft YaHei',fontSize:size,color:col(color),bold,margin:0,breakLine:false,paraSpaceAfterPt:0,valign:'middle',...extra});}
function rect(s,x,y,w,h,fill,line=fill){s.addShape(pptx.ShapeType.rect,{x,y,w,h,fill:{color:col(fill)},line:{color:col(line),width:0}});}
function line(s,x,y,w,color=c.line){s.addShape(pptx.ShapeType.line,{x,y,w,h:0,line:{color:col(color),width:1}});}
function metric(s,label,value,x,y,w=3.5,dark=false){text(s,label,x,y,w,.36,13,dark?c.on_primary_muted:c.muted);text(s,value,x,y+.50,w,.9,String(value).length>18?26:38,dark?c.on_primary:c.ink,true);}
for(let i=0;i<p.slides.length;i++){
 const d=p.slides[i],s=pptx.addSlide(),dark=d.role==='cover'&&p.design.look==='navy';s.background={color:col(dark?c.primary:c.paper)};
 const ink=dark?c.on_primary:c.ink,muted=dark?c.on_primary_muted:c.muted;
 text(s,p.design.brand,.65,.32,8,.28,11,muted);text(s,String(i+1).padStart(2,'0')+' / '+String(p.slides.length).padStart(2,'0'),11.8,.32,.88,.28,11,muted,false,{align:'right'});
 rect(s,.65,7.05,12.03,.012,dark?c.on_primary_muted:c.line);text(s,p.synthetic?'合成样例 · 非业务成绩':'输入数据 · 待业务核实',.65,7.14,5,.2,9,muted);text(s,'同源可编辑预览 · 完整批准待确认',7.4,7.14,5.28,.2,9,muted,false,{align:'right'});
 if(d.role==='cover'){
  rect(s,.65,1.12,.65,.045,c.accent);text(s,'METRIC OBSERVER / '+m.kind.toUpperCase(),.65,1.34,7,.35,13,muted);
  text(s,d.title,.65,2.0,7.2,1.65,d.title.length>25?29:36,ink,true,{valign:'top',breakLine:false});
  text(s,d.body[0]+'\n'+d.body[2]+'\n'+d.body[3],.65,4.05,7.1,1.45,16,muted,false,{breakLine:false,lineSpacingMultiple:1.4});
  rect(s,8.25,1.28,.025,5.25,dark?c.on_primary_muted:c.line);
  text(s,m.kind==='amount'?'合计金额':'分子 / 分母加权比例',8.75,2.0,3.8,.5,15,muted);
  text(s,compact(val(a.summary)),8.75,2.9,3.75,1.0,compact(val(a.summary)).length>10?31:45,ink,true);text(s,unit,8.8,3.98,3.2,.4,20,muted);
  text(s,fmt(val(a.summary))+unit,8.8,4.7,3.7,.55,15,muted);text(s,'完整数值 / 同一输入',8.8,5.45,3.7,.35,11,muted);
 }else{
  text(s,d.title,.65,1.05,12.0,.8,d.title.length>30?25:30,c.ink,true);
  if(d.role==='overview'){
   metric(s,m.kind==='amount'?'合计金额（'+unit+'）':'加权比例（%）',fmt(val(a.summary)),.7,2.35,6.0);
   metric(s,'达标 / 可判定记录',a.summary.met_records+' / '+a.summary.comparable_records,7.6,2.35,4.4);
   line(s,.7,4.0,11.8);text(s,d.body.join('\n'),.7,4.35,11.8,2.0,18,c.muted,false,{valign:'top',lineSpacingMultiple:1.35});
  }else if(d.role==='periods'){
   const ps=a.periods,max=m.kind==='ratio'?100:Math.max(...ps.map(x=>Number(val(x))),1),bw=10.9/ps.length,base=5.9;
   for(let tick=0;tick<=4;tick++)line(s,1.0,base-tick*.73,11.2,c.line);
   ps.forEach((r,j)=>{const v=val(r),x=1.12+j*bw,h=v===null?0:Number(v)/max*2.9;
    if(v!==null)rect(s,x+.12,base-h,bw*.52,Math.max(h,.003),j===ps.length-1?c.accent:c.series[0]);
    text(s,compact(v),x-.08,base-h-.46,bw*.95,.38,ps.length>6?11:16,c.ink,true,{align:'center'});
    text(s,short(r.period,ps.length>6?4:10),x-.08,6.05,bw*.95,.45,ps.length>6?11:15,c.muted,false,{align:'center'});
   });text(s,m.kind==='amount'?'期间金额合计（'+unit+'） · 不与每条预算比较':'期间加权比例（%） · 无分母留空，绝非0%',.7,2.04,11.8,.4,15,c.muted);
  }else if(d.role==='groups'){
   a.groups.forEach((g,j)=>{const y=2.35+j*1.0;rect(s,.7,y+.08,.075,.55,c.series[j]);text(s,g.group,.98,y,3.0,.78,g.group.length>16?14:19,c.ink,true);const label=fmt(val(g))+unit;text(s,label,4.3,y,4.2,.78,label.length>20?16:25,c.ink,true,{align:'right'});text(s,m.kind==='ratio'?'样本 '+g.denominator:g.records+'条记录',9.0,y,3.0,.78,16,c.muted,false,{align:'right'});line(s,.98,y+.86,11.0);});
  }else if(d.role==='targets'){
   const sm=a.summary;metric(s,'达标',sm.met_records+'条',.7,2.35);metric(s,'可判定',sm.comparable_records+'条',4.9,2.35);metric(s,'未定义',sm.undefined_records+'条',9.0,2.35);
   rect(s,.7,4.25,11.85,.035,c.accent);text(s,d.body.join('\n'),.7,4.7,11.85,1.7,19,c.muted,false,{valign:'top',lineSpacingMultiple:1.3});
  }else if(d.role==='records'){
   const widths=m.kind==='amount'?[3,3,3.1,2.9]:[2.2,2.2,2.0,2.0,1.7,1.9];
   const rows=[d.headers.map(t=>({text:t,options:{bold:true,color:col(c.on_primary),fill:col(c.primary)}})),...d.table.map(row=>row.map(t=>({text:t,options:{color:col(c.ink),fill:col(c.paper)}})))];
   s.addTable(rows,{objectName:'metric-evidence',x:.65,y:2.22,w:12.0,h:4.45,colW:widths,rowH:.60,autoPage:false,fontFace:'Microsoft YaHei',fontSize:m.kind==='ratio'?11:13,border:{type:'solid',color:col(c.line),pt:.65},margin:[.05,.08,.05,.08],valign:'middle',paraSpaceAfterPt:0});
  }else if(d.role==='basis'){
   rect(s,.7,2.18,.06,3.95,c.accent);text(s,d.body[0],1.0,2.2,11.4,2.5,21,c.ink,false,{valign:'top',lineSpacingMultiple:1.3});text(s,d.body.slice(1).join('\n'),1.0,5.04,11.4,1.5,15,c.muted,false,{valign:'top',lineSpacingMultiple:1.25});
  }
 }
 s.addNotes(d.notes+'\n本页完整文字：\n'+d.body.join('\n'));
}
pptx.writeFile({fileName:output}).catch(e=>{console.error(e);process.exitCode=1});
