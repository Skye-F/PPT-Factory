// Real offline browser regression on the documented six-record operations fixture.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
async function run(library,browserPath,views,output){
 fs.mkdirSync(output,{recursive:false});
 const browser=await require(library).chromium.launch({headless:true,executablePath:browserPath});
 const errors=[],network=[],checks=[];const started=new Date();
 try{
  const p=await browser.newPage({viewport:{width:1440,height:1000},offline:true,reducedMotion:'reduce'});
  p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
  const go=kind=>p.goto(pathToFileURL(path.join(views,kind+'.html')).href);
  await go('analysis');
  assert.equal(await p.locator('#matrix .matrix-met').count(),3);
  assert.equal(await p.locator('#matrix .matrix-low').count(),3);
  assert.match(await p.locator('#contribution').innerText(),/158/);assert.match(await p.locator('#contribution').innerText(),/136/);
  assert.match(await p.locator('#achievement').innerText(),/50\.0%/);
  assert.deepEqual(await p.locator('#mini-periods strong').allTextContents(),['80','101','113']);
  checks.push('matrix,contribution,achievement and periods derive from the same six records');
  await p.getByRole('button',{name:'东区',exact:true}).click();
  assert.equal(await p.locator('#matrix tbody tr').count(),1);assert.equal(await p.locator('#matrix .matrix-met').count(),2);
  assert.match(await p.locator('#contribution').innerText(),/158/);assert.match(await p.locator('#achievement').innerText(),/66\.7%/);
  assert.deepEqual(await p.locator('#mini-periods strong').allTextContents(),['42','55','61']);
  checks.push('all new exhibits follow group filtering');
  await p.locator('#reset').click();await p.locator('#threshold').fill('60');await p.locator('#threshold').press('Tab');
  assert.equal(await p.locator('#matrix .matrix-met').count(),1);assert.match(await p.locator('#achievement').innerText(),/16\.7%/);
  await p.locator('#period').selectOption('0');await p.locator('#below').check();
  await p.getByRole('button',{name:'东区',exact:true}).click();await p.locator('#threshold').fill('1');await p.locator('#threshold').press('Tab');
  assert.match(await p.locator('#matrix').innerText(),/没有记录/);assert.equal((await p.locator('.exhibit-grid').innerText()).includes('NaN'),false);
  checks.push('new exhibits follow threshold and empty-state semantics');
  await p.locator('#reset').click();
  await p.screenshot({path:path.join(output,'analysis-desktop.png'),fullPage:true});
  for(const kind of ['analysis','report','deck']){
   await go(kind);await p.evaluate(async()=>{for(const im of document.images)await im.decode();});
   await p.screenshot({path:path.join(output,'firstscreen-'+kind+'.png')});
   if(kind!=='deck'){
    for(const width of [390,768,1024]){await p.setViewportSize({width,height:900});assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);}
    checks.push(kind+' responsive layouts at390,768,1024 with no page-wide overflow');
    await p.setViewportSize({width:390,height:844});await p.screenshot({path:path.join(output,kind+'-phone.png'),fullPage:true});
   }else{
    await p.setViewportSize({width:1440,height:1000});
    for(const theme of ['navy','editorial']){
     if(theme==='editorial')await p.locator('#look').click();
     for(let i=0;i<7;i++){
      await p.evaluate(i=>document.querySelectorAll('[data-page]')[i].click(),i);
      const bad=await p.locator('.slide.active').evaluate(s=>{const r=s.getBoundingClientRect();return [...s.querySelectorAll('h1,h2,h3,p,table,.ring-exhibit,.ring-legend,.target-grid,.slide-chart,.closing-path')].filter(n=>{const b=n.getBoundingClientRect();return b.width&&b.height&&(b.right>r.right+2||b.left<r.left-2||b.bottom>r.bottom+2);}).map(n=>n.className||n.tagName);});
      assert.deepEqual(bad,[],'page'+(i+1)+' '+theme);
      await p.screenshot({path:path.join(output,theme+'-'+(i+1)+'.png')});
     }
    }
    await p.locator('#full').click();assert.equal(await p.evaluate(()=>!!document.fullscreenElement),true);await p.locator('#full').click();
    checks.push('14 actual slide layouts fit both designs;fullscreen entered and exited');
   }
   await p.setViewportSize({width:1440,height:1000});
  }
  assert.deepEqual(errors,[]);assert.deepEqual(network,[]);
  const result={status:'passed',started:started.toISOString(),ended:new Date().toISOString(),checks,errors,http_requests:network,browser:await browser.version(),visual_approval:false,fixture:'six synthetic operational records,total294,per-record target50'};
  fs.writeFileSync(path.join(output,'result.json'),JSON.stringify(result,null,2));return result;
 }catch(e){fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({status:'failed',checks,errors,http_requests:network,error:e.stack},null,2));throw e;}
 finally{await browser.close();}
}
module.exports={run};
if(require.main===module){run(...process.argv.slice(2)).then(r=>console.log(JSON.stringify({status:r.status,checks:r.checks.length}))).catch(e=>{console.error(e.stack);process.exitCode=1;});}
