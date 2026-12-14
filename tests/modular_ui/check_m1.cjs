const assert=require('node:assert/strict');
const fs=require('node:fs');
const {pathToFileURL}=require('node:url');
const [library,edge,file,out]=process.argv.slice(2);
(async()=>{
 const browser=await require(library).chromium.launch({executablePath:edge,headless:true});
 const errors=[],requests=[];
 try{
  const page=await browser.newPage();page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{if(/^https?:/.test(route.request().url())){requests.push(route.request().url());return route.abort()}return route.continue()});
  const measurements=[];
  for(const [name,width,height] of [['desktop',1440,1000],['tablet',820,1180],['phone',390,844]]){
   await page.setViewportSize({width,height});await page.goto(pathToFileURL(file).href);
   assert.equal(await page.locator('.canvas').count(),7);
   assert.equal(await page.locator('[data-asset-status="missing"]').count(),4);
   assert.ok(await page.evaluate(()=>{
    const toolbar=getComputedStyle(document.querySelector('.toolbar'));
    const canvas=getComputedStyle(document.querySelector('.canvas'));
    return toolbar.backgroundColor===canvas.backgroundColor && toolbar.color===canvas.color;
   }), 'Preview controls must follow selected light/dark palette');
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   const over=await page.evaluate(()=>[...document.querySelectorAll('.canvas header h1,.canvas main h3,.canvas main p,.canvas td,.canvas th')].filter(el=>{
    const a=el.getBoundingClientRect(),c=el.closest('.canvas').getBoundingClientRect();return a.left<c.left-1||a.right>c.right+1||a.bottom>c.bottom-1
   }).map(el=>el.textContent));assert.deepEqual(over,[]);
   await page.locator('.frame').nth(name==='desktop'?0:3).screenshot({path:out+'/'+name+'.png'});
   await page.selectOption('#view','natural');
   assert.equal(await page.locator('.frame.natural').count(),7);
   await page.locator('#view').focus();assert.equal(await page.evaluate(()=>document.activeElement.id),'view');
   if(name==='phone'){
    const frame=page.locator('.frame').nth(3);
    await frame.screenshot({path:out+'/phone-natural.png'});
    assert.ok(await frame.evaluate(el=>{el.scrollLeft=400;return el.scrollLeft>0}));
   }
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await page.selectOption('#view','fit');
   measurements.push({viewport:name,width,height,overflow:over.length,actual_media_area:null,fit_mode:'thumbnail',natural_size_and_pan:'tested',text_zoom_200:'not_tested'});
  }
  await page.setViewportSize({width:1440,height:1000});
  for(const [name,index] of [['process',1],['hierarchy',2],['operation',3],['comparison',4],['full-result',5],['data',6]])await page.locator('.frame').nth(index).screenshot({path:out+'/'+name+'.png'});
  assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
  await page.evaluate(()=>{document.body.style.zoom='2';dispatchEvent(new Event('resize'))});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  const clippingAt200=await page.evaluate(()=>[...document.querySelectorAll('.canvas header h1,.canvas main h3,.canvas main p')].filter(el=>{
   const a=el.getBoundingClientRect(),c=el.closest('.canvas').getBoundingClientRect();return a.left<c.left-1||a.right>c.right+1||a.bottom>c.bottom-1;
  }).map(el=>el.textContent));assert.deepEqual(clippingAt200,[]);
  await page.locator('.frame').first().screenshot({path:out+'/desktop-200percent.png'});
  fs.writeFileSync(out+'/browser.json',JSON.stringify({status:'passed',pages:7,measurements,errors,external_requests:requests,zoom_200:'tested_css_zoom_no_clipping; fit_mode_is_thumbnail',visual_approval:'per_deck_separate'},null,2));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
