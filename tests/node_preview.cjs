const assert = require("node:assert/strict"), fs = require("node:fs");
const WDE = require("../src/wde/player/decoder.js");
(async () => {
  const bytes = fs.readFileSync(process.argv[2]);
  const a = await WDE.decodeRaw(bytes, {yieldEvery:0});
  const before = a.channels.map(ch=>ch.slice());
  const sync = WDE.safePreview(a);
  assert.deepEqual(a.channels,before,"preview must not mutate raw values");
  const values = [];
  const preview = await WDE.decodePreview(bytes,{yieldEvery:0,progress:v=>values.push(v)});
  let peak=0,sum=0,n=0,diff=0;
  for(let j=0;j<preview.channels.length;j++){
    const c=preview.channels[j];
    assert(c instanceof Float32Array);
    assert.equal(c.length,a.info.samples);
    for(let i=0;i<c.length;i++){
      assert(Number.isFinite(c[i]));
      peak=Math.max(peak,Math.abs(c[i]));sum+=c[i]*c[i];n++;
      diff=Math.max(diff,Math.abs(c[i]-sync[j][i]));
    }
  }
  assert(peak<=10**(-18/20)+1e-7);
  assert(Math.sqrt(sum/n)<=10**(-30/20)+1e-7);
  assert(diff<2e-7,"Float32 preview should closely match Float64-based preview");
  assert.equal(values[0],0);assert.equal(values.at(-1),1);
  assert(values.every((v,i)=>i===0||v>=values[i-1]));
  let cancel=false;
  await assert.rejects(WDE.decodePreview(bytes,{yieldEvery:1,cancelled:()=>cancel,
    progress:v=>{if(v>0.02)cancel=true;}}),/Cancelled/);
  const both=await Promise.all([WDE.decodeRaw(bytes,{yieldEvery:7}),WDE.decodeRaw(bytes,{yieldEvery:11})]);
  assert.deepEqual(both[0].channels,both[1].channels);
  console.log("Preview/FFT/cancellation checks: PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});
