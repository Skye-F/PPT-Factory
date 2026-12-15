const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url'),cp=require('node:child_process');
const [library,edge,index,out]=process.argv.slice(2);
(async()=>{const browser=await require(library).chromium.launch({executablePath:edge,headless:true});
try{const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 for(const [name,width,height] of [['desktop',1440,1000],['phone',390,844]]){await page.setViewportSize({width,height});await page.goto(pathToFileURL(index).href);assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.screenshot({path:out+'/options-'+name+'.png',fullPage:true})}
 const links=await page.locator('li a').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')));assert.equal(links.length,3);
 await page.locator('li a').first().click();assert.equal(await page.locator('.canvas').count(),3);assert.ok((await page.locator('.toolbar').innerText()).includes('探索稿'));
 await page.goto(pathToFileURL(index).href);await page.locator('a[href="all-styles.html"]').click();assert.ok((await page.content()).includes('CATALOG'));assert.deepEqual(errors,[]);
 fs.writeFileSync(out+'/style-links.json',JSON.stringify({status:'passed',options:links.length,existing_gallery:'opened',confirmation:'not_granted'},null,2));
 for(let i=0;i<links.length;i++){const target=path.join(out,'style-'+(i+1));fs.mkdirSync(target);const r=cp.spawnSync(process.execPath,[path.join(__dirname,'check_relations.cjs'),library,edge,path.join(path.dirname(index),links[i]),target],{timeout:60000,encoding:'utf8'});fs.writeFileSync(target+'/runner.log',(r.stdout||'')+(r.stderr||''));assert.equal(r.status,0,r.stderr)}
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
