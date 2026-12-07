const fs=require("node:fs"), assert=require("node:assert/strict");
const WDE=require("../src/wde/player/decoder.js"), Encoder=require("../src/wde/player/encoder.js");
(async()=>{
  switch(process.argv[2]){
    case "encode": {
      const result=await Encoder.encodeWav(fs.readFileSync(process.argv[3]),Number(process.argv[4]),{yieldEvery:0});
      fs.writeFileSync(process.argv[5],result.bytes);
      console.log(JSON.stringify(result.info)); break;
    }
    case "preview": {
      const result=await WDE.decodePreview(fs.readFileSync(process.argv[3]),{yieldEvery:0});
      fs.writeFileSync(process.argv[4],await Encoder.wavBytes(result.channels,result.info.rate,{yieldEvery:0}));break;
    }
    case "resample": {
      const rate=Number(process.argv[3]), dest=Number(process.argv[4]);
      const x=Float64Array.from(JSON.parse(fs.readFileSync(process.argv[5],"utf8")));
      const fn=await Encoder.resampler(rate,dest,{yieldEvery:0});
      const y=Array.from({length:Math.ceil(x.length*dest/rate)},(_,i)=>fn(j=>x[j],i,x.length));
      console.log(JSON.stringify(y)); break;
    }
    case "checks": {
      const transform=WDE.createForwardMDCT();
      for(const signal of [new Float64Array(512),Float64Array.from({length:512},(_,i)=>i===200?1:0),
        Float64Array.from({length:512},(_,i)=>.1*Math.sin(i*.213)+.3*Math.cos(i*.711))]){
        const y=transform(signal);
        for(let k=0;k<256;k++){
          let direct=0;
          for(let j=0;j<512;j++)direct+=signal[j]*Math.sin(Math.PI*(j+.5)/512)*
            Math.sqrt(2/256)*Math.cos(Math.PI/256*(j+.5+128)*(k+.5));
          assert.ok(Math.abs(y[k]-direct)<2e-12,`MDCT coefficient ${k}: ${y[k]} vs ${direct}`);
        }
      }
      const demo=await Encoder.demoWav();
      let cancelled=false, ticks=0;
      await assert.rejects(Encoder.encodeWav(demo,2,{
        progress:v=>{if(v>.25){cancelled=true;ticks++;}},cancelled:()=>cancelled,yieldEvery:1
      }),/Cancelled/);
      assert.ok(ticks>0);
      await assert.rejects(Encoder.encodeWav(demo,3),/Unknown profile/);
      const input={info:{rate:8000},channels:[new Float32Array([0,NaN])]};
      await assert.rejects(Encoder.encodePCM(input,1),/Invalid PCM/);
      await assert.rejects(Encoder.encodePCM({info:{rate:7999},channels:[new Float32Array([0])]},0),/dimensions/);
      await assert.rejects(Encoder.wavBytes([Float32Array.of(0)],8000,{cancelled:()=>true}),/Cancelled/);
      const silence=await Encoder.encodePCM({info:{rate:8000},channels:[new Float32Array(513)]},2,{yieldEvery:0});
      const decoded=await WDE.decodeRaw(silence.bytes,{yieldEvery:0});
      assert.ok(decoded.channels.every(c=>c.every(x=>x===0)));
      console.log("MDCT, input bounds, cancellation, silence: PASS");break;
    }
    default:throw new Error("Unknown test subcommand");
  }
})().catch(e=>{console.error(e);process.exitCode=1});
