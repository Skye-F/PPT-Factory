const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const [library,browserPath,file,output]=process.argv.slice(2);
(async()=>{
 const browser=await require(library).chromium.launch({executablePath:browserPath,headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
  await page.goto(pathToFileURL(file).href);
  await page.locator('#export').click();
  assert.match(await page.locator('#status').innerText(),/请先/);
  await page.locator('[data-type="text"]').fill('Updated public month');
  const cells=page.locator('[data-type="table"]');
  for(let i=0;i<await cells.count();i++){
   if(await cells.nth(i).inputValue()==='120')await cells.nth(i).fill('150');
  }
  await page.locator('[data-type="chart"]').fill('100, 150');
  await page.locator('#confirm').check();
  const download=page.waitForEvent('download');
  await page.locator('#export').click();
  await(await download).saveAs(output+'/browser-mapping.json');
  await page.locator('#template-name').fill('Public layout fixture');
  await page.locator('#template-confirm').check();
  const templateDownload=page.waitForEvent('download');
  await page.locator('#template-export').click();
  await(await templateDownload).saveAs(output+'/template-approval-browser.json');
  await page.evaluate(()=>scrollTo(0,0));
  await page.screenshot({path:output+'/mapping-desktop.png'});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:output+'/mapping-mobile.png'});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
