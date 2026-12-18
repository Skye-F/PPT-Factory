const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

async function main() {
  const [playwright, edge, home, evidence] = process.argv.slice(2);
  const {chromium} = require(playwright);
  const browser = await chromium.launch({executablePath:edge,headless:true});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true,reducedMotion:'reduce'});
    const errors = [];
    const requests = [];
    page.on('pageerror',error=>errors.push(error.message));
    page.on('request',request=>{if (/^https?:/.test(request.url())) requests.push(request.url());});
    await page.goto(pathToFileURL(home).href);
    const data = await page.evaluate(()=>window.EMPLOYEE_CATALOG);
    const nav = page.getByRole('navigation',{name:'模板导航'});
    const all = nav.getByRole('button',{name:'全部模板'});
    const mine = nav.getByRole('button',{name:'我的模板'});
    const external = nav.getByRole('link',{name:'外部模板'});
    const popup = page.locator('#browse-facet');
    const options = page.locator('#facet-values');
    const search = page.getByRole('searchbox',{name:'搜索资源'});
    const ppt = page.locator('[data-section=pptx]');
    const html = page.locator('[data-section=html]');
    const card = id=>page.locator(`[data-asset-id="${id}"]`);
    async function showFacet(name) {
      if (!await popup.isVisible()) await all.click();
      await popup.getByRole('button',{name,exact:true}).click();
    }
    async function chooseFacet(group,value) {
      await showFacet(group);
      await options.getByRole('button',{name:value,exact:true}).click();
      assert.equal(await popup.isVisible(),false);
    }

    await ppt.click();
    assert.equal(await nav.locator('button,a').count(),3);
    assert.equal(await page.locator('#gallery-filters,.source-toggle,.result-bar').count(),0);
    assert.equal(await popup.isVisible(),false);
    assert.deepEqual(await popup.locator('[data-facet]').allTextContents(),['提供方 ›','风格 ›','颜色 ›']);
    await all.focus();
    await page.keyboard.press('Enter');
    assert.equal(await all.getAttribute('aria-expanded'),'true');
    await page.keyboard.press('Escape');
    assert.equal(await all.getAttribute('aria-expanded'),'false');
    assert.ok(await all.evaluate(button=>button===document.activeElement));
    await chooseFacet('提供方','Slidesgo');
    await search.fill('时间轴');
    assert.equal(await page.locator('.card').count(),1);
    const timeline = card('official-sg-timeline');
    assert.ok(await timeline.isVisible());
    assert.equal(await timeline.getByRole('link',{name:/官网预览/}).getAttribute('href'),'https://slidesgo.com/theme/project-plan-timeline');
    const cover = timeline.locator('.official-hero img');
    const before = await cover.getAttribute('src');
    await timeline.locator('.official-thumbs button').nth(1).click();
    assert.notEqual(await cover.getAttribute('src'),before);
    await timeline.getByRole('button',{name:'使用步骤'}).click();
    assert.match(await page.locator('#handoff-steps').innerText(),/PowerPoint 手工套版/);
    await page.locator('#close-detail').click();
    await page.getByRole('button',{name:'清除 Slidesgo 筛选'}).click();
    await search.fill('轨道');
    await chooseFacet('风格','商务专业');
    await chooseFacet('颜色','蓝色');
    assert.equal(await card('orbit-project').getAttribute('data-preview-color'),'蓝色');
    assert.equal(await page.getByRole('button',{name:/清除.+筛选/}).count(),2);
    const jump = await external.getAttribute('href');
    assert.equal(jump,'#opensource');
    await external.click();
    const sources = page.locator(jump);
    await page.waitForFunction(()=>location.hash==='#opensource' && document.querySelector('#opensource h2').getBoundingClientRect().top<innerHeight/2);
    assert.equal(await sources.getByRole('heading',{name:'继续探索，更大的模板来源。'}).count(),1);
    assert.equal(await sources.locator('#more-source').getAttribute('href'),'https://slidesgo.com/blue');
    await sources.locator('#source-libraries article').filter({hasText:'Slide Forge'}).getByRole('button',{name:/浏览此来源/}).click();
    assert.ok(await page.getByRole('button',{name:'清除 SlideForge 筛选'}).isVisible());
    await chooseFacet('风格','科技数字');
    await search.fill('编程教学');
    const forge = card('forge-collection-01');
    await forge.getByRole('button',{name:'选风格与下载'}).click();
    assert.equal(await page.locator('#variant').inputValue(),'terminal');
    const download = page.waitForEvent('download');
    await page.locator('#download').click();
    const file = path.join(evidence,'template.pptx');
    await (await download).saveAs(file);
    const asset = data.assets.find(asset=>asset.id==='forge-collection-01');
    const variant = asset.variants.find(variant=>variant.id==='terminal');
    assert.equal(crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'),variant.source_sha256);
    await page.locator('#save-reusable').click();
    await page.locator('#close-detail').click();
    await search.fill('');
    await mine.click();
    assert.equal(await mine.getAttribute('aria-pressed'),'true');
    await page.getByRole('button',{name:'沉淀与历史模板',exact:true}).click();
    assert.ok(await forge.isVisible());
    await page.locator('#personal-add').click();
    await page.getByLabel('模板名称').fill('我的季度复盘');
    await page.getByLabel('本地文件路径或网址').fill('E:\\示例\\测试模板.pptx');
    await page.getByRole('button',{name:'保存到沉淀'}).click();
    assert.match(await page.locator('#personal-records').innerText(),/我的季度复盘/);

    await page.reload();
    await ppt.click();
    await mine.click();
    await page.getByRole('button',{name:'沉淀与历史模板',exact:true}).click();
    assert.match(await page.locator('#personal-records').innerText(),/我的季度复盘/);
    await html.click();
    assert.doesNotMatch(await page.locator('#personal-records').innerText(),/我的季度复盘/);
    await chooseFacet('提供方','Beautiful HTML');
    await chooseFacet('颜色','白色');
    await search.fill('Blue Professional');
    const blue = card('html-blue-professional');
    assert.equal(await blue.getAttribute('data-preview-color'),'白色');
    await blue.locator('h3 button').click();
    assert.ok(await page.locator('#download-original-archive').isVisible());
    await page.locator('#close-detail').click();
    await showFacet('颜色');
    await page.locator('#library').evaluate(section=>section.scrollIntoView({behavior:'instant'}));
    await page.screenshot({path:path.join(evidence,'html-dropdown-desktop.png')});
    await search.click();
    assert.equal(await popup.isVisible(),false);
    await showFacet('颜色');
    await popup.getByRole('button',{name:'清除筛选',exact:true}).click();
    assert.equal(await page.locator('#active-facets').isVisible(),false);

    await page.setViewportSize({width:390,height:844});
    await ppt.click();
    await search.fill('');
    await showFacet('提供方');
    await page.locator('#library').evaluate(section=>section.scrollIntoView({behavior:'instant'}));
    await page.screenshot({path:path.join(evidence,'ppt-dropdown-mobile.png')});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await chooseFacet('提供方','Slidesgo');
    assert.equal(await page.getByRole('button',{name:'清除 Slidesgo 筛选'}).count(),1);
    assert.deepEqual(errors,[]);
    assert.deepEqual(requests,[]);
    fs.writeFileSync(path.join(evidence,'navigation.json'),JSON.stringify({status:'passed',ppt:true,html:true,externalJump:true,personalReload:true,downloadSha:variant.source_sha256,errors,requests},null,2));
  } finally {
    await browser.close();
  }
}

main().catch(error=>{console.error(error);process.exitCode=1;});
