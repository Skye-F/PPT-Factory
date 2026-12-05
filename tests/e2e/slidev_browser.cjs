const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const fs=require('node:fs');
const [library,edge,url,gallery,out,theme]=process.argv.slice(2);
(async()=>{
 const browser=await require(library).chromium.launch({executablePath:edge,headless:true});
 const requests=[];
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true});
  await page.route('**/*',route=>{const u=new URL(route.request().url());if(['http:','https:'].includes(u.protocol)&&!['localhost','127.0.0.1'].includes(u.hostname)){requests.push(u.origin+u.pathname);return route.abort()}return route.continue()});
  if(url==='-'){
   await page.goto(pathToFileURL(gallery).href);
   await page.locator('#slidev-themes').click();
   const download=page.waitForEvent('download');await page.locator(`[data-theme-id="${theme}"]`).click();
   await (await download).saveAs(out+'/theme-selection.json');
   assert.equal(JSON.parse(fs.readFileSync(out+'/theme-selection.json','utf8')).theme,theme);
   await page.screenshot({path:out+'/theme-selected.png'});return;
  }
  await page.goto(url+'/1');
  await page.locator('.slidev-layout').filter({hasText:'Operating plan'}).first().waitFor({timeout:65000});
  await page.screenshot({path:out+'/web-cover.png'});
  await page.keyboard.press('ArrowRight');await page.waitForURL('**/2');
  await page.locator('.slidev-layout').filter({hasText:'Delivery commitments'}).first().waitFor();
  await page.screenshot({path:out+'/web-content.png'});
  await page.goto(url+'/presenter/2');
  await page.getByText('Preserve services and the 120 CNY budget.',{exact:false}).first().waitFor();
  await page.screenshot({path:out+'/presenter.png'});
  await page.goto(url+'/3');await page.locator('.slidev-layout').filter({hasText:'Quarterly evidence'}).first().waitFor();
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:out+'/web-mobile.png'});
  fs.writeFileSync(out+'/browser.json',JSON.stringify({status:requests.length?'failed':'passed',theme,pages:3,notes:true,presenter:true,external_requests_blocked:requests},null,2));
  assert.equal(requests.length,0,'Prepared decks must not request remote assets');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
