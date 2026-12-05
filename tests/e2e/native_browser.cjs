const fs=require('fs');
const {pathToFileURL}=require('url');
const assert=require('node:assert/strict');

const [library,browserPath,file,output]=process.argv.slice(2);

(async()=>{const browser=await require(library).chromium.launch({executablePath:browserPath,headless:true});
try{const page=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
await page.goto(pathToFileURL(file).href);
await page.locator('#export').click();
assert.match(await page.locator('#status').innerText(),/请选择/);
await page.locator('[data-page="2"]').check();
const row=page.locator('label').filter({hasText:'保护 text · Body 2'});
await row.locator('input').uncheck();
await page.locator('#confirm').check();
const download=page.waitForEvent('download');
await page.locator('#export').click();
await(await download).saveAs(output+'/selection.json');
await page.locator('section').nth(1).screenshot({path:output+'/page-two.png'});
await page.evaluate(()=>scrollTo(0,0));
await page.screenshot({path:output+'/desktop.png'});
await page.setViewportSize({width:390,height:844});
await page.screenshot({path:output+'/mobile.png'});
assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
console.log('browser selection and two viewports passed')}finally{await browser.close()}})().catch(e=>{console.error(e);
process.exit(1)});
