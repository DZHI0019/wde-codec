/* WDE2 encoder + preview WAV export. No APIs, uploads, or native media codecs. */
(function (global) {
  "use strict";
  const codec = typeof module !== "undefined" ? require("./decoder.js") : global.WDE;
  const N = 256, FRAME = 516, HEAD = 21, PROFILES = [[8000,1],[20000,1],[44100,2]];
  const tick = () => new Promise(resolve => setTimeout(resolve, 0));
  const check = cancelled => { if (cancelled()) throw Error("Cancelled"); };
  const gcd = (a,b) => { while (b) [a,b] = [b,a % b]; return a; };
  const decay = Math.exp(-1);
  function i0(x) {
    let term = 1, sum = 1;
    for (let k = 1; k <= 30; k++) {
      term *= (x / (2*k)) ** 2;
      sum += term;
      if (term < sum * 1e-16) break;
    }
    return sum;
  }
  // Same Kaiser(5) finite sinc/polyphase convention as scipy.signal.resample_poly.
  // Generate the FIR once and calculate samples on demand; no full resampled copy.
  async function resampler(from, to, opts = {}) {
    const {cancelled=()=>false, progress=()=>{}, yieldEvery=16} = opts;
    if (!Number.isInteger(from)||!Number.isInteger(to)||from<8000||from>96000||to<8000||to>96000)
      throw Error("Invalid resampling rates");
    check(cancelled);
    if (from === to) { progress(1); return (source, i) => source(i); }
    const g = gcd(from,to), up = to/g, down = from/g, max = Math.max(up,down);
    const half = 10*max, h = new Float64Array(2*half+1), denom = i0(5);
    let sum = 0;
    for (let j = 0; j <= half; j++) {
      const z = j/max;
      const value = (j === 0 ? 1 : Math.sin(Math.PI*z)/(Math.PI*z)) *
        i0(5*Math.sqrt(Math.max(0,1-(j/half)**2))) / denom / max;
      h[half+j] = h[half-j] = value;
      sum += j === 0 ? value : value*2;
      if ((j & 16383) === 16383 && yieldEvery > 0) {
        progress((j+1)/(half+1)); await tick(); check(cancelled);
      }
    }
    const gain = up/sum;
    for (let j = 0; j < h.length; j++) h[j] *= gain;
    check(cancelled); progress(1);
    return (source, i, length) => {
      const center = half + i*down;
      const lo = Math.max(0, Math.ceil((center - 2*half)/up));
      const hi = Math.min(length-1, Math.floor(center/up));
      let total = 0;
      for (let k=lo, t=center-lo*up; k<=hi; k++, t-=up) total += source(k)*h[t];
      return total;
    };
  }
  function spread(v, out, scratch) {
    let acc = 0;
    for (let i = 0; i < 24; i++) { scratch[i] = acc; acc = v[i] + decay*acc; }
    acc = 0;
    for (let i = 23; i >= 0; i--) {
      out[i] = v[i] + decay*(scratch[i] + acc);
      acc = v[i] + decay*acc;
    }
  }
  function roundEven(v) {
    const base = Math.floor(v), diff = v-base;
    return diff < .5 || (diff === .5 && base % 2 === 0) ? base : base+1;
  }
  function frameEncoder(profile, rate) {
    const band = new Uint8Array(N), count = new Float64Array(24), energy = new Float64Array(24);
    const background = new Float64Array(24), scratch = new Float64Array(24), divisor = new Float64Array(24);
    const salient = new Float64Array(N), mask = new Uint8Array(N);
    const order = Array.from({length:N},(_,i)=>i);
    if (profile) {
      for(let i=0;i<N;i++){
        const f=(i+.5)*rate/(2*N);
        band[i]=Math.min(23,Math.floor(13*Math.atan(.00076*f)+3.5*Math.atan((f/7500)**2)));
        count[band[i]]++;
      }
      spread(count,divisor,scratch);
    }
    return (c,a,off) => {
      let scale=1e-12, mean=0;
      energy.fill(0); mask.fill(0);
      for(let i=0;i<N;i++){
        const v=c[i], e=v*v;
        if (!Number.isFinite(v)) throw Error("Invalid transform coefficient");
        scale=Math.max(scale,Math.abs(v));
        mean+=e;
        if(profile) energy[band[i]]+=e;
      }
      mean /= N;
      if(profile){
        spread(energy,background,scratch);
        for(let b=0;b<24;b++) background[b]/=Math.max(divisor[b],1);
        for(let i=0;i<N;i++){
          const e=c[i]*c[i];
          salient[i]=Math.log1p(e/(background[band[i]]+mean*.08+1e-15))+.25*Math.log1p(e/(mean+1e-15));
          order[i]=i;
        }
        order.sort((x,y)=>salient[x]-salient[y] || x-y);
        for(let j=N-64;j<N;j++) mask[order[j]]=1;
      }
      if(scale>1e6) throw Error("Frame scale out of range");
      const d=new DataView(a.buffer,a.byteOffset+off,FRAME);
      d.setFloat32(0,scale,true);
      if(profile) for(let i=0;i<N;i++) if(mask[i]) a[off+4+(i>>3)]|=1<<(7-(i&7));
      let cursor=off+(profile?36:4), weak=0, register=0, used=0;
      for(let i=0;i<N;i++){
        const marked=mask[i]!==0;
        const width=profile===0?16:profile===1?(marked?8:weak++<64?18:17):(marked?3:19);
        const lim=(1<<(width-1))-1, value=c[i]*(marked?(profile===1?.45:.35):1);
        const q=Math.max(-lim,Math.min(lim,roundEven(value/scale*lim)))+lim;
        register=(register<<width)|q; used+=width;
        while(used>=8){
          used-=8; a[cursor++]=(register>>>used)&255;
          register&=(1<<used)-1;
        }
      }
      if(used || cursor!==off+FRAME) throw Error("Internal coefficient allocation mismatch");
    };
  }
  async function encodePCM(raw, profile, options = {}) {
    const {progress=()=>{}, cancelled=()=>false, yieldEvery=16} = options;
    if (!Number.isInteger(profile) || !PROFILES[profile]) throw Error("Unknown profile");
    const {rate:from} = raw.info || {}, channels=raw.channels;
    const length=channels?.[0]?.length;
    if (!Number.isInteger(from) || from<8000 || from>96000 || !length ||
      ![1,2].includes(channels.length) || channels.some(c=>c.length!==length) ||
      length>from*codec.MAX_SECONDS) throw Error("Unsupported source audio dimensions");
    // decodeReferenceRaw already checked every source sample. This entry point also
    // accepts generated PCM and independently bounds it, including non-finite values.
    for(const ch of channels) for(let i=0;i<length;i++){
      if(!Number.isFinite(ch[i]) || Math.abs(ch[i])>1.01) throw Error("Invalid PCM sample");
      if ((i&262143)===262143 && yieldEvery>0) { check(cancelled); await tick(); }
    }
    check(cancelled);
    const [rate,ch]=PROFILES[profile], samples=Math.ceil(length*rate/from);
    const frames=Math.ceil(samples/N)+1, size=HEAD+frames*ch*FRAME;
    if(size>codec.MAX_BYTES || samples>rate*codec.MAX_SECONDS) throw Error("Output exceeds WDE2 limit");
    const out=new Uint8Array(size), d=new DataView(out.buffer);
    out.set([87,68,69,50]); d.setUint8(4,profile); d.setUint32(5,rate,true);
    d.setUint32(9,ch,true); d.setBigUint64(13,BigInt(samples),true);
    const resample=await resampler(from,rate,{cancelled,yieldEvery,progress:v=>progress(.04*v)});
    const sources=ch===1 && channels.length===2
      ? [i=>(channels[0][i]+channels[1][i])*.5]
      : Array.from({length:ch},(_,j)=>i=>channels[Math.min(j,channels.length-1)][i]);
    const rolling=Array.from({length:ch},()=>new Float64Array(2*N));
    const forward=codec.createForwardMDCT(), pack=frameEncoder(profile,rate);
    let off=HEAD;
    for(let f=0;f<frames;f++){
      check(cancelled);
      for(let c=0;c<ch;c++){
        // A mono source mapped to stereo has identical channel-frames.
        if(c===1 && channels.length===1){out.copyWithin(off,off-FRAME,off);off+=FRAME;continue;}
        const block=rolling[c], base=f*N;
        block.copyWithin(0,N); block.fill(0,N);
        for(let j=0;j<N && base+j<samples;j++) block[N+j]=resample(sources[c],base+j,length);
        pack(forward(block),out,off); off+=FRAME;
      }
      if(yieldEvery>0 && (f+1)%yieldEvery===0 && f+1<frames){
        progress(.04+.96*(f+1)/frames); await tick();
      }
    }
    check(cancelled); progress(1);
    return {bytes:out,info:codec.parseHeader(out)};
  }
  async function encodeWav(input, profile, options={}) {
    if (!Number.isInteger(profile) || !PROFILES[profile]) throw Error("Unknown profile");
    const progress=options.progress || (()=>{});
    const raw=await codec.decodeReferenceRaw(input,{...options,progress:p=>progress(.12*p)});
    return encodePCM(raw,profile,{...options,progress:p=>progress(.12+.88*p)});
  }
  // The exported PCM16 WAV contains exactly the prepared preview samples before
  // the independent player volume slider. No unfiltered playback path is added.
  async function wavBytes(channels, rate, options={}) {
    const {progress=()=>{},cancelled=()=>false,yieldEvery=16}=options;
    const length=channels?.[0]?.length, n=channels?.length;
    if (!Number.isInteger(rate)||rate<8000||rate>96000||![1,2].includes(n)||
        !length||length>rate*codec.MAX_SECONDS||channels.some(c=>c.length!==length))
      throw Error("Invalid WAV dimensions");
    const bytes=length*n*2, out=new Uint8Array(44+bytes), d=new DataView(out.buffer);
    const id=(off,s)=>{for(let i=0;i<s.length;i++)out[off+i]=s.charCodeAt(i);};
    id(0,"RIFF");d.setUint32(4,36+bytes,true);id(8,"WAVE");id(12,"fmt ");
    d.setUint32(16,16,true);d.setUint16(20,1,true);d.setUint16(22,n,true);
    d.setUint32(24,rate,true);d.setUint32(28,rate*n*2,true);
    d.setUint16(32,n*2,true);d.setUint16(34,16,true);id(36,"data");d.setUint32(40,bytes,true);
    let off=44;
    for(let start=0;start<length;start+=65536){
      check(cancelled);const end=Math.min(length,start+65536);
      for(let i=start;i<end;i++) for(const channel of channels){
        const x=channel[i];if(!Number.isFinite(x))throw Error("Invalid audio sample");
        d.setInt16(off,Math.max(-32768,Math.min(32767,roundEven(x*32768))),true);off+=2;
      }
      progress(end/length); if(yieldEvery>0 && end<length) await tick();
    }
    check(cancelled);return out;
  }
  async function demoWav() {
    const rate=44100, notes=[60,64,67,72,69,65,62,67], half=rate/2;
    const left=new Float32Array(half*notes.length),right=new Float32Array(left.length);
    for(let i=0;i<notes.length;i++){
      const f=440*2**((notes[i]-69)/12);
      for(let j=0;j<half;j++){
        const t=j/rate,e=Math.sin(Math.PI*j/half)**2;
        const x=e*(.025*Math.sin(2*Math.PI*f*t)+.008*Math.sin(4*Math.PI*f*t));
        left[i*half+j]=x;right[i*half+j]=x*.94;
      }
    }
    return wavBytes([left,right],rate);
  }
  const api={encodePCM,encodeWav,wavBytes,demoWav,resampler};
  global.WDEEncoder=api;
  if(typeof module!=="undefined") module.exports=api;
})(typeof globalThis!=="undefined"?globalThis:this);
