// Minimal ADB-over-WebUSB client for enabling `adb tcpip 5555` on a headset plugged into an unrooted
// phone. Android often keeps the USB interfaces busy; a USB reset frees them. Signing happens in server.mjs; the private key never reaches the page.
const C={CNXN:0x4e584e43,AUTH:0x48545541,OPEN:0x4e45504f,OKAY:0x59414b4f,CLSE:0x45534c43,WRTE:0x45545257};
const enc=new TextEncoder(),dec=new TextDecoder();
export class Adb{
  constructor(dev,api,log){this.d=dev;this.api=api;this.log=log;}
  async start(){
    await this.d.open();
    if(!this.d.configuration)await this.d.selectConfiguration(1);
    let hit;
    for(const i of this.d.configuration.interfaces)for(const a of i.alternates)
      if(a.interfaceClass===0xff&&a.interfaceSubclass===0x42&&a.interfaceProtocol===1)hit={i,a};
    if(!hit)throw new Error('No ADB interface: USB Debug is off on the headset.');
    for(let n=1;;n++){
      try{await this.d.claimInterface(hit.i.interfaceNumber);break;}
      catch(e){
        if(n===2){this.log('The USB interface is busy, resetting USB...');
          try{await this.d.reset();}catch(x){this.log('USB reset refused: '+x.message);}}
        if(n>=8){await this.d.close().catch(()=>{});throw e;}
        await new Promise(r=>setTimeout(r,this.wait??1500));
      }
    }
    this.log('ADB interface claimed.');
    const ep=x=>hit.a.endpoints.find(e=>e.direction===x&&e.type==='bulk');
    this.in=ep('in').endpointNumber;this.out=ep('out').endpointNumber;this.ps=ep('out').packetSize;
    await this.send(C.CNXN,0x01000000,4096,enc.encode('host::\0'));
    let signed=false,offered=false;
    for(;;){
      const m=await this.recv();
      if(m.cmd===C.CNXN)return dec.decode(m.data).replace(/\0/g,'');
      if(m.cmd!==C.AUTH||m.a0!==1)continue;
      if(!signed){signed=true;await this.send(C.AUTH,2,0,await this.api.sign(m.data));}
      else if(!offered){offered=true;this.log('Accept the debugging prompt in the headset (Always allow).');
        const k=await this.api.pubkey(),b=new Uint8Array(k.length+1);b.set(k);await this.send(C.AUTH,3,0,b);}
    }
  }
  async service(name){
    await this.send(C.OPEN,1,0,enc.encode(name+'\0'));
    let out='';
    for(;;){
      const m=await this.recv();
      if(m.a1!==1)continue;
      if(m.cmd===C.WRTE){out+=dec.decode(m.data);await this.send(C.OKAY,1,m.a0);}
      else if(m.cmd===C.CLSE){try{await this.send(C.CLSE,1,m.a0);}catch{}return out;}
    }
  }
  async send(cmd,a0,a1,data=new Uint8Array()){
    const h=new DataView(new ArrayBuffer(24));
    [cmd,a0,a1,data.length,data.reduce((s,x)=>s+x,0),(cmd^0xffffffff)>>>0].forEach((v,i)=>h.setUint32(i*4,v,true));
    await this.xfer(new Uint8Array(h.buffer));
    if(data.length){await this.xfer(data);if(data.length%this.ps===0)await this.xfer(new Uint8Array());}
  }
  async xfer(b){const r=await this.d.transferOut(this.out,b);if(r.status!=='ok')throw new Error('USB write: '+r.status);}
  async read(n){
    const b=new Uint8Array(n);let o=0;
    while(o<n){const r=await this.d.transferIn(this.in,n-o);if(r.status!=='ok')throw new Error('USB read: '+r.status);
      b.set(new Uint8Array(r.data.buffer,r.data.byteOffset,r.data.byteLength),o);o+=r.data.byteLength;}
    return b;
  }
  async recv(){
    const v=new DataView((await this.read(24)).buffer),[cmd,a0,a1,len,,mg]=[0,4,8,12,16,20].map(i=>v.getUint32(i,true));
    if(((cmd^0xffffffff)>>>0)!==mg)throw new Error('Bad ADB header');
    return{cmd,a0,a1,data:len?await this.read(len):new Uint8Array()};
  }
}
