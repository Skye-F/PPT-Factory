const fs=require('node:fs'),assert=require('node:assert/strict'),{pathToFileURL}=require('node:url');
const [library,edge,file,out]=process.argv.slice(2);
const path=require('node:path');
const scene=JSON.parse(fs.readFileSync(path.join(path.dirname(file),'scene.json'),'utf8'));
const textSizes=Object.fromEntries(scene.slides.flatMap(p=>p.elements.filter(n=>n.type==='text').map(n=>[n.id,n.fontSize*96/72])));
function stage(name,detail={}){fs.appendFileSync(out+'/stages.jsonl',JSON.stringify({time:new Date().toISOString(),stage:name,...detail})+'\n')}
(async()=>{
 stage('browser_launch');
 const browser=await require(library).chromium.launch({executablePath:edge,headless:true,timeout:15000});
 const errors=[],requests=[];
 try{
  const page=await browser.newPage();page.setDefaultTimeout(10000);page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{if(/^https?:/.test(route.request().url())){requests.push(route.request().url());return route.abort()}return route.continue()});
  const measurements=[];
  for(const [name,width,height] of [['desktop',1440,1000],['tablet',820,1180],['phone',390,844]]){
   stage('viewport',{name,width,height});await page.setViewportSize({width,height});await page.goto(pathToFileURL(file).href,{timeout:10000});
   assert.equal(await page.locator('.canvas').count(),scene.slides.length);
   if(scene.mode==='modular-ui'){
    const navigation=page.locator('nav[aria-label="页面导航"] a');assert.equal(await navigation.count(),scene.slides.length);
    await navigation.last().click();assert.equal(await page.evaluate(()=>decodeURIComponent(location.hash.slice(1))),scene.slides.at(-1).id);
    assert.ok(await page.locator('section').last().evaluate(e=>e.getBoundingClientRect().top>=-1&&e.getBoundingClientRect().top<innerHeight));
    await page.evaluate(()=>scrollTo(0,0));stage('navigation_verified',{viewport:name});
    await page.screenshot({path:out+'/navigation-'+name+'.png'});
   }
   const wrongFonts=await page.evaluate(expected=>[...document.querySelectorAll('.scene-text')].filter(e=>Math.abs(parseFloat(getComputedStyle(e).fontSize)-expected[e.dataset.node])>.1).map(e=>e.dataset.node),textSizes);
   assert.deepEqual(wrongFonts,[],'HTML point size must match the shared native scene');
   const over=await page.evaluate(()=>[...document.querySelectorAll('.scene-text,[data-cell]')].filter(e=>e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1).map(e=>({id:e.dataset.node||e.dataset.cell,text:e.textContent,h:e.clientHeight,scroll:e.scrollHeight})));
   assert.deepEqual(over,[],'Text must fit without clipping');
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   if(name==='desktop'){
    for(const image of await page.locator('.scene-picture img').all())assert.ok(await image.evaluate(e=>e.complete&&e.naturalWidth>0),'Real embedded image must decode');
    for(const video of await page.locator('.scene-video').all()){
     const played=await video.evaluate(async v=>{v.muted=true;await v.play();const start=v.currentTime;await new Promise(r=>setTimeout(r,350));v.pause();return {advanced:v.currentTime>start,width:v.videoWidth,height:v.videoHeight,error:v.error?.code||null}});
     assert.ok(played.advanced&&played.width&&played.height&&!played.error,'Actual HTML video must advance');stage('html_video_playback',played);
    }
    for(let i=0;i<scene.slides.length;i++){stage('screenshot',{page:i+1});await page.locator('.frame').nth(i).screenshot({path:out+'/page-'+String(i+1).padStart(2,'0')+'.png',timeout:8000})}
   }else await page.locator('.frame').nth(Math.min(4,scene.slides.length-1)).screenshot({path:out+'/'+name+'.png'});
   await page.selectOption('#view','natural');
   if(name==='phone')assert.ok(await page.locator('.frame').first().evaluate(e=>{e.scrollLeft=400;return e.scrollLeft>0}));
   measurements.push({viewport:name,text_clipping:over.length,fit:'thumbnail',natural_pan:'available'});
  }
  const actual=path.join(path.dirname(file),'actual.html');
  if(scene.mode==='modular-ui'&&fs.existsSync(actual)){
   await page.setViewportSize({width:1440,height:1000});await page.locator('a[href="actual.html"]').click();await page.waitForLoadState('domcontentloaded');
   assert.equal(page.url(),pathToFileURL(actual).href);
   assert.equal(await page.locator('img').count(),scene.slides.length);
   await page.locator('img').evaluateAll(async images=>{await Promise.all(images.map(i=>i.decode()));if(images.some(i=>!i.naturalWidth))throw Error('Actual render image failed to decode')});
   await page.locator('img').first().screenshot({path:out+'/actual-first.png'});stage('actual_render_preview_verified',{pages:scene.slides.length});
  }
  assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
  fs.writeFileSync(out+'/browser.json',JSON.stringify({status:'passed',pages:scene.slides.length,measurements,errors,external_requests:requests,visual:'separate'},null,2));
  stage('complete');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
