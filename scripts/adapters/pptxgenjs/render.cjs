const fs = require('node:fs');
const [library, sceneFile, output] = process.argv.slice(2);

(async () => {
  const PptxGenJS = require(library);
  const scene = JSON.parse(fs.readFileSync(sceneFile,'utf8'));
  const deck = new PptxGenJS();
  deck.defineLayout({name:'FACTORY',width:scene.width,height:scene.height});
  deck.layout = 'FACTORY'; deck.author='PPT-Factory'; deck.title=scene.title;
  for (const page of scene.slides) {
    const slide = deck.addSlide(); slide.background={color:page.background};
    for (const node of page.elements) {
      const style=node.style;
      const common={x:node.x,y:node.y,w:node.w,h:node.h,objectName:`${page.id}:${node.id}`};
      if (node.type==='text') {
        slide.addText(node.value,{...common,fontFace:style.fontFace,fontSize:style.fontSize,color:style.color,
          bold:style.bold || false,align:style.align || 'left',margin:0,breakLine:false,valign:'top',
          ...(style.fill ? {fill:{color:style.fill}} : {})});
      } else if(node.type==='shape') {
        slide.addShape(deck.ShapeType[node.shape],{...common,fill:{color:style.fill || page.background},
          line:{color:style.lineColor || style.fill || page.background,width:style.lineWidth ?? 0}});
      } else if(node.type==='table') {
        slide.addTable(node.value,{...common,fontFace:style.fontFace,fontSize:style.fontSize,color:style.color,
          border:{type:'solid',color:style.lineColor || 'CBD5E1',pt:1},margin:8,autoPage:false,
          fill:style.fill || page.background});
      } else if(node.type==='chart') {
        slide.addChart(deck.ChartType.bar,[{name:'数据',labels:node.value.labels,values:node.value.values}],{
          ...common,showLegend:false,showValue:true,showTitle:false,showBorder:false,
          catAxisLabelFontFace:style.fontFace,catAxisLabelFontSize:style.fontSize,
          valAxisLabelFontFace:style.fontFace,valAxisLabelFontSize:style.fontSize,
          catAxisLabelColor:style.color,valAxisLabelColor:style.color,
          chartColors:[style.fill || style.color],catAxisTitleColor:style.color,
          showCatName:false,showSerName:false,valAxisMinVal:0,
          chartArea:{fill:{color:page.background}},plotArea:{fill:{color:page.background}}
        });
      } else { throw new Error('Unsupported native node type: '+node.type); }
    }
    slide.addNotes(page.notes + (page.sources.length ? '\n来源：\n'+page.sources.join('\n') : ''));
  }
  await deck.writeFile({fileName:output});
  console.log(JSON.stringify({stage:'native_render',status:'passed',slides:scene.slides.length,output}));
})().catch(error=>{console.error(JSON.stringify({stage:'native_render',status:'failed',error:error.message}));process.exit(1);});
