const {pathToFileURL}=require('node:url');
const path=require('node:path');
const [runtime,entry,port]=process.argv.slice(2);
(async()=>{
 const {createServer,resolveOptions}=await import(pathToFileURL(path.join(runtime,'node_modules/@slidev/cli/dist/index.mjs')).href);
 const options=await resolveOptions({entry},'dev');
 const server=await createServer(options,{server:{host:'127.0.0.1',port:Number(port),strictPort:true},logLevel:'warn'});
 await server.listen();
 console.log('PPT-Factory loopback Slidev ready at 127.0.0.1:'+port);
 async function stop(){await server.close();process.exit(0)}
 process.on('SIGTERM',stop);process.on('SIGINT',stop);
})().catch(error=>{console.error(error);process.exit(1)});
