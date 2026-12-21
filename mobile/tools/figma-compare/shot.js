const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();
for(const th of ['light','dark']){
 const p=await b.newPage({viewport:{width:393,height:852},deviceScaleFactor:1,colorScheme:th});
 await p.goto(`http://localhost:8099/chat?theme=${th}&inset=48`);await p.waitForTimeout(2500);
 await p.screenshot({path:`app_${th}.png`});await p.close();}
await b.close();})();
