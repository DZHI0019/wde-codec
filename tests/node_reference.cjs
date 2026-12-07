const fs=require("node:fs"), WDE=require("../src/wde/player/decoder.js");
(async()=>{
  const out=[];
  for(const path of process.argv.slice(2)){
    const file=fs.readFileSync(path), raw=await WDE.decodeReferenceRaw(file,{yieldEvery:0});
    const preview=await WDE.decodeReferencePreview(file,{yieldEvery:0});
    let peak=0,sum=0,n=0;
    for(const c of preview.channels) for(const v of c){
      peak=Math.max(peak,Math.abs(v));sum+=v*v;n++;
    }
    out.push({info:raw.info,channels:raw.channels.map(c=>Array.from(c)),peak,rms:Math.sqrt(sum/n)});
  }
  console.log(JSON.stringify(out));
})().catch(e=>{console.error(e);process.exitCode=1;});
