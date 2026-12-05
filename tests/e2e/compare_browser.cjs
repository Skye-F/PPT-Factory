const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const [library,browserPath,file,output]=process.argv.slice(2);
(async()=>{
 const browser=await require(library).chromium.launch({executablePath:browserPath,headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  await page.goto(pathToFileURL(file).href);
  await page.waitForFunction(()=>[...document.images].every(i=>i.complete&&i.naturalWidth>0));
  assert.equal(await page.locator('figure').count(),2);
  await page.screenshot({path:output+'/compare-desktop.png'});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:output+'/compare-mobile.png'});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
