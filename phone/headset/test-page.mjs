// Runs index.html's script against a fake WebUSB headset: what it does on its own and when it lets go.
import fs from'node:fs';import assert from'node:assert';import{Adb}from'./adb.js';
const page=fs.readFileSync(import.meta.dirname+'/index.html','utf8')
  .match(/<script type="module">([\s\S]*?)<\/script>/)[1].replace(/^import .*$/m,'');
const AsyncFunction=(async()=>{}).constructor;
const settle=()=>new Promise(r=>setTimeout(r,50));

function headset(mode){ // 'ok' answers, 'broken' fails on the first read, 'silent' never answers
  const n=s=>Buffer.from(s).readUInt32LE(),inq=[],h={mode,claims:0,closes:0,reply:'restarting in TCP mode port: 5555\n'};
  const msg=(c,a,b,d=Buffer.alloc(0))=>{const x=Buffer.alloc(24);
    [n(c),a,b,d.length,0,(n(c)^0xffffffff)>>>0].forEach((v,i)=>x.writeUInt32LE(v,i*4));inq.push(x);if(d.length)inq.push(d)};
  const alt={interfaceClass:255,interfaceSubclass:66,interfaceProtocol:1,endpoints:[
    {direction:'in',type:'bulk',endpointNumber:1,packetSize:512},{direction:'out',type:'bulk',endpointNumber:2,packetSize:512}]};
  h.device={manufacturerName:'Fake',productName:'Headset',configuration:{interfaces:[{interfaceNumber:0,alternates:[alt]}]},
    configurations:[{interfaces:[{alternates:[alt]}]}],
    async open(){},async claimInterface(){h.claims++},async close(){h.closes++;inq.length=0},
    async transferOut(_,b){const c=Buffer.from(b).toString('latin1',0,4);
      if(c==='CNXN')msg('CNXN',1,4096,Buffer.from('device::fake\0'));
      if(c==='OPEN'){msg('OKAY',7,1);msg('WRTE',7,1,Buffer.from(h.reply));msg('CLSE',7,1)}
      return{status:'ok'}},
    async transferIn(){if(h.mode==='broken')return{status:'stall'};if(h.mode==='silent')await new Promise(()=>{});
      const b=inq.shift();return{status:'ok',data:new DataView(b.buffer,b.byteOffset,b.length)}}};
  return h;
}

async function open(mode,allowed=true){ // the page, by default with a headset Chrome already allowed
  const h=headset(mode),els={l:{textContent:''},c:{},a:{}},on={};h.picked=0;h.server=true;
  const usb={getDevices:async()=>allowed?[h.device]:[],requestDevice:async()=>{h.picked++;return h.device},
    addEventListener:(k,f)=>on[k]=f};
  const fetch=async()=>{if(!h.server)throw new TypeError('Failed to fetch');return{ok:true}};
  await new AsyncFunction('Adb','document','location','navigator','fetch',page)(
    Adb,{getElementById:i=>els[i]},{search:'?k=t'},{usb},fetch);
  await settle();
  return Object.assign(h,{els,replug:async()=>{await on.connect();await settle()},log:()=>els.l.textContent});
}

let p=await open('ok');
assert.match(p.log(),/Reply: restarting in TCP mode/);
assert.equal(p.closes,1,'releases the headset after success');
p.server=false;await p.replug(); // headset-link has stopped the server, adbd came back on USB
assert.equal(p.claims,1,'leaves the headset alone after success');
assert.doesNotMatch(p.log(),/ERROR/);
console.log('PASS done');

p=await open('broken');
assert.match(p.log(),/ERROR/);
assert.equal(p.closes,1,'releases the headset after a failure');
p.mode='ok';await p.replug();
assert.match(p.log(),/Reply: restarting in TCP mode/);
console.log('PASS retry');

p=await open('silent');
p.els.c.onclick();p.els.a.onclick();await settle();
assert.equal(p.picked,0);
assert.equal(p.log().match(/Still busy/g)?.length,2,'says why a tap does nothing');
console.log('PASS busy');

p=await open('ok',false);
assert.equal(p.claims,0,'a headset not allowed yet waits for the tap');
await p.els.c.onclick();await settle();
assert.equal(p.picked,1);
assert.match(p.log(),/Reply: restarting in TCP mode/);
console.log('PASS button');

p=await open('ok',false);
p.reply='error: closed\n';
await p.els.c.onclick();await p.els.c.onclick();await settle();
assert.equal(p.claims,2,'a refusal is not success: it can be tried again');
console.log('PASS refused');

p=await open('silent');
await p.replug();
assert.doesNotMatch(p.log(),/Still busy/);
console.log('PASS quiet replug');
