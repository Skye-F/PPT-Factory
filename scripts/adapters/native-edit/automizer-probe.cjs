const path = require('node:path');
const [library, source, output] = process.argv.slice(2);
(async () => {
  const {default: Automizer, modify} = require(library);
  const deck = new Automizer({templateDir: path.dirname(source), outputDir: path.dirname(output), removeExistingSlides: true});
  deck.loadRoot(path.basename(source)).load(path.basename(source), 'source');
  deck.addSlide('source', 1);
  deck.addSlide('source', 2, slide => slide.modifyElement('Body 2', [modify.setText('Updated public month')]));
  deck.addSlide('source', 3);
  await deck.write(path.basename(output));
})();
