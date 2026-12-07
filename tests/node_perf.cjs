/* Local-only performance check; Node timings are not browser playback evidence. */
const fs = require("node:fs"), {performance} = require("node:perf_hooks");
const WDE = require("../src/wde/player/decoder.js");
(async()=>{
  const input=fs.readFileSync(process.argv[2]);
  const preview=process.argv.includes("--preview");
  const start=performance.now();
  const result=await (preview ? WDE.decodePreview : WDE.decodeRaw)(input,{yieldEvery:0});
  const seconds=(performance.now()-start)/1000;
  let peak=0,sum=0,n=0;
  for(const c of result.channels)for(let i=0;i<c.length;i++){
    const v=c[i]; peak=Math.max(peak,Math.abs(v));sum+=v*v;n++;
  }
  const mem=process.memoryUsage();
  console.log(JSON.stringify({profile:result.info.profile,duration_s:result.info.duration,
    mode:preview?"preview-f32":"raw-f64",seconds,peak,rms:Math.sqrt(sum/n),
    process_rss_mib:mem.rss/1048576,arrayBuffers_mib:mem.arrayBuffers/1048576},null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});
