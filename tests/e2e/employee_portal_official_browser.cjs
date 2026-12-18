const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

async function main() {
  const [playwright, edge, home, evidence, release] = process.argv.slice(2);
  const expectedOriginals = release === 'v4.4' ? 12 : 0;
  const expectedPpt = release === 'v4.4' ? 38 : 32;
  const {chromium} = require(playwright);
  const browser = await chromium.launch({executablePath: edge, headless:true});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    const errors = [], externalRequests = [];
    await page.route('https://**', async route => {
      externalRequests.push(route.request().url());
      await route.abort();
    });
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(pathToFileURL(home).href);
    const catalog = await page.evaluate(() => window.EMPLOYEE_CATALOG);
    const official = catalog.assets.filter(asset => asset.official_url);
    assert.equal(catalog.assets.length,92+expectedPpt+4);
    assert.equal(official.length,expectedPpt+4);
    const originals = official.filter(asset => asset.preview_origin === 'original');
    assert.equal(originals.length,expectedOriginals);
    if (expectedOriginals) {
      const originalPpt = originals.filter(asset => asset.kind === 'official_ppt');
      assert.equal(originalPpt.length,8);
      assert.ok(originalPpt.some(asset => asset.id === 'official-gh-velis' && asset.license === 'CC0-1.0'));
      assert.equal(originals.filter(asset => asset.kind === 'official_html').length,4);
      assert.ok(originals.every(asset => asset.variants[0].images.every(name => name.startsWith('official-previews/'))));
      assert.equal(catalog.assets.find(asset => asset.id === 'official-sg-business').sample_attribution,'本地同类示例');
    }
    for (const asset of official) {
      assert.match(asset.official_url,/^https:/);
      assert.equal(asset.variants[0].file,null);
      assert.ok(asset.sample_attribution);
      assert.equal(asset.variants[0].images.length,3);
      for (const image of asset.variants[0].images) assert.ok(fs.existsSync(path.resolve(path.dirname(home),image)));
    }
    await page.locator('[data-section=pptx]').click();
    await page.locator('#show-official').click();
    assert.match(await page.locator('#count').innerText(),new RegExp('^'+expectedPpt));
    if (expectedOriginals) {
      await page.locator('#show-original').click();
      assert.match(await page.locator('#count').innerText(),/^8/);
      const velis = page.locator('[data-asset-id=official-gh-velis]');
      await velis.locator('.official-thumbs button').nth(1).click();
      await velis.locator('.official-hero img').evaluate(img => img.decode());
      assert.match(await velis.locator('.official-caption').innerText(),/官方示例第 6 页/);
      await velis.screenshot({path:path.join(evidence,'velis-original.png')});
      await page.locator('#show-official').click();
    }
    await page.locator('#search').fill('Emilia');
    const emilia = page.locator('[data-asset-id=official-sc-emilia]');
    const hero = emilia.locator('.official-hero img');
    const first = await hero.getAttribute('src');
    const second = emilia.locator('.official-thumbs button').nth(1);
    await second.click();
    assert.notEqual(await hero.getAttribute('src'),first);
    assert.equal(await second.getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('#detail').isVisible(),false);
    assert.equal(await emilia.getByRole('link',{name:/官网预览/}).getAttribute('href'),'https://www.slidescarnival.com/template/emilia-free-presentation-template/1577');
    await hero.evaluate(img => img.decode());
    await emilia.screenshot({path:path.join(evidence,'official-card.png')});
    await emilia.getByRole('button',{name:'选为参考'}).click();
    assert.match(await page.locator('#page-caption').innerText(),/2 \/ 3/);
    assert.equal(await page.locator('#download').isVisible(),false);
    await page.evaluate(() => Object.defineProperty(navigator,'clipboard',{value:undefined,configurable:true}));
    await page.locator('#copy-prompt').click();
    assert.match(await page.locator('#prompt-text').inputValue(),/emilia-free-presentation-template/);
    await page.locator('#close-detail').click();
    await page.locator('#search').fill('');
    await page.locator('[data-section=html]').click();
    assert.match(await page.locator('#count').innerText(),/^4/);
    assert.equal(await page.locator('.official-card').count(),4);
    assert.match(await page.locator('#grid').innerText(),/Beautiful HTML|HTML5 UP/);
    if (expectedOriginals) {
      await page.locator('#show-original').click();
      assert.match(await page.locator('#count').innerText(),/^4/);
      const stellar = page.locator('[data-asset-id=official-html5up-landing]');
      await stellar.locator('.official-thumbs button').nth(2).click();
      await stellar.locator('.official-hero img').evaluate(img => img.decode());
      assert.match(await stellar.locator('.official-caption').innerText(),/统计区/);
      assert.match(await stellar.getByRole('link',{name:/官网预览/}).getAttribute('href'),/html5up.net\/stellar$/);
      await stellar.screenshot({path:path.join(evidence,'stellar-original.png')});
    }
    await page.screenshot({path:path.join(evidence,'official-html.png')});
    await page.locator('#show-local').click();
    assert.match(await page.locator('#count').innerText(),/^17/);
    assert.equal(await page.locator('.official-card').count(),0);
    await page.locator('[data-section=pptx]').click();
    await page.locator('#search').fill('轨道');
    await page.locator('[data-asset-id=orbit-project] h3 button').click();
    const downloading = page.waitForEvent('download');
    await page.locator('#download').click();
    const download = await downloading;
    await download.saveAs(path.join(evidence,'local-template.pptx'));
    const hash = require('node:crypto').createHash('sha256').update(fs.readFileSync(path.join(evidence,'local-template.pptx'))).digest('hex');
    assert.equal(hash,catalog.assets.find(asset => asset.id === 'orbit-project').variants[0].source_sha256);
    await page.locator('#close-detail').click();
    await page.setViewportSize({width:390,height:844});
    await page.locator('#search').fill('Emilia');
    await page.locator('#show-official').click();
    await emilia.scrollIntoViewIfNeeded();
    await emilia.screenshot({path:path.join(evidence,'official-mobile.png')});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors,[]);
    assert.deepEqual(externalRequests,[]);
    fs.writeFileSync(path.join(evidence,'browser.json'),JSON.stringify({status:'passed',officialPpt:expectedPpt,officialHtml:4,originals:originals.length,externalRequests,errors},null,2));
  } finally {
    await browser.close();
  }
}

main().catch(error => {console.error(error);process.exitCode=1;});
