const fs=require('node:fs');
const [library,input,output]=process.argv.slice(2);
(async()=>{
 const PptxGenJS=require(library),scene=JSON.parse(fs.readFileSync(input,'utf8'));
 const deck=new PptxGenJS();deck.defineLayout({name:'MODULAR',width:1280/96,height:720/96});deck.layout='MODULAR';deck.author='PPT-Factory';deck.title=scene.title;
 for(const page of scene.slides){
  const slide=deck.addSlide();slide.background={color:page.background.slice(1)};
  for(const n of page.elements){
   if(n.type==='line'){
    slide.addShape(deck.ShapeType.line,{x:Math.min(n.x1,n.x2)/96,y:Math.min(n.y1,n.y2)/96,w:Math.abs(n.x2-n.x1)/96,h:Math.abs(n.y2-n.y1)/96,flipH:n.x2<n.x1,flipV:n.y2<n.y1,objectName:n.id,line:{color:n.color.slice(1),width:1.5,...(n.arrow?{endArrowType:'triangle'}:{})}});continue;
   }
   const box={x:n.x/96,y:n.y/96,w:n.w/96,h:n.h/96,objectName:n.id};
   if(n.type==='text')slide.addText(n.value,{...box,fontFace:n.fontFace,fontSize:n.fontSize,color:n.color.slice(1),bold:n.bold,align:n.align,margin:0,valign:'top',breakLine:false});
   else if(n.type==='shape'){
    if(!['rect','roundRect','ellipse'].includes(n.shape))throw new Error('Unsupported shape');
    slide.addShape(deck.ShapeType[n.shape],{...box,...(n.shape==='roundRect'?{rectRadius:n.radius_px/96}:{}),fill:{color:n.fill.slice(1)},line:{color:n.stroke.slice(1),width:.75}});
   }else throw new Error('Unsupported native node '+n.type);
  }
  slide.addNotes(page.notes+'\n来源：'+page.sources.join('; ')+'\n语义数据：'+JSON.stringify(page.semantic_data)+'\n边：'+JSON.stringify(page.edges)+'\n限制：可编辑线条不自动吸附/重排。');
 }
 await deck.writeFile({fileName:output});
 console.log(JSON.stringify({stage:'modular_native',status:'built_not_host_verified',slides:scene.slides.length}));
})().catch(e=>{console.error(JSON.stringify({stage:'modular_native',status:'failed',error:e.message}));process.exit(1)});
