# WDE2 bitstream, revision 1

This document specifies WDE2 revision 1 emitted and accepted by 0.3.x and 0.4.x; older v0.2 `.wde` streams use the same layout. This is experimental, not standardized by an external organization. All offsets are decimal bytes unless indicated otherwise.

## Header (21 bytes)

| Offset | Length | Type | Meaning |
|---:|---:|---|---|
| 0 | 4 | ASCII | `WDE2` |
| 4 | 1 | u8 | Profile 0, 1, or 2 |
| 5 | 4 | u32 LE | Sampling rate (8000, 20000, 44100 by profile) |
| 9 | 4 | u32 LE | Channels (1, 1, 2 by profile) |
| 13 | 8 | u64 LE | Samples per channel in decoded original-rate stream (positive) |

`N=256`, `frames=ceil(samples/N)+1`, with exactly `21+frames*channels*516` bytes. Frame ordering is time-major, channel-minor. Reference limits: duration 300 seconds and file size 64 MiB. Files with trailing bytes, inconsistent rate/channel/profile, or truncation are rejected.

## Channel-frame (516 bytes)

- bytes 0–3: positive finite IEEE-754 binary32 little-endian scale (reference parser caps at 1e6).
- profile 0: 512-byte coefficient payload directly follows.
- profiles 1/2: 32-byte bitmap follows, exactly 64 set bits, coefficient index order MSB-first. 480-byte coefficient payload follows. A set bit means prominent/coarsely encoded.
- codewords are packed contiguously MSB-first for increasing coefficient index. Width table:
  - profile 0: 16 bits each.
  - profile 1: marked indices 8 bits, first 64 unmarked indices 18 bits, remaining unmarked indices 17 bits.
  - profile 2: marked indices 3 bits, unmarked indices 19 bits.
- for bit width `b`, let `L=2^(b-1)-1`. Each unsigned code `q` must be in `[0,2L]` (all-ones code invalid). Decoded coefficient `c=(q-L)*scale/L`. No extra padding bits.

Nominal coefficient+mask bytes per second = `rate*channels*2`. Actual decimal kb/s = `8*(21+ceil(samples/256)*channels*516+channels*516)*rate/(1000*samples)`. The long-duration limits including scales are 129, 322.5 and 1422.225 kb/s, respectively; short clips have proportionally larger header and boundary overhead. The 64 MiB cap and 300 s cap apply together. The encoder emits at most 300 s; input duration, sample rate and WAV byte limits are separate from stream validation.

## Transform and reconstruction

Append N zeros at start, pad to the next N-sample boundary, append N trailing zeros. For each frame of 2N samples at hop N, use sine window `w_i=sin(pi(i+0.5)/(2N))`. The orthonormal-scale MDCT kernel is `M[i,k]=sqrt(2/N)*cos(pi/N*(i+0.5+N/2)*(k+0.5))`, indices `i=0..2N-1`, `k=0..N-1`. Analysis `c=(x*w) @ M`. Inverse `v=(c @ M^T)*w`; overlap-add at hop N; discard initial N padding and take exactly `samples` per channel. Unquantized round-trip is numerically verified.

Encoder salience and attenuation rules are **encoder policy**, not needed by decoder: magnitude/relative energy over broad Bark-band groups and spreading is used to pick 64 prominent coefficients; these are attenuated and coarsely quantized, other coefficients get extra precision. The scale is the per-channel-frame original coefficient magnitude maximum, with a positive floor. Quantization rounds to nearest, clips to signed range, and offsets by L. Version 0.4.0 RC1 retains the 0.2 encoder policy. The browser encoder applies the same policy, using the adjoint of the synthesis fold with the same FFT DCT-IV, a Kaiser(5) FIR polyphase resampler, and stable ranking of coefficients. Input supported by the browser is bounded uncompressed WAV. Exact bitwise encoder output may vary at floating-point ties across numerical backends; decoder arithmetic uses float64 and is tested for numeric agreement.

Python uses a dense matrix with bounded blocks. The independent JavaScript raw inverse uses a 2N-point complex FFT to compute DCT-IV: pre-rotate coefficients by exp(-i*pi*k/(2N)), zero-pad, FFT, post-rotate bin j by exp(-i*pi*(j+0.5)/(2N)), take the real part times sqrt(2/N). The 2N synthesis rows equal the last half of DCT-IV, negative reversed DCT-IV, and negative first half; apply the same sine window and overlap-add. Raw Float64 numerical agreement is the interoperability target.

Python CLI preview uses a blockwise zero-phase fourth-order Butterworth low-pass with the same odd padding and state propagation as scipy sosfiltfilt, then conservative digital gain. The browser workbench reconstructs preview buffers in Float32, applies a gentle causal second-order low-pass first and then the same peak/RMS digital gain limits before playback. No external media-decode dependency is needed for PCM/float32 WAV input. The web export writes the prepared preview as PCM16 RIFF/WAVE before the independent transport volume setting. These are optional presentation policies, not part of the WDE2 stream. The distinct `--art` temporal remix is a decoder-side creative effect, never assumed part of codec-only results.

## Validation & security boundary

The decoder processes data, never instructions. It checks header/rate/count/length/scale/mask/codeword validity and enforces size limits before output allocation. A byte string passing these checks is not proof of integrity or authenticity: WDE2 has no internal checksum, signature or encryption. For archive integrity use externally recorded SHA-256. Malformed-file testing is limited to the supplied test suite, not a security certification.
