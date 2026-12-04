const fs=require('fs');
const path=require('path');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('url');
const [library,executable,mode,file,output]=process.argv.slice(2);
(async()=>{
  const browser=await require(library).chromium.launch({executablePath:executable,headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
    await page.goto(pathToFileURL(file).href);
    if(mode==='select') {
      await page.locator('#search').fill('paper');
      await page.locator('.card button').first().click();
      const waiting=page.waitForEvent('download');
      await page.locator('#export').click();
      await (await waiting).saveAs(path.join(output,'selection.json'));
      await page.screenshot({path:path.join(output,'resource-choice.png')});
    } else {
      assert.equal(await page.locator('img').count(),3);
      await page.waitForFunction(()=>[...document.querySelectorAll('img')].every(image=>image.complete&&image.naturalWidth===1600));
      await page.screenshot({path:path.join(output,mode+'-actual-preview.png')});
      assert.ok((await page.locator('h1').innerText()).includes('PowerPoint'));
    }
    console.log(JSON.stringify({stage:'authoring_browser',mode,status:'passed'}));
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
