// Runs the page's ADB client against a simulated adbd. usage: ADBKEY=... node test.mjs <url printed by server.mjs>
import crypto from'node:crypto';import fs from'node:fs';import assert from'node:assert';import{Adb}from'./adb.js';
const url=process.argv[2],base=url.split('/?')[0],q='?'+url.split('?')[1];
const post=(p,b)=>fetch(base+p+q,{method:'POST',body:b});
const api={sign:async t=>new Uint8Array(await(await post('/sign',t)).arrayBuffer()),pubkey:async()=>new Uint8Array(await(await post('/pubkey')).arrayBuffer())};
const pub=crypto.createPublicKey(fs.readFileSync(process.env.ADBKEY));
const N=s=>Buffer.from(s).readUInt32LE();
function fake(known){ // adbd: known=true accepts the signature, false needs the public key
  let inq=[],wait=[],hdr=null;const tok=crypto.randomBytes(20),sent=[];
  const give=b=>{inq.push(b);wait.shift()?.()};
  const msg=(c,a,b,d=Buffer.alloc(0))=>{const h=Buffer.alloc(24);[N(c),a,b,d.length,d.reduce((s,x)=>s+x,0),(N(c)^0xffffffff)>>>0].forEach((v,i)=>h.writeUInt32LE(v,i*4));give(h);if(d.length)give(Buffer.from(d))};
  const on=(c,a0,a1,d)=>{sent.push(c+a0);
    if(c==='CNXN')msg('AUTH',1,0,tok);
    if(c==='AUTH'&&a0===2){const der=Buffer.concat([Buffer.from('3021300906052b0e03021a05000414','hex'),tok]);
      assert(crypto.publicDecrypt({key:pub,padding:crypto.constants.RSA_PKCS1_PADDING},d).equals(der),'signature');
      known?msg('CNXN',0x01000001,4096,Buffer.from('device::ro.product.model=FAKE;\0')):msg('AUTH',1,0,crypto.randomBytes(20));}
    if(c==='AUTH'&&a0===3){assert.equal(d.at(-1),0);msg('CNXN',0x01000001,4096,Buffer.from('device::ro.product.model=FAKE;\0'))}
    if(c==='OPEN'){assert.equal(d.toString(),'tcpip:5555\0');msg('OKAY',7,1);msg('WRTE',7,1,Buffer.from('restarting in TCP mode port: 5555\n'));msg('CLSE',7,1)}};
  const alt={interfaceClass:255,interfaceSubclass:66,interfaceProtocol:1,endpoints:[{direction:'in',type:'bulk',endpointNumber:1,packetSize:512},{direction:'out',type:'bulk',endpointNumber:2,packetSize:512}]};
  let busy=3;return{sent,open(){},async close(){},async releaseInterface(){},async reset(){},async claimInterface(){if(busy-->0)throw new Error('busy')},configuration:{interfaces:[{interfaceNumber:0,alternates:[alt]}]},
    async transferOut(_,b){b=Buffer.from(b);if(!b.length)return{status:'ok'};
      if(!hdr){hdr=b;assert.equal(b.length,24)}else{const h=hdr;hdr=null;on(h.toString('latin1',0,4),h.readUInt32LE(4),h.readUInt32LE(8),b);return{status:'ok'}}
      if(hdr.readUInt32LE(12)===0){const h=hdr;hdr=null;on(h.toString('latin1',0,4),h.readUInt32LE(4),h.readUInt32LE(8),Buffer.alloc(0))}return{status:'ok'}},
    async transferIn(_,n){while(!inq.length)await new Promise(r=>wait.push(r));let b=inq.shift();if(b.length>n){inq.unshift(b.subarray(n));b=b.subarray(0,n)}return{status:'ok',data:new DataView(b.buffer,b.byteOffset,b.length)}}};
}
for(const known of[true,false]){const f=fake(known),a=new Adb(f,api,()=>{});a.wait=5;
  assert.match(await a.start(),/model=FAKE/);assert.match(await a.service('tcpip:5555'),/5555/);console.log('PASS known='+known,f.sent.join(' '))}
assert.equal((await fetch(base+'/sign',{method:'POST',body:new Uint8Array(20)})).status,403);console.log('PASS token required');
