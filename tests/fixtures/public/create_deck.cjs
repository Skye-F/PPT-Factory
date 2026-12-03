const fs = require('node:fs');
const path = require('node:path');

async function main() {
  const args = process.argv.slice(2);
  const outputIndex = args.indexOf('--output');
  const packageIndex = args.indexOf('--pptxgenjs');
  if (outputIndex < 0 || !args[outputIndex + 1]) {
    throw new Error('Provide --output followed by the destination PPTX path');
  }
  const PptxGenJS = packageIndex >= 0 ? require(args[packageIndex + 1]) : require('pptxgenjs');
  const content = JSON.parse(fs.readFileSync(path.join(__dirname, 'deck.json'), 'utf8'));
  const output = path.resolve(args[outputIndex + 1]);
  fs.mkdirSync(path.dirname(output), {recursive: true});
  const deck = new PptxGenJS();
  deck.layout = 'LAYOUT_WIDE';
  deck.author = 'PPT-Factory';
  deck.subject = 'Public end-to-end fixture';
  deck.title = content.title;
  for (const [index, item] of content.slides.entries()) {
    const slide = deck.addSlide();
    slide.background = {color: 'F8FAFC'};
    slide.addText(content.brand, {x: 0.6, y: 0.3, w: 3, h: 0.3, fontFace: 'Arial', fontSize: 11, color: '475569'});
    slide.addText(item.title, {x: 0.6, y: 1, w: 12, h: 0.8, fontFace: 'Microsoft YaHei', fontSize: 30, color: '0F172A'});
    slide.addText(item.body, {x: 0.6, y: 2, w: 12, h: 0.7, fontFace: 'Microsoft YaHei', fontSize: 19, color: '334155'});
    slide.addShape(deck.ShapeType.rect, {x: 0.6, y: 6.6, w: 10.5, h: 0.06, line: {color: '0F766E'}, fill: {color: '0F766E'}});
    slide.addText(String(index + 1), {x: 11.8, y: 6.4, w: 0.8, h: 0.4, fontSize: 12});
    if (item.table) {
      slide.addTable(item.table, {x: 0.6, y: 3.1, w: 3.8, h: 1.4, fontFace: 'Microsoft YaHei', fontSize: 16, border: {type: 'solid', color: 'CBD5E1', pt: 1}});
      slide.addChart(deck.ChartType.bar, [{name: '数量', labels: item.chart.labels, values: item.chart.values}], {
        x: 5.2, y: 3, w: 6.7, h: 2.7, showLegend: false,
        catAxisLabelFontFace: 'Microsoft YaHei', valAxisMinVal: 0,
      });
    }
    slide.addNotes(item.notes);
  }
  await deck.writeFile({fileName: output});
  process.stdout.write(JSON.stringify({stage: 'generate_fixture', status: 'passed', slides: 3, output}) + '\n');
}

main().catch(error => {
  console.error(JSON.stringify({stage: 'generate_fixture', status: 'failed', error: error.message}));
  process.exitCode = 1;
});
