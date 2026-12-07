/* UI state-machine test with explicit fake DOM and Web Audio, not browser rendering. */
const fs = require("node:fs"),
  assert = require("node:assert/strict");
class Element {
  constructor() {
    this.events = {};
    this.value = "";
    this.disabled = false;
    this.textContent = "";
    this.options = [{}, {}];
    this.files = [];
    this.hidden = false;
  }
  addEventListener(t, cb) {
    this.events[t] = cb;
  }
  async emit(t) {
    await this.events[t]?.();
  }
}
const elements = new Map();
global.document = {
  getElementById(id) {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  },
};
const el = (id) => document.getElementById(id);
el("volume").value = "0.15";
el("source").value = "codec";
let starts = 0, stops = 0, pendingResume = null, deferResume = false;
class Buffer {
  constructor(n, size, rate) {
    this.numberOfChannels = n;
    this.length = size;
    this.sampleRate = rate;
    this.duration = size / rate;
    this.data = Array.from({ length: n }, () => new Float32Array(size));
  }
  copyToChannel(c, i) {
    this.data[i].set(c);
  }
  getChannelData(i) {
    return this.data[i];
  }
}
class AudioContext {
  constructor() {
    this.currentTime = 0;
    this.destination = {};
  }
  createGain() {
    return {
      gain: {
        value: 1,
        setTargetAtTime(v) {
          this.value = v;
        },
      },
      connect() {},
    };
  }
  createBiquadFilter() {
    return { frequency: { value: 0 }, Q: { value: 0 }, connect() {} };
  }
  createBuffer(n, l, r) {
    return new Buffer(n, l, r);
  }
  createBufferSource() {
    return {
      connect() {},
      disconnect() {},
      start() {
        starts++;
      },
      stop() {
        stops++;
      },
      onended: null,
    };
  }
  async resume() { if (deferResume) return new Promise((resolve,reject)=>{pendingResume={resolve,reject};}); }
  async decodeAudioData() {
    return new Buffer(1, 8000, 8000);
  }
}
global.AudioContext = AudioContext;
global.setInterval = () => 0;
global.WDE = require("../src/wde/player/decoder.js");
global.WDEEncoder = require("../src/wde/player/encoder.js");
el("profileChoice").value = "2";
require("../src/wde/player/app.js");
const file = (name, data) => ({
  name,
  size: data.length,
  arrayBuffer: async () =>
    data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength),
});
(async () => {
  const valid = fs.readFileSync(process.argv[2]);
  const first = file("old.wav", wavFixture());
  let release;
  first.arrayBuffer = () => new Promise(resolve => { release = resolve; });
  el("ref").files = [first];
  const old = el("ref").emit("change");
  el("ref").files = [file("new.wav", wavFixture())];
  await el("ref").emit("change");
  release(wavFixture().buffer);
  await old;
  assert.match(el("refStatus").textContent, /new.wav/);
  assert.equal(el("play").disabled, false);
  assert.equal(el("source").value, "ref");
  el("file").files = [file("demo.wdε", valid)];
  await el("file").emit("change");
  assert.match(el("status").textContent, /已就绪/);
  assert.equal(starts, 0);
  assert.equal(el("play").disabled, false);
  assert.match(el("bitrate").textContent, /kb\/s/);
  await el("play").emit("click");
  assert.equal(el("play").textContent, "暂停");
  assert.equal(starts, 1);
  await el("play").emit("click");
  assert.equal(el("play").textContent, "播放");
  assert.equal(stops, 1);
  el("seek").value = "0.1";
  await el("seek").emit("input");
  assert.equal(Number(el("seek").value), 0.1);
  await el("stop").emit("click");
  assert.equal(Number(el("seek").value), 0);
  el("ref").files = [file("ref.wav", wavFixture())];
  await el("ref").emit("change");
  assert.equal(el("source").options[1].disabled, false);
  el("source").value = "ref";
  await el("source").emit("change");
  await el("play").emit("click");
  assert.equal(starts, 2);
  el("source").value = "codec";
  await el("source").emit("change");
  assert.equal(el("play").textContent, "播放");
  el("volume").value = "0.2";
  await el("volume").emit("input");
  assert.equal(el("volumeLabel").textContent, "20%");
  el("file").files = [file("bad.wdε", BufferFrom([1, 2, 3]))];
  await el("file").emit("change");
  assert.match(el("status").textContent, /解码失败/);
  assert.equal(el("play").disabled, false); // reference remains usable
  assert.equal(el("source").value, "ref");
  el("ref").files = [file("not-wav.wav", BufferFrom([1, 2, 3]))];
  await el("ref").emit("change");
  assert.match(el("refStatus").textContent, /参考音频失败/);
  assert.equal(el("play").disabled, true);
  const pending = file("late.wdε", valid);
  let releaseCodec;
  pending.arrayBuffer = () => new Promise(resolve=>{releaseCodec=resolve;});
  el("file").files=[pending];
  const unfinished=el("file").emit("change");
  assert.equal(el("clearCodec").textContent,"取消读取");
  await el("clearCodec").emit("click");
  releaseCodec(valid.buffer.slice(valid.byteOffset,valid.byteOffset+valid.byteLength));
  await unfinished;
  assert.match(el("status").textContent,/已取消/);
  assert.equal(el("play").disabled,true);
  el("file").files=[file("demo.wdε",valid)];
  await el("file").emit("change");
  deferResume=true;
  const pendingPlay=el("play").emit("click");
  assert.equal(el("play").textContent,"取消启动");
  const older=pendingResume;
  await el("play").emit("click");
  deferResume=false;
  await el("play").emit("click");
  older.reject(new Error("stale resume"));
  await pendingPlay;
  assert.equal(el("play").textContent,"暂停","stale failure must not stop new playback");
  await el("clearCodec").emit("click");
  assert.equal(el("play").disabled,true);
  console.log("UI state mock: PASS");
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
function BufferFrom(a) {
  return Uint8Array.from(a);
}

function wavFixture() {
  const a = new Uint8Array(46), d = new DataView(a.buffer);
  const id = (i, s) => a.set([...s].map(x=>x.charCodeAt(0)), i);
  id(0,"RIFF"); d.setUint32(4,38,true); id(8,"WAVE");
  id(12,"fmt "); d.setUint32(16,16,true); d.setUint16(20,1,true);
  d.setUint16(22,1,true); d.setUint32(24,8000,true); d.setUint32(28,16000,true);
  d.setUint16(32,2,true); d.setUint16(34,16,true);
  id(36,"data"); d.setUint32(40,2,true);
  return a;
}
