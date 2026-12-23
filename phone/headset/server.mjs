// Serves the WebUSB page on 127.0.0.1 and signs ADB auth tokens with the adb key. First line printed: the URL.
import http from 'node:http';import fs from 'node:fs';import crypto from 'node:crypto';import{spawnSync}from'node:child_process';
const dir=import.meta.dirname,PORT=+(process.env.PORT||8799),KEY=process.env.ADBKEY||process.env.HOME+'/.android/adbkey';
const token=crypto.randomBytes(16).toString('hex');
function sign(t){const r=spawnSync('openssl',['pkeyutl','-sign','-inkey',KEY,'-pkeyopt','rsa_padding_mode:pkcs1','-pkeyopt','digest:sha1'],{input:t});
  if(r.status)throw new Error(String(r.stderr));return r.stdout;}
http.createServer(async(q,s)=>{
  const u=new URL(q.url,'http://x'),end=(c,b,t='text/plain')=>{s.writeHead(c,{'content-type':t,'cache-control':'no-store','referrer-policy':'no-referrer'});s.end(b)};
  if(q.headers.host!==`localhost:${PORT}`)return end(403,'host');
  if(q.method==='GET'&&u.pathname==='/adb.js')return end(200,fs.readFileSync(dir+'/adb.js'),'text/javascript');
  if(u.searchParams.get('k')!==token)return end(403,'token');
  if(q.method==='GET'&&u.pathname==='/')return end(200,fs.readFileSync(dir+'/index.html'),'text/html; charset=utf-8');
  if(q.method!=='POST')return end(404,'');
  let b=[],n=0;for await(const c of q){n+=c.length;if(n>4096)return end(413,'');b.push(c)}b=Buffer.concat(b);
  try{
    if(u.pathname==='/log'){console.log(new Date().toISOString().slice(11,19),JSON.stringify(b.toString()));return end(200,'')}
    if(u.pathname==='/sign')return b.length===20?end(200,sign(b),'application/octet-stream'):end(400,'');
    if(u.pathname==='/pubkey')return end(200,fs.readFileSync(KEY+'.pub','utf8').trim());
    end(404,'');
  }catch(e){console.log('ERR',e.message);end(500,'')}
}).listen(PORT,'127.0.0.1',()=>console.log(`http://localhost:${PORT}/?k=${token}`));
