const fs=require('node:fs');
const recommender=require('../../web/catalog/recommend.js');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const result=input.requests.map(request=>{try{return {result:recommender.rank(input.records,request,input.policy)};}catch(error){return {error:error.message};}});
process.stdout.write(JSON.stringify(result));
