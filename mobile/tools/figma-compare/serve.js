const http=require('http'),https=require('https'),fs=require('fs'),path=require('path');
const root=path.join(__dirname,'../../dist');
const types={'.html':'text/html','.js':'application/javascript','.css':'text/css','.png':'image/png','.ico':'image/x-icon','.ttf':'font/ttf','.json':'application/json'};
// /v1/* сұрауларын тірі API-ға жібереді (браузер CORS-ын айналып өту үшін, тек тексеру құралы).
const API=process.env.API_PROXY||'halal-mobile-api-test-aemuxkh4bq-uc.a.run.app';
http.createServer((q,r)=>{
  if(q.url.startsWith('/v1/')){
    https.get({host:API,path:q.url,headers:{accept:'application/json'}},(u)=>{r.writeHead(u.statusCode,{'content-type':'application/json'});u.pipe(r);}).on('error',()=>{r.writeHead(502);r.end('{}');});
    return;
  }
  let p=decodeURIComponent(q.url.split('?')[0]);let f=path.join(root,p);if(!fs.existsSync(f)||fs.statSync(f).isDirectory())f=path.join(root,'index.html');r.writeHead(200,{'content-type':types[path.extname(f)]||'application/octet-stream'});fs.createReadStream(f).pipe(r);
}).listen(8099);
