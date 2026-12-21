const {chromium}=require('playwright');const cases=require('./cases');
const only=process.argv[2];
(async()=>{const b=await chromium.launch();
for(const c of cases){ if(only && !c.name.startsWith(only)) continue;
 const p=await b.newPage({viewport:{width:393,height:c.h},deviceScaleFactor:1,colorScheme:c.scheme});
 await p.goto('http://localhost:8099'+c.url);await p.waitForTimeout(2500);
 await p.screenshot({path:`app_${c.name}.png`});await p.close();}
await b.close();})();
