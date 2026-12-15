const {pathToFileURL}=require('node:url');
const [library,edge,input]=process.argv.slice(2);
(async()=>{const browser=await require(library).chromium.launch({executablePath:edge,headless:true,timeout:15000});
try{const page=await browser.newPage();await page.goto(pathToFileURL(input).href,{waitUntil:'domcontentloaded',timeout:10000});
 const result=await page.evaluate(async()=>{const v=document.querySelector('video');if(!v)throw Error('Browser did not recognize MP4');if(v.readyState<1)await new Promise((ok,no)=>{v.onloadedmetadata=ok;v.onerror=()=>no(Error('Video decode failed'));setTimeout(()=>no(Error('Metadata timeout')),5000)});return {width:v.videoWidth,height:v.videoHeight,duration:v.duration}});
 if(!result.width||!result.height||!Number.isFinite(result.duration)||result.duration<=0)throw Error('Invalid video metadata');console.log(JSON.stringify(result));
}finally{await browser.close()}})().catch(e=>{console.error(e.message);process.exit(1)});
