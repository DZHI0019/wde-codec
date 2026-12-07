"use strict";
const $ = id => document.getElementById(id);
const buffers = { codec: null, ref: null };
const generation = { codec: 0, ref: 0 };
const busy = { codec: false, ref: false };
const ids = {
  codec: { input: "file", status: "status", progress: "progress", clear: "clearCodec" },
  ref: { input: "ref", status: "refStatus", progress: "refProgress", clear: "clearRef" },
};
let context, gainNode, sourceNode;
let position = 0, started = 0, playing = false, starting = false;
let selected = "codec", playEpoch = 0;
let displayedWave;
let refFile = null, codecFilename = null, generated = null;
let encodeEpoch = 0, encoding = false, exportEpoch = 0, exporting = false;
let demoEpoch = 0, demoLoading = false;
const message = (id, text) => {
  const el = $(id);
  el.textContent = text;
  el.setAttribute?.("data-error", String(text.includes("失败")));
};
const basename = name => name.replace(/[\\/:*?"<>|\u0000-\u001f\u007f]/g, "_").replace(/\.[^.]*$/, "") || "audio";
const profileText = ["8 kHz · 单声道 · 名义码率","20 kHz · 单声道 · 名义码率","44.1 kHz · 双声道 · 名义码率"];
function profileDetails() {
  $("profileDetails").textContent = profileText[Number($("profileChoice").value)] || profileText[2];
}
function cancelEncode(show = false) {
  const wasBusy = encoding;
  encodeEpoch++;
  encoding = false;
  $("encodeProgress").hidden = true;
  if (show && wasBusy) message("encodeStatus", "已取消编码");
}
function cancelExport() {
  exportEpoch++;
  exporting = false;
  $("exportProgress").hidden = true;
  message("exportStatus", "");
}
function cancelDemo() {
  demoEpoch++;
  demoLoading = false;
}
function fmt(s) {
  const tenth = Math.max(0, Math.floor(s * 10));
  return `${Math.floor(tenth / 600).toString().padStart(2, "0")}:${Math.floor(tenth / 10 % 60).toString().padStart(2, "0")}.${tenth % 10}`;
}
const status = (kind, text) => {
  const el = $(ids[kind].status);
  el.textContent = text;
  el.setAttribute?.("data-error", String(text.includes("失败")));
};
const playStatus = text => {
  const el = $("playStatus"); el.textContent = text;
  el.setAttribute?.("data-error", String(text.includes("失败")));
};
const volume = () => Math.min(1, Math.max(0, Number($("volume").value) || 0));
const current = () => buffers[selected];
function audio() {
  if (!context || context.state === "closed") {
    const Audio = globalThis.AudioContext || globalThis.webkitAudioContext;
    if (!Audio) throw Error("此浏览器不支持 Web Audio");
    const ctx = new Audio();
    const gain = ctx.createGain();
    gain.gain.value = volume();
    gain.connect(ctx.destination);
    context = ctx;
    gainNode = gain;
    ctx.onstatechange = () => {
      if (context === ctx && playing && ctx.state !== "running") {
        pause();
        playStatus("音频设备已暂停，请检查输出设备后重新播放");
      }
    };
  }
  return context;
}
function waveformEnvelope(channels) {
  const length = channels[0].length, count = Math.min(80, length);
  const envelope = new Float32Array(count);
  let max = 0;
  for (let i = 0; i < count; i++) {
    const start = Math.floor(i * length / count), end = Math.floor((i + 1) * length / count);
    const step = Math.max(1, Math.ceil((end - start) / 128));
    let peak = 0;
    for (const ch of channels) for (let j = start; j < end; j += step)
      peak = Math.max(peak, Math.abs(ch[j]));
    envelope[i] = peak;
    max = Math.max(max, peak);
  }
  if (max > 0) for (let i = 0; i < envelope.length; i++) envelope[i] /= max;
  return envelope;
}
function makeRecord(decoded) {
  return { rate: decoded.info.rate, channels: decoded.channels, envelope: waveformEnvelope(decoded.channels),
    duration: decoded.info.duration, audioBuffer: null };
}
function drawWaveform() {
  const record = current();
  if (record === displayedWave || typeof document.createElementNS !== "function") return;
  displayedWave = record;
  const svg = $("waveform"), bars = $("waveBars");
  bars.replaceChildren();
  svg.toggleAttribute("hidden", !record);
  $("waveEmpty").hidden = !!record;
  if (!record) return;
  const values = record.envelope, step = 640 / values.length;
  for (let i = 0; i < values.length; i++) {
    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    const height = Math.max(2, 100 * values[i]);
    rect.setAttribute("x", String(i * step + step * .18));
    rect.setAttribute("width", String(step * .64));
    rect.setAttribute("y", String((112-height)/2));
    rect.setAttribute("height", String(height));
    rect.setAttribute("rx", String(Math.min(step*.28, 2)));
    bars.appendChild(rect);
  }
}
function materialize(record, ctx) {
  if (!record.audioBuffer) {
    const data = record.channels, b = ctx.createBuffer(data.length, data[0].length, record.rate);
    data.forEach((c, i) => {
      if (typeof b.copyToChannel === "function") b.copyToChannel(c, i);
      else b.getChannelData(i).set(c);
    });
    record.audioBuffer = b;
    record.channels = null; // avoid keeping duplicate PCM once Web Audio owns the buffer
  }
  return record.audioBuffer;
}
function stopNode() {
  if (!sourceNode) return;
  sourceNode.onended = null;
  try { sourceNode.stop(); } catch {}
  try { sourceNode.disconnect(); } catch {}
  sourceNode = null;
}
function pause() {
  playEpoch++;
  if (playing && context)
    position = Math.max(0, Math.min(current()?.duration || 0, position + context.currentTime - started));
  playing = false; starting = false;
  stopNode();
  $("play").textContent = "播放";
  refresh();
}
function reset() {
  pause(); position = 0; refresh();
}
function refresh() {
  const d = current()?.duration || 0;
  const p = Math.max(0, Math.min(d, position + (playing ? context.currentTime - started : 0)));
  $("seek").max = d || 1;
  $("seek").value = p;
  $("clock").textContent = `${fmt(p)} / ${fmt(d)}`;
}
function switchSource(kind) {
  if (selected !== kind) {
    reset();
    selected = kind;
  }
  $("source").value = kind;
}
function controls() {
  if (!current()) {
    if (buffers.codec) switchSource("codec");
    else if (buffers.ref) switchSource("ref");
  }
  const ready = !!current();
  $("workspace").setAttribute?.("data-ready", String(ready));
  drawWaveform();
  for (const id of ["play", "stop", "seek"]) $(id).disabled = !ready;
  $("source").disabled = !buffers.codec && !buffers.ref;
  $("source").options[0].disabled = !buffers.codec;
  $("source").options[1].disabled = !buffers.ref;
  $("source").value = selected;
  for (const kind of ["codec", "ref"]) {
    $(ids[kind].clear).disabled = !buffers[kind] && !busy[kind];
    $(ids[kind].clear).textContent = busy[kind] ? "取消读取" : "清空";
  }
  $("workspace").setAttribute?.("data-reference", String(!!refFile));
  $("encode").disabled = !refFile || busy.ref || busy.codec || encoding || demoLoading;
  $("encode").setAttribute?.("aria-busy", String(encoding));
  $("encode").textContent = encoding ? "正在编码…" : "编码为 wdε";
  $("encodeCancel").disabled = !encoding;
  $("profileChoice").disabled = encoding || demoLoading;
  $("demo").disabled = encoding || demoLoading || busy.ref || busy.codec;
  $("downloadWde").disabled = !generated || encoding;
  $("reviewResult").disabled = !buffers.codec || busy.codec;
  $("downloadWav").disabled = !buffers.codec || exporting || busy.codec;
  $("downloadWav").setAttribute?.("aria-busy", String(exporting));
  refresh();
}
async function resumeWithTimeout(ctx) {
  let timer;
  try {
    await Promise.race([
      ctx.resume(),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(Error("音频设备未响应，请检查系统音频输出")), 8000);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}
async function play() {
  const record = current();
  if (!record) return;
  if (playing || starting) { pause(); return; }
  const epoch = ++playEpoch;
  starting = true;
  $("play").textContent = "取消启动";
  playStatus("");
  try {
    const ctx = audio();
    await resumeWithTimeout(ctx);
    if (epoch !== playEpoch || current() !== record) return;
    if (ctx.state && ctx.state !== "running") throw Error("音频设备未启动，请再次点击播放");
    const node = ctx.createBufferSource();
    node.buffer = materialize(record, ctx);
    node.connect(gainNode);
    if (position >= node.buffer.duration) position = 0;
    sourceNode = node;
    started = ctx.currentTime;
    node.onended = () => {
      if (sourceNode !== node) return;
      sourceNode = null;
      node.disconnect();
      playing = false; starting = false; position = 0;
      $("play").textContent = "播放";
      refresh();
    };
    node.start(0, position);
    playing = true; starting = false;
    $("play").textContent = "暂停";
    refresh();
  } catch (err) {
    // A rejected older resume must not stop a newer playback.
    if (epoch !== playEpoch) return;
    pause();
    playStatus(`播放失败：${err.message}`);
  }
}
function resetStats() {
  for (const id of ["bitrate", "profile", "rate", "channels", "duration", "size"])
    $(id).textContent = "—";
}
function showStats(i) {
  $("bitrate").textContent = `${i.bitrate.toFixed(1)} kb/s`;
  $("profile").textContent = `${i.profile} / 2`;
  $("rate").textContent = `${i.rate} Hz`;
  $("channels").textContent = String(i.channels);
  $("duration").textContent = `${i.duration.toFixed(3)} s`;
  $("size").textContent = `${(i.fileBytes / 1048576).toFixed(2)} MiB`;
}
function clearSource(kind) {
  const wasBusy = busy[kind];
  cancelDemo();
  cancelEncode(true);
  generation[kind]++;
  if (selected === kind) reset();
  buffers[kind] = null;
  busy[kind] = false;
  const ui = ids[kind];
  $(ui.input).value = "";
  $(ui.progress).hidden = true;
  $(ui.progress).value = 0;
  if (kind === "codec") {
    generated = null; codecFilename = null; resetStats(); cancelExport();
    message("encodeStatus", refFile ? "原音已就绪" : "等待原音 WAV");
  } else {
    refFile = null;
    if (!generated) message("encodeStatus", "等待原音 WAV");
  }
  status(kind, wasBusy ? "已取消读取" : "已清空");
  playStatus("");
  controls();
}
async function loadFile(kind, supplied = null) {
  const ui = ids[kind], file = supplied || $(ui.input).files[0];
  if (!file) return false;
  cancelEncode(true);
  const job = ++generation[kind], isCurrent = () => job === generation[kind];
  if (selected === kind) reset();
  buffers[kind] = null;
  busy[kind] = true;
  if (kind === "codec") {
    generated = null; codecFilename = null; resetStats(); cancelExport();
    message("encodeStatus", refFile ? "原音已就绪" : "等待原音 WAV");
  } else {
    refFile = null;
    if (!generated) message("encodeStatus", "正在读取原音…");
  }
  $(ui.progress).value = 0;
  $(ui.progress).hidden = false;
  status(kind, kind === "codec" ? "正在验证并解码…" : "正在读取参考 WAV…");
  playStatus("");
  controls();
  try {
    if (file.size > WDE.MAX_BYTES) throw Error("文件超过 64 MiB");
    const input = await file.arrayBuffer();
    if (!isCurrent()) return false;
    const options = { cancelled: () => !isCurrent(), progress: v => {
      if (isCurrent()) $(ui.progress).value = v;
    }};
    const decoded = kind === "codec"
      ? await WDE.decodePreview(input, options)
      : await WDE.decodeReferencePreview(input, options);
    if (!isCurrent()) return false;
    buffers[kind] = makeRecord(decoded);
    if (kind === "codec") {
      codecFilename = file.name;
      showStats(decoded.info);
      // A live reference audition should not be interrupted by a completed load.
      if (!(selected === "ref" && (playing || starting))) switchSource("codec");
    } else {
      refFile = file;
      message("encodeStatus", generated
        ? "新原音已就绪，编码后替换当前 wdε"
        : "原音已就绪，选择档位后开始");
      if (!buffers.codec) switchSource("ref");
    }
    status(kind, `${kind === "codec" ? "已就绪" : "参考音频已就绪"}：${file.name}`);
    return true;
  } catch (err) {
    if (isCurrent()) {
      status(kind, `${kind === "codec" ? "解码失败" : "参考音频失败"}：${err.message}`);
      $(ui.input).value = "";
      if (kind === "ref" && !generated) message("encodeStatus", "请重新选择原音 WAV");
    }
    return false;
  } finally {
    if (isCurrent()) {
      busy[kind] = false;
      $(ui.progress).hidden = true;
      controls();
    }
  }
}
async function encodeReference() {
  if (!refFile || busy.ref || busy.codec || encoding) return;
  const file = refFile, profile = Number($("profileChoice").value), job = ++encodeEpoch;
  const isCurrent = () => job === encodeEpoch;
  encoding = true;
  const progress = $("encodeProgress");
  progress.value = 0; progress.hidden = false;
  message("encodeStatus", "正在读取并编码 WAV…");
  controls();
  try {
    let input = await file.arrayBuffer();
    if (!isCurrent()) return;
    const result = await WDEEncoder.encodeWav(input, profile, {
      cancelled: () => !isCurrent(), progress: v => { if (isCurrent()) progress.value = .85*v; }
    });
    input = null;
    if (!isCurrent()) return;
    message("encodeStatus", "正在准备试听…");
    const decoded = await WDE.decodePreview(result.bytes, {
      cancelled: () => !isCurrent(), progress: v => { if (isCurrent()) progress.value = .85+.15*v; }
    });
    if (!isCurrent()) return;
    cancelExport();
    if (selected === "codec") reset();
    buffers.codec = makeRecord(decoded);
    codecFilename = `${basename(file.name)}-p${profile}.wdε`;
    generated = {bytes:result.bytes,name:codecFilename};
    $("file").value = "";
    showStats(result.info);
    if (!(selected === "ref" && (playing || starting))) switchSource("codec");
    status("codec", `已就绪：${codecFilename}`);
    message("encodeStatus", `已编码：档位 ${profile} · ${result.info.bitrate.toFixed(1)} kb/s`);
  } catch (err) {
    if (isCurrent()) message("encodeStatus", `编码失败：${err.message}`);
  } finally {
    if (isCurrent()) {
      encoding = false;
      progress.hidden = true;
      controls();
    }
  }
}
function download(bytes, name, type) {
  const url = URL.createObjectURL(new Blob([bytes],{type}));
  const a = document.createElement("a");
  try {
    a.href=url; a.download=name; document.body.appendChild(a); a.click();
  } finally {
    a.remove();
    setTimeout(()=>URL.revokeObjectURL(url), 1500);
  }
}
async function exportWav() {
  if (!buffers.codec || exporting || busy.codec) return;
  const record = buffers.codec, name = basename(codecFilename || "audio.wdε");
  const channels = record.channels || Array.from({length:record.audioBuffer.numberOfChannels},
    (_,i)=>record.audioBuffer.getChannelData(i));
  const job = ++exportEpoch, isCurrent = () => job === exportEpoch;
  exporting = true;
  const progress = $("exportProgress");
  progress.value=0; progress.hidden=false;
  message("exportStatus","正在生成 WAV…");
  controls();
  try {
    const bytes = await WDEEncoder.wavBytes(channels, record.rate, {
      cancelled:()=>!isCurrent(), progress:v=>{if(isCurrent())progress.value=v;}
    });
    if (!isCurrent()) return;
    download(bytes, `${name}-preview.wav`, "audio/wav");
    message("exportStatus","WAV 已生成");
  } catch(err) {
    if (isCurrent()) message("exportStatus",`导出失败：${err.message}`);
  } finally {
    if (isCurrent()) { exporting=false; progress.hidden=true; controls(); }
  }
}
async function loadDemo() {
  const job = ++demoEpoch, isCurrent = () => job === demoEpoch;
  demoLoading=true; message("encodeStatus","正在准备示例…"); controls();
  try {
    const bytes = await WDEEncoder.demoWav();
    if (!isCurrent()) return;
    const file = new File([bytes], "示例旋律.wav", {type:"audio/wav"});
    $("ref").value = "";
    const loaded = await loadFile("ref", file);
    if (!loaded || !isCurrent()) return;
    demoLoading=false; controls();
    await encodeReference();
  } catch(err) {
    if (isCurrent()) message("encodeStatus",`示例失败：${err.message}`);
  } finally {
    if (isCurrent()) {demoLoading=false;controls();}
  }
}
for (const kind of ["codec", "ref"]) {
  $(ids[kind].input).addEventListener("change", () => {
    cancelDemo();
    return loadFile(kind);
  });
  $(ids[kind].clear).addEventListener("click", () => clearSource(kind));
}
$("profileChoice").addEventListener("change", profileDetails);
$("encode").addEventListener("click", encodeReference);
$("encodeCancel").addEventListener("click", () => { cancelEncode(true); controls(); });
$("demo").addEventListener("click", loadDemo);
$("downloadWde").addEventListener("click", () => {
  if (generated) {
    try { download(generated.bytes,generated.name,"application/octet-stream"); }
    catch(err){message("encodeStatus",`下载失败：${err.message}`);}
  }
});
$("downloadWav").addEventListener("click", exportWav);
$("reviewResult").addEventListener("click", () => {
  if (!buffers.codec) return;
  switchSource("codec");
  controls();
  $("play").focus(); // explicit navigation, never automatically starts playback
});
$("source").addEventListener("change", () => {
  const kind = $("source").value;
  if (buffers[kind]) switchSource(kind);
  controls();
});
$("play").addEventListener("click", play);
$("stop").addEventListener("click", reset);
$("seek").addEventListener("input", () => {
  const resume = playing || starting, target = Number($("seek").value);
  pause();
  position = Math.max(0, Math.min(current()?.duration || 0, target || 0));
  refresh();
  if (resume) void play();
});
$("volume").addEventListener("input", () => {
  const v = volume();
  $("volumeLabel").textContent = `${Math.round(v * 100)}%`;
  if (gainNode) gainNode.gain.setTargetAtTime(v, context.currentTime, 0.03);
});
setInterval(() => { if (playing) refresh(); }, 100);
controls();
