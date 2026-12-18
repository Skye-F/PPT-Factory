const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

async function main() {
  const [playwright, browserPath, pagePath, evidence] = process.argv.slice(2);
  const { chromium } = require(playwright);
  const browser = await chromium.launch({ executablePath: browserPath, headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const requests = [];
    const errors = [];
    page.on('request', request => { if (/^https?:/.test(request.url())) requests.push(request.url()); });
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(pathToFileURL(pagePath).href);
    assert.equal(await page.locator('.card').count(), 32);
    const localPreview = page.locator('[data-id=sc-roadmap] .card-preview');
    if (await localPreview.count()) {
      await localPreview.click();
      assert.equal(await page.locator('figure img').count(), 21);
      await page.goBack();
    }
    await page.locator('[data-key=purpose]').selectOption('项目推进');
    await page.locator('[data-key=provider]').selectOption('Slidesgo');
    assert.equal(await page.locator('.card').count(), 3);
    await page.locator('[data-key=kind]').selectOption('整套模板');
    assert.equal(await page.locator('.card').count(), 2);
    const timeline = page.locator('[data-id=sg-timeline]');
    assert.equal(await timeline.getByRole('link', { name: /官网预览/ }).getAttribute('href'), 'https://slidesgo.com/theme/project-plan-timeline');
    await timeline.getByRole('button', { name: '复制独立制作需求' }).click();
    assert.doesNotMatch(await page.locator('#prompt').inputValue(), /project-plan-timeline|附上/);
    assert.match(await page.locator('#prompt').inputValue(), /自己的资料.+独立制作/);
    await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true }));
    await page.getByRole('button', { name: '复制', exact: true }).click();
    assert.match(await page.locator('#copy-status').innerText(), /Ctrl\+C/);
    await page.getByRole('button', { name: '关闭', exact: true }).click();
    await page.getByRole('button', { name: '清除筛选' }).click();
    await page.getByRole('searchbox').fill('没有这个模板');
    assert.match(await page.locator('#grid').innerText(), /没有匹配/);
    await page.getByRole('button', { name: '清除筛选' }).click();
    await page.locator('summary').click();
    await page.getByRole('button', { name: '复制自由设计需求' }).click();
    assert.match(await page.locator('#prompt').inputValue(), /请按这次任务自由设计/);
    await page.getByRole('button', { name: '关闭', exact: true }).click();
    await page.locator('summary').click();
    await page.screenshot({ path: path.join(evidence, 'discovery-desktop.png') });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: path.join(evidence, 'discovery-mobile.png') });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(requests, []);
    assert.deepEqual(errors, []);
    fs.writeFileSync(path.join(evidence, 'discovery-browser.json'), JSON.stringify({ status: 'passed', entries: 32, requests, errors }, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
