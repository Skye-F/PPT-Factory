// Exact Decimal (server oracle) vs BigInt (actual browser) with visible UI interactions.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
async function run(library,browserPath,views,expectedFile,output){
 fs.mkdirSync(output,{recursive:false});const oracle=JSON.parse(fs.readFileSync(expectedFile,'utf8'));
 const browser=await require(library).chromium.launch({headless:true,executablePath:browserPath});const errors=[],requests=[],checks=[];
 try{
  const p=await browser.newPage({viewport:{width:1440,height:1000},offline:true,reducedMotion:'reduce',acceptDownloads:true});
  p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url());});
  p.on('dialog',async d=>{errors.push('Unexpected script dialog');await d.dismiss();});
  await p.goto(pathToFileURL(path.join(views,'analysis.html')).href);
  assert.deepEqual(await p.evaluate(()=>D),oracle.data);
  assert.deepEqual(await p.evaluate(()=>CURRENT_METRIC_SUMMARY),oracle.analysis.summary);
  assert.equal(await p.locator('#data-table tbody tr').count(),oracle.data.rows.length);
  checks.push('initial visible analysis reconciles with independent Python Decimal oracle');
  for(const c of oracle.cases){
   await p.locator('#reset').click();
   if(c.group>=0)await p.locator('[data-group="'+c.group+'"]').click();
   if(c.period>=0)await p.locator('#period').selectOption(String(c.period));
   if(c.target!==oracle.data.metric.target){await p.locator('#threshold').fill(c.target);await p.locator('#threshold').press('Tab');}
   if(c.unmet)await p.locator('#below').check();
   assert.deepEqual(await p.evaluate(()=>CURRENT_METRIC_SUMMARY),c.summary,c.name);
   assert.equal(await p.locator('#data-table tbody tr').count(),c.rows.length,c.name);
   assert.equal(await p.locator('#csv').isDisabled(),c.rows.length===0);
   assert.equal((await p.locator('#metrics').innerText()).includes('NaN'),false);
   if(c.rows.length){
    const [download]=await Promise.all([p.waitForEvent('download'),p.locator('#csv').click()]);
    const csv=path.join(output,'case-'+c.name+'.csv');await download.saveAs(csv);const text=fs.readFileSync(csv,'utf8');
    assert.equal(text.trim().split(/\r?\n/).length,c.rows.length+1);
    for(const row of c.rows){assert.ok(text.includes('"'+(row.display_value===null?'':row.display_value)+'"'));if('denominator'in row)assert.ok(text.includes('"'+row.denominator+'"'));for(const key of ['period','group'])if(/^[\s]*[=+\-@]/.test(row[key]))assert.ok(text.includes('"\''+row[key].replace(/"/g,'""')+'"'));}
   }
  }
  checks.push('group,period,threshold,unmet and empty results reconcile; CSV preserves exact values and undefined state');
  await p.locator('#reset').click();const before=await p.evaluate(()=>CURRENT_METRIC_SUMMARY);
  await p.locator('#threshold').fill(oracle.data.metric.kind==='ratio'?'100.01':'-1');await p.locator('#threshold').press('Tab');
  assert.equal(await p.locator('#threshold').getAttribute('aria-invalid'),'true');assert.deepEqual(await p.evaluate(()=>CURRENT_METRIC_SUMMARY),before);
  await p.locator('#reset').click();await p.locator('#sort').click();
  const indices=await p.locator('#data-table tbody tr').evaluateAll(rr=>rr.map(r=>Number(r.dataset.record)));
  assert.deepEqual(indices,oracle.descending_indices,'exact unrounded ordering,undefined last');
  if(await p.locator('.chart-point').count()){await p.locator('.chart-point').first().focus();await p.keyboard.press('Enter');assert.equal(await p.locator('tr.selected').count(),1);}
  if(oracle.gap_polyline_zero){await p.locator('#reset').click();await p.locator('[data-group="0"]').click();assert.equal(await p.locator('#chart polyline').count(),0);assert.match(await p.locator('#matrix').innerText(),/未提供/);}
  checks.push('invalid target retains valid results; sorting and keyboard selection work; missing periods do not connect');
  await p.locator('#reset').click();await p.screenshot({path:path.join(output,'analysis-desktop.png'),fullPage:true});
  for(const kind of ['analysis','report','deck']){
   await p.goto(pathToFileURL(path.join(views,kind+'.html')).href);assert.deepEqual(await p.evaluate(()=>metricSummary(D.rows)),oracle.analysis.summary);
   if(kind==='deck'){
    for(const look of ['navy','editorial']){
     if(look==='editorial')await p.locator('#look').click();
     for(let i=0;i<7;i++){
      await p.evaluate(i=>document.querySelectorAll('[data-page]')[i].click(),i);
      const bad=await p.locator('.slide.active').evaluate(s=>{const r=s.getBoundingClientRect();return [...s.querySelectorAll('h1,h2,h3,p,table,.ring-exhibit,.typed-stage-groups,.typed-definition,.cover-number')].filter(n=>{const b=n.getBoundingClientRect();return b.width&&b.height&&(b.right>r.right+2||b.left<r.left-2||b.bottom>r.bottom+2);}).map(n=>n.className||n.tagName);});
      assert.deepEqual(bad,[],look+' slide'+(i+1));await p.screenshot({path:path.join(output,look+'-'+(i+1)+'.png')});
     }
    }
    await p.keyboard.press('Home');await p.keyboard.press('ArrowRight');assert.equal(await p.locator('#page-count').innerText(),'2 / 7');
    await p.locator('#notes-button').click();assert.ok((await p.locator('#notes-text').innerText()).length>0);await p.keyboard.press('Escape');assert.equal(await p.locator('#notes').isVisible(),false);
    await p.locator('#full').click();await p.waitForFunction(()=>!!document.fullscreenElement);await p.locator('#full').click();await p.waitForFunction(()=>!document.fullscreenElement);
   }else assert.equal(await p.locator((kind==='analysis'?'#data-table':'#evidence')+' tbody tr').count(),oracle.data.rows.length);
   await p.setViewportSize({width:1440,height:1000});await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(output,'firstscreen-'+kind+'.png')});
   for(const width of [390,768,1024,1280]){await p.setViewportSize({width,height:900});await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));if(kind==='deck'){const r=await p.locator('#stage').boundingBox();assert.ok(Math.abs(r.width/r.height-16/9)<.01);assert.ok(r.x>=-1&&r.x+r.width<=width+1,'stage fit after resize '+width);}else assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);}
   await p.setViewportSize({width:390,height:844});await p.screenshot({path:path.join(output,kind+'-phone.png'),fullPage:true});await p.setViewportSize({width:1440,height:1000});
  }
  checks.push('all3 forms share source and semantics;14 slide layouts,notes,keyboard,fullscreen and4 responsive widths verified');
  assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
  const receipt={status:'passed',checks,filter_cases:oracle.cases.length,decimal_bigint_parity:true,browser:await browser.version(),errors,http_requests:requests,visual_approval:false,workbuddy_acceptance:false};
  fs.writeFileSync(path.join(output,'result.json'),JSON.stringify(receipt,null,2));return receipt;
 }catch(error){fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({status:'failed',checks,errors,http_requests:requests,error:error.stack},null,2));throw error;}
 finally{await browser.close();}
}
module.exports={run};if(require.main===module)run(...process.argv.slice(2)).then(r=>console.log(JSON.stringify({status:r.status,cases:r.filter_cases}))).catch(e=>{console.error(e.stack);process.exitCode=1;});
