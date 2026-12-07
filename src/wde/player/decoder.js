/* Independent WDE2 decoder and bounded PCM/WAVE preview. Browser + Node. */
(function (global) {
  "use strict";
  const N = 256, HEAD = 21, FRAME = 516;
  const MAX_BYTES = 64 * 1024 * 1024, MAX_SECONDS = 300;
  const PROFILES = [[8000, 1], [20000, 1], [44100, 2]];
  const tick = () => new Promise(resolve => setTimeout(resolve, 0));
  const cancelledError = () => Error("Cancelled");
  function viewOf(input) {
    return input instanceof Uint8Array ? input : new Uint8Array(input);
  }
  function parseHeader(input) {
    const a = viewOf(input);
    if (a.length < HEAD || a.length > MAX_BYTES) throw Error("Unsupported file size");
    if (String.fromCharCode(...a.subarray(0, 4)) !== "WDE2") throw Error("Not a WDE2 file");
    const d = new DataView(a.buffer, a.byteOffset, a.byteLength);
    const profile = d.getUint8(4), rate = d.getUint32(5, true);
    const channels = d.getUint32(9, true), samples64 = d.getBigUint64(13, true);
    if (!PROFILES[profile] || rate !== PROFILES[profile][0] ||
        channels !== PROFILES[profile][1] || samples64 === 0n ||
        samples64 > BigInt(rate * MAX_SECONDS)) throw Error("Invalid format parameters");
    const samples = Number(samples64), frames = Math.ceil(samples / N) + 1;
    if (a.length !== HEAD + frames * channels * FRAME) throw Error("Truncated or trailing data");
    return { profile, rate, channels, samples, frames, fileBytes: a.length,
      duration: samples / rate, bitrate: a.length * 8 * rate / samples / 1000 };
  }
  function readFrame(a, offset, profile, c) {
    const d = new DataView(a.buffer, a.byteOffset + offset, FRAME);
    const scale = d.getFloat32(0, true);
    if (!Number.isFinite(scale) || scale <= 0 || scale > 1e6) throw Error("Invalid frame scale");
    let cursor = (profile ? 36 : 4) * 8, strong = 0, weak = 0;
    for (let i = 0; i < N; i++) {
      const marked = profile !== 0 &&
        ((d.getUint8(4 + (i >> 3)) >> (7 - (i & 7))) & 1) !== 0;
      if (marked) strong++;
      const width = profile === 0 ? 16 : profile === 1
        ? (marked ? 8 : weak++ < 64 ? 18 : 17)
        : (marked ? 3 : 19);
      if (cursor + width > FRAME * 8) throw Error("Invalid allocation mask");
      const start = cursor >> 3, intra = cursor & 7;
      const bytes = Math.ceil((intra + width) / 8);
      let word = 0;
      for (let j = 0; j < bytes; j++) word = word * 256 + d.getUint8(start + j);
      const q = (word >>> (bytes * 8 - intra - width)) & ((1 << width) - 1);
      cursor += width;
      const max = (1 << (width - 1)) - 1;
      if (q > 2 * max) throw Error("Invalid quantized codeword");
      c[i] = ((q - max) * scale) / max;
    }
    if ((profile && strong !== 64) || cursor !== FRAME * 8) throw Error("Invalid coefficient allocation");
  }

  // For DCT-IV y_j = sqrt(2/N) sum c_k cos(pi/N*(j+.5)*(k+.5)),
  // modulate c_k by exp(-i*pi*k/(2N)), zero-pad to 2N, FFT, then
  // modulate bin j by exp(-i*pi*(j+.5)/(2N)) and take its real part.
  // IMDCT basis rows are y[N/2:N], -reverse(y), -y[0:N/2].
  // Independent radix-2 implementation, tested against Python's dense MDCT.
  const L = 2 * N;
  let plan;
  function fftPlan() {
    if (plan) return plan;
    const reverse = new Uint16Array(L), cos = new Float64Array(L / 2);
    const sin = new Float64Array(L / 2), inCos = new Float64Array(N);
    const inSin = new Float64Array(N), outCos = new Float64Array(N);
    const outSin = new Float64Array(N), index = new Uint16Array(L);
    const weight = new Float64Array(L);
    for (let i = 0; i < L; i++) {
      let value = i, rev = 0;
      for (let j = 1; j < L; j <<= 1) {
        rev = (rev << 1) | (value & 1);
        value >>= 1;
      }
      reverse[i] = rev;
      const j = i + N / 2;
      index[i] = j < N ? j : j < 2 * N ? 2 * N - 1 - j : j - 2 * N;
      weight[i] = Math.sin(Math.PI * (i + 0.5) / (2 * N)) * (j < N ? 1 : -1);
    }
    for (let i = 0; i < N; i++) {
      const t = -2 * Math.PI * i / L, before = -Math.PI * i / L;
      const after = -Math.PI * (i + 0.5) / L;
      cos[i] = Math.cos(t); sin[i] = Math.sin(t);
      inCos[i] = Math.cos(before); inSin[i] = Math.sin(before);
      outCos[i] = Math.cos(after); outSin[i] = Math.sin(after);
    }
    plan = { reverse, cos, sin, inCos, inSin, outCos, outSin, index, weight };
    return plan;
  }
  function inverseTransform(c, p, re, im, y) {
    re.fill(0); im.fill(0);
    for (let j = 0; j < N; j++) {
      const i = p.reverse[j];
      re[i] = c[j] * p.inCos[j];
      im[i] = c[j] * p.inSin[j];
    }
    for (let len = 2; len <= L; len <<= 1) {
      const half = len >> 1, stride = L / len;
      for (let start = 0; start < L; start += len) {
        for (let j = 0; j < half; j++) {
          const a = start + j, b = a + half, t = j * stride;
          const u = p.cos[t] * re[b] - p.sin[t] * im[b];
          const v = p.cos[t] * im[b] + p.sin[t] * re[b];
          re[b] = re[a] - u; im[b] = im[a] - v;
          re[a] += u; im[a] += v;
        }
      }
    }
    const norm = Math.sqrt(2 / N);
    for (let j = 0; j < N; j++) y[j] = norm * (re[j] * p.outCos[j] - im[j] * p.outSin[j]);
  }
  // Forward MDCT = transpose of the windowed folding used by the inverse.
  // The same orthonormal DCT-IV FFT kernel serves both directions.
  function createForwardMDCT() {
    const p = fftPlan(), folded = new Float64Array(N), re = new Float64Array(L);
    const im = new Float64Array(L), y = new Float64Array(N);
    return function (windowedInput) {
      if (windowedInput.length !== L) throw Error("Expected 512 MDCT samples");
      folded.fill(0);
      for (let i = 0; i < L; i++)
        folded[p.index[i]] += windowedInput[i] * p.weight[i];
      inverseTransform(folded, p, re, im, y);
      return y; // valid until the next call on this instance
    };
  }
  async function decodeCore(input, options, FloatType) {
    const { progress = () => {}, cancelled = () => false, yieldEvery = 64 } = options;
    if (cancelled()) throw cancelledError();
    const a = viewOf(input), info = parseHeader(a), p = fftPlan();
    const out = Array.from({ length: info.channels }, () => new FloatType(info.samples));
    // One scratch set per decode allows independent concurrent jobs.
    const c = new Float64Array(N), re = new Float64Array(L);
    const im = new Float64Array(L), y = new Float64Array(N);
    let off = HEAD;
    progress(0);
    for (let f = 0; f < info.frames; f++) {
      if (cancelled()) throw cancelledError();
      for (let ch = 0; ch < info.channels; ch++) {
        readFrame(a, off, info.profile, c);
        off += FRAME;
        inverseTransform(c, p, re, im, y);
        const o = out[ch], base = f * N - N;
        for (let i = 0; i < L; i++) {
          const dest = base + i;
          if (dest >= 0 && dest < info.samples) o[dest] += y[p.index[i]] * p.weight[i];
        }
      }
      if (yieldEvery > 0 && (f + 1) % yieldEvery === 0 && f + 1 < info.frames) {
        progress((f + 1) / info.frames);
        await tick();
      }
    }
    if (cancelled()) throw cancelledError();
    progress(1);
    return { info, channels: out };
  }
  async function decodeRaw(input, options = {}) {
    return decodeCore(input, options, Float64Array);
  }

  // Gentle causal low-pass, then conservative digital RMS/peak normalization.
  // No claim of bit parity with scipy's zero-phase preview, or of physical SPL.
  // Yield between bounded sample blocks so the GUI can cancel preparation.
  function* previewSteps(decoded, inPlace) {
    const rate = decoded.info.rate, length = decoded.channels[0]?.length;
    if (!Number.isFinite(rate) || rate < 8000 || rate > 96000 || !length ||
        ![1,2].includes(decoded.channels.length) ||
        decoded.channels.some(ch => ch.length !== length)) throw Error("Invalid preview dimensions");
    const data = decoded.channels.map(ch => inPlace && ch instanceof Float32Array
      ? ch : Float32Array.from(ch));
    const w = 2 * Math.PI * Math.min(3200, rate * 0.4) / rate;
    const cos = Math.cos(w), alpha = Math.sin(w) / Math.SQRT2, a0 = 1 + alpha;
    const b0 = (1 - cos) / (2 * a0), b1 = 2 * b0, b2 = b0;
    const a1 = -2 * cos / a0, a2 = (1 - alpha) / a0;
    const BLOCK = 131072;
    let sum = 0, peak = 0, done = 0;
    const total = length * data.length * 2;
    for (const ch of data) {
      let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
      for (let start = 0; start < length; start += BLOCK) {
        const end = Math.min(start + BLOCK, length);
        for (let i = start; i < end; i++) {
          const x = ch[i];
          if (!Number.isFinite(x)) throw Error("Non-finite preview");
          const y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
          x2 = x1; x1 = x; y2 = y1; y1 = y;
          ch[i] = y;
          const v = ch[i];
          if (!Number.isFinite(v)) throw Error("Non-finite filtered preview");
          sum += v * v; peak = Math.max(peak, Math.abs(v));
        }
        done += end - start; yield done / total;
      }
    }
    const rms = Math.sqrt(sum / (length * data.length));
    const gain = Math.min(4, Math.pow(10, -30/20) / Math.max(rms, 1e-12),
      Math.pow(10, -18/20) / Math.max(peak, 1e-12));
    for (const ch of data) {
      for (let start = 0; start < length; start += BLOCK) {
        const end = Math.min(start + BLOCK, length);
        for (let i = start; i < end; i++) ch[i] *= gain;
        done += end - start; yield done / total;
      }
    }
    return { info: decoded.info, channels: data };
  }
  function safePreview(decoded) {
    const steps = previewSteps(decoded, false);
    let result;
    do { result = steps.next(); } while (!result.done);
    return result.value.channels;
  }
  async function preparePreview(decoded, options = {}, inPlace = false) {
    const { progress = () => {}, cancelled = () => false, yieldEvery = 64 } = options;
    const steps = previewSteps(decoded, inPlace);
    for (;;) {
      if (cancelled()) throw cancelledError();
      const step = steps.next();
      if (step.done) return step.value;
      progress(step.value);
      if (yieldEvery > 0) await tick();
    }
  }
  async function decodePreview(input, options = {}) {
    const progress = options.progress || (() => {});
    const decoded = await decodeCore(input, { ...options, progress: v => progress(v * 0.9) }, Float32Array);
    return preparePreview(decoded, { ...options, progress: v => progress(0.9 + 0.1 * v) }, true);
  }

  // Read ordinary uncompressed RIFF/WAVE and PCM/IEEE-float extensible subtypes.
  // Data are decoded locally at the original rate; no native media decoder
  // dependency or implicit device-rate resampling during file load.
  function checkReferenceWav(input) {
    const a = viewOf(input);
    if (a.length < 44 || a.length > MAX_BYTES) throw Error("Invalid WAV size");
    const d = new DataView(a.buffer, a.byteOffset, a.byteLength);
    const id = i => String.fromCharCode(...a.subarray(i, i + 4));
    if (id(0) !== "RIFF" || id(8) !== "WAVE" || d.getUint32(4, true) !== a.length - 8)
      throw Error("Expected uncompressed RIFF/WAVE");
    let fmt, dataOffset, bytes;
    for (let i = 12; i < a.length;) {
      if (i + 8 > a.length) throw Error("Incomplete WAV chunk");
      const kind = id(i), size = d.getUint32(i + 4, true), payload = i + 8;
      const end = payload + size;
      // A terminal odd data chunk without a pad is emitted by common WAV writers.
      const terminalData = kind === "data" && end === a.length;
      if (end > a.length || (!terminalData && end + (size & 1) > a.length))
        throw Error("Incomplete WAV chunk");
      if (kind === "fmt ") {
        if (fmt || size < 16) throw Error("Invalid WAV format");
        let type = d.getUint16(payload, true);
        const channels = d.getUint16(payload + 2, true), rate = d.getUint32(payload + 4, true);
        const byteRate = d.getUint32(payload + 8, true), align = d.getUint16(payload + 12, true);
        const bits = d.getUint16(payload + 14, true);
        let validBits = bits;
        if (type === 0xfffe) {
          if (size < 40 || d.getUint16(payload + 16, true) < 22 ||
              18 + d.getUint16(payload + 16, true) > size) throw Error("Invalid extensible WAV format");
          validBits = d.getUint16(payload + 18, true);
          type = d.getUint32(payload + 24, true);
          const tail = [0,0,16,0,128,0,0,170,0,56,155,113];
          if (!tail.every((v, j) => d.getUint8(payload + 28 + j) === v))
            throw Error("Unsupported WAV subformat");
        }
        fmt = { type, channels, rate, byteRate, align, bits, validBits };
      } else if (kind === "data") {
        if (dataOffset !== undefined) throw Error("Multiple WAV data chunks");
        dataOffset = payload; bytes = size;
      }
      i = terminalData ? end : end + (size & 1);
    }
    if (!fmt || !bytes || ![1,2].includes(fmt.channels) || fmt.rate < 8000 || fmt.rate > 96000 ||
        !((fmt.type === 1 && [8,16,24,32].includes(fmt.bits) && fmt.validBits > 0 && fmt.validBits <= fmt.bits) ||
          (fmt.type === 3 && fmt.bits === 32 && fmt.validBits === 32)) ||
        fmt.align !== fmt.channels * fmt.bits / 8 || fmt.byteRate !== fmt.rate * fmt.align ||
        bytes % fmt.align || bytes / fmt.align / fmt.rate > MAX_SECONDS)
      throw Error("Reference requires PCM/float32 WAV, 8–96 kHz, 1–2 channels, ≤300 s");
    const samples = bytes / fmt.align;
    return { ...fmt, samples, dataOffset, duration: samples / fmt.rate };
  }
  async function decodeReferenceRaw(input, options = {}) {
    const { progress = () => {}, cancelled = () => false, yieldEvery = 64 } = options;
    if (cancelled()) throw cancelledError();
    const a = viewOf(input), info = checkReferenceWav(a);
    const d = new DataView(a.buffer, a.byteOffset, a.byteLength);
    const out = Array.from({ length: info.channels }, () => new Float32Array(info.samples));
    const bytes = info.bits / 8, BLOCK = 65536;
    let off = info.dataOffset;
    for (let start = 0; start < info.samples; start += BLOCK) {
      if (cancelled()) throw cancelledError();
      const end = Math.min(start + BLOCK, info.samples);
      for (let i = start; i < end; i++) {
        for (let ch = 0; ch < info.channels; ch++, off += bytes) {
          let v;
          if (info.type === 3) {
            v = d.getFloat32(off, true);
            if (!Number.isFinite(v) || Math.abs(v) > 1.01) throw Error("Invalid float WAV samples");
          } else if (info.bits === 8) v = (d.getUint8(off) - 128) / 128;
          else if (info.bits === 16) v = d.getInt16(off, true) / 32768;
          else if (info.bits === 32) v = d.getInt32(off, true) / 2147483648;
          else {
            let q = d.getUint8(off) | (d.getUint8(off + 1) << 8) | (d.getUint8(off + 2) << 16);
            if (q & 0x800000) q -= 0x1000000;
            v = q / 8388608;
          }
          out[ch][i] = v;
        }
      }
      progress(end / info.samples);
      if (yieldEvery > 0 && end < info.samples) await tick();
    }
    if (cancelled()) throw cancelledError();
    return { info, channels: out };
  }
  async function decodeReferencePreview(input, options = {}) {
    const progress = options.progress || (() => {});
    const decoded = await decodeReferenceRaw(input, { ...options, progress: v => progress(0.7 * v) });
    return preparePreview(decoded, { ...options, progress: v => progress(0.7 + 0.3 * v) }, true);
  }

  const api = { parseHeader, decodeRaw, decodePreview, safePreview, checkReferenceWav,
    decodeReferenceRaw, decodeReferencePreview, createForwardMDCT, MAX_BYTES, MAX_SECONDS };
  global.WDE = api;
  if (typeof module !== "undefined") module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
