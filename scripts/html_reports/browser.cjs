// Actual offline rendering of any supported count dataset; not a visual approval.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
async function run(library,browserPath,directory,expectedFile,output){
 fs.mkdirSync(output,{recursive:false});const expected=JSON.parse(fs.readFileSync(expectedFile,'utf8'));
 const browser=await require(library).chromium.launch({headless:true,executablePath:browserPath});
 const errors=[],requests=[],checks=[],started=new Date();
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000},offline:true,reducedMotion:'reduce',acceptDownloads:true});
  page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url());});
  for(const kind of ['deck','analysis','report']){
   await page.goto(pathToFileURL(path.join(directory,kind+'.html')).href);
   assert.deepEqual(await page.evaluate(()=>PAYLOAD.data),expected.data);
   assert.deepEqual(await page.evaluate(()=>PAYLOAD.design),expected.design);
   if(expected.analysis)assert.deepEqual(await page.evaluate(()=>metricSummary(D.rows)),expected.analysis.summary,'Actual BigInt summary differs from Decimal source analysis');
   assert.equal(await page.evaluate(()=>P.source_sha256),expected.source_sha256);
   assert.equal(await page.locator('body').getAttribute('data-kind'),kind);
   await page.evaluate(async()=>{await document.fonts.ready;for(const im of document.images)await im.decode();});
   await page.screenshot({path:path.join(output,kind+'-desktop.png')});
   if(kind==='deck'){
    assert.equal(await page.locator('.slide').count(),7);
    for(let i=0;i<7;i++){
     await page.evaluate(i=>document.querySelectorAll('[data-page]')[i].click(),i);
     const bad=await page.locator('.slide.active').evaluate(s=>{const r=s.getBoundingClientRect();return [...s.querySelectorAll('h1,h2,h3,p,table,.ring-exhibit,.target-grid,.slide-chart,.closing-path')].filter(n=>{const b=n.getBoundingClientRect();return b.width&&b.height&&(b.right>r.right+2||b.left<r.left-2||b.bottom>r.bottom+2);}).map(n=>n.className||n.tagName);});
     assert.deepEqual(bad,[],'slide '+(i+1));await page.screenshot({path:path.join(output,'slide-'+(i+1)+'.png')});
    }
    await page.keyboard.press('Home');await page.keyboard.press('ArrowRight');assert.equal(await page.locator('#page-count').innerText(),'2 / 7');
   }else{
    assert.equal(await page.locator((kind==='analysis'?'#data-table':'#evidence')+' tbody tr').count(),expected.data.rows.length);
    if(kind==='analysis'){
     const [download]=await Promise.all([page.waitForEvent('download'),page.locator('#csv').click()]);
     const file=path.join(output,'all-records.csv');await download.saveAs(file);
     assert.equal(fs.readFileSync(file,'utf8').trim().split(/\r?\n/).length,expected.data.rows.length+1);
     await page.locator('[data-group="0"]').click();assert.equal(await page.locator('#data-table tbody tr').count(),expected.data.rows.filter(r=>r.group===expected.data.rows[0].group).length);
     await page.locator('#reset').click();
    }
   }
   for(const width of [390,768,1024]){
    await page.setViewportSize({width,height:900});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    if(kind==='deck'){const box=await page.locator('#stage').boundingBox();assert.ok(Math.abs(box.width/box.height-16/9)<.01);assert.ok(box.x>=-1&&box.x+box.width<=width+1);}
    else assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   }
   await page.setViewportSize({width:390,height:844});await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));await page.screenshot({path:path.join(output,kind+'-phone.png')});
   await page.setViewportSize({width:1440,height:1000});checks.push({form:kind,status:'passed',actual_source_and_design:true});
  }
  assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
  const result={status:'passed',started:started.toISOString(),ended:new Date().toISOString(),browser:await browser.version(),source_sha256:expected.source_sha256,checks,errors,http_requests:requests,visual_approval:false,host_acceptance:false};
  fs.writeFileSync(path.join(output,'result.json'),JSON.stringify(result,null,2));return result;
 }catch(error){fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({status:'failed',error:error.stack,checks,errors,http_requests:requests},null,2));throw error;}
 finally{await browser.close();}
}
module.exports={run};
if(require.main===module)run(...process.argv.slice(2)).then(r=>console.log(JSON.stringify({status:r.status,forms:r.checks.length}))).catch(e=>{console.error(e.stack);process.exitCode=1;});
