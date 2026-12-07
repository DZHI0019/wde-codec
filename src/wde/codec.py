"""wdε WDE2: deliberately low-fidelity transform codec for art experiments."""

import math
import struct
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly, sosfilt, sosfilt_zi, butter
from functools import lru_cache

N = 256
HEAD = struct.Struct("<4sBIIQ")
MAGIC = b"WDE2"
PROFILES = {0: (8000, 1), 1: (20000, 1), 2: (44100, 2)}
MAX_SECONDS = 300
MAX_CONTAINER_BYTES = 64 * 1024 * 1024
MAX_INPUT_BYTES = 256 * 1024 * 1024
FRAME_BYTES = 516
BATCH_FRAMES = 128
n = np.arange(2 * N)
k = np.arange(N)
M = np.sqrt(2 / N) * np.cos(np.pi / N * (n[:, None] + 0.5 + N / 2) * (k[None, :] + 0.5))
WIN = np.sin(np.pi / (2 * N) * (n + 0.5))


def load(path):
    """Read bounded PCM/float WAV and normalize only after shape validation."""
    with open(path, "rb") as f:
        if os.fstat(f.fileno()).st_size > MAX_INPUT_BYTES:
            raise ValueError("input WAV exceeds size limit")
        sr, x = wavfile.read(f)
    x = np.asarray(x)
    if x.ndim == 1:
        x = x[:, None]
    if (
        not 8000 <= sr <= 192000
        or x.ndim != 2
        or x.shape[1] not in (1, 2)
        or not 0 < len(x) <= sr * MAX_SECONDS
    ):
        raise ValueError("unsupported WAV rate, channels or duration")
    if x.dtype.kind == "i":
        divisor = float(np.iinfo(x.dtype).max) + 1
        x = x.astype(np.float64)
        x /= divisor
    elif x.dtype == np.dtype("uint8"):
        x = x.astype(np.float64)
        x -= 128
        x /= 128
    elif x.dtype.kind == "f":
        x = x.astype(np.float64, copy=False)
    else:
        raise ValueError("unsupported WAV sample format")
    for start in range(0, len(x), 262144):
        block = x[start : start + 262144]
        if not np.all(np.isfinite(block)) or np.max(np.abs(block)) > 1.01:
            raise ValueError("invalid audio samples")
    return sr, x


def resample(x, a, b):
    if a == b:
        return x
    g = math.gcd(a, b)
    return resample_poly(x, b // g, a // g, axis=0)


def transform_batches(x):
    """Window small blocks with virtual boundary padding, not a full padded copy."""
    nf = (len(x) + N - 1) // N + 1
    for start in range(0, nf, BATCH_FRAMES):
        count = min(BATCH_FRAMES, nf - start)
        origin = (start - 1) * N
        end = origin + (count + 1) * N
        lo, hi = max(0, origin), min(len(x), end)
        block = np.zeros(((count + 1) * N, x.shape[1]), dtype=x.dtype)
        block[lo - origin : hi - origin] = x[lo:hi]
        frames = np.lib.stride_tricks.sliding_window_view(block, 2 * N, axis=0)[::N]
        yield (frames * WIN) @ M


def transform(x):
    return np.concatenate(list(transform_batches(x)), axis=0)


def inverse(c, n):
    y = np.zeros(((len(c) + 1) * N, c.shape[1]))
    for start in range(0, len(c), BATCH_FRAMES):
        overlap_add(y, c[start : start + BATCH_FRAMES], start)
    return y[N : N + n]


def overlap_add(y, coefficients, start):
    for i, q in enumerate((coefficients @ M.T) * WIN, start):
        y[i * N : i * N + 2 * N] += q.T


def layout(mask, profile):
    b = np.full(N, 16, dtype=np.uint8)
    if profile == 1:
        weak = np.flatnonzero(~mask)
        b[mask] = 8
        b[weak] = 17
        b[weak[: N // 4]] = 18
    elif profile == 2:
        b[mask] = 3
        b[~mask] = 19
    return b


@lru_cache(maxsize=3)
def band_model(rate):
    f = (np.arange(N) + 0.5) * rate / (2 * N)
    bark = 13 * np.arctan(0.00076 * f) + 3.5 * np.arctan((f / 7500) ** 2)
    band = np.minimum(23, bark.astype(int))
    count = np.bincount(band, minlength=24)
    # Broad critical-band spreading proxy, not a calibrated hearing threshold.
    spreading = np.exp(-np.abs(np.arange(24)[:, None] - np.arange(24)[None, :]))
    return band, count, spreading


def salience(c, rate):
    e = c * c
    band, count, spread = band_model(rate)
    mean = np.mean(e)
    energy = np.bincount(band, weights=e, minlength=24)
    background = (spread @ energy) / np.maximum(spread @ count, 1)
    return np.log1p(e / (background[band] + mean * 0.08 + 1e-15)) + 0.25 * np.log1p(
        e / (mean + 1e-15)
    )


def bit_positions(b):
    widths = np.asarray(b, dtype=np.int64)
    if widths.shape != (N,) or np.any(widths < 1) or np.any(widths > 19):
        raise ValueError("invalid codeword widths")
    ends = np.cumsum(widths)
    total = int(ends[-1])
    if total % 8:
        raise ValueError("unaligned coefficient payload")
    starts = ends - widths
    shifts = np.repeat(ends, widths) - np.arange(total) - 1
    return widths, starts, shifts


def pack_bits(q, b):
    """Encode contiguous MSB-first words, preserving the original wire layout."""
    q = np.asarray(q, dtype=np.int64)
    widths = np.asarray(b, dtype=np.int64)
    if q.shape != (N,) or widths.shape != (N,):
        raise ValueError("invalid coefficient count")
    if np.all(widths == 16):
        if np.any(q < 0) or np.any(q > 65535):
            raise ValueError("coefficient outside bit width")
        return q.astype(">u2").tobytes()
    widths, _, shifts = bit_positions(widths)
    if np.any(q < 0) or np.any(q >= (1 << widths)):
        raise ValueError("coefficient outside bit width")
    bits = (np.repeat(q, widths) >> shifts) & 1
    return np.packbits(bits.astype(np.uint8)).tobytes()


def unpack_bits(data, b):
    widths = np.asarray(b, dtype=np.int64)
    if widths.shape == (N,) and np.all(widths == 16):
        if len(data) != N * 2:
            raise ValueError("bitstream length mismatch")
        return np.frombuffer(data, dtype=">u2").astype(np.int64)
    widths, starts, shifts = bit_positions(widths)
    if len(data) * 8 != len(shifts):
        raise ValueError("bitstream length mismatch")
    bits = np.unpackbits(np.frombuffer(data, dtype=np.uint8)).astype(np.int64)
    return np.add.reduceat(bits << shifts, starts)


def enc_frame(c, profile):
    scale = max(float(np.max(np.abs(c))), 1e-12)
    mask = np.zeros(N, bool)
    v = c.copy()
    if profile:
        mask[
            np.argsort(salience(c, PROFILES[profile][0]), kind="stable")[-N // 4 :]
        ] = True
        # Reduce prominent structure. Remaining details are assigned higher precision.
        v[mask] *= {1: 0.45, 2: 0.35}[profile]
    b = layout(mask, profile)
    lim = (1 << (b.astype(np.int64) - 1)) - 1
    q = np.clip(np.rint(v / scale * lim), -lim, lim).astype(np.int64) + lim
    prefix = struct.pack("<f", scale) + (
        np.packbits(mask).tobytes() if profile else b""
    )
    payload = pack_bits(q, b)
    out = prefix + payload
    assert len(out) == 516  # 512 bytes allocated coefficients+mask, plus float scale
    return out


def dec_frame(data, profile):
    if len(data) != 516:
        raise ValueError("bad frame")
    (scale,) = struct.unpack_from("<f", data)
    if not math.isfinite(scale) or not 0 < scale <= 1e6:
        raise ValueError("bad scale")
    mask = (
        np.unpackbits(np.frombuffer(data[4:36], dtype=np.uint8)).astype(bool)
        if profile
        else np.zeros(N, bool)
    )
    if profile and mask.sum() != N // 4:
        raise ValueError("bad mask")
    b = layout(mask, profile)
    lim = (1 << (b.astype(np.int64) - 1)) - 1
    q = unpack_bits(data[36:] if profile else data[4:], b)
    if np.any(q > 2 * lim):
        raise ValueError("bad codeword")
    return (q - lim) * scale / lim


@dataclass(frozen=True)
class Info:
    profile: int
    rate: int
    channels: int
    samples: int
    frames: int
    file_bytes: int

    @property
    def duration(self):
        return self.samples / self.rate

    @property
    def bitrate_kbps(self):
        return self.file_bytes * 8 / self.duration / 1000


def parse_header(data, size):
    if len(data) < HEAD.size:
        raise ValueError("truncated header")
    magic, profile, rate, ch, n = HEAD.unpack_from(data)
    if (
        magic != MAGIC
        or PROFILES.get(profile) != (rate, ch)
        or not 0 < n <= rate * MAX_SECONDS
    ):
        raise ValueError("invalid header or duration outside 0–300 seconds")
    nf = (n + N - 1) // N + 1
    expected = HEAD.size + nf * ch * FRAME_BYTES
    if size != expected or size > MAX_CONTAINER_BYTES:
        raise ValueError("invalid file size")
    return Info(profile, rate, ch, n, nf, size)


def inspect(src):
    with open(src, "rb") as f:
        return parse_header(f.read(HEAD.size), os.fstat(f.fileno()).st_size)


def atomic_write(dst, writer, *, overwrite=True):
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".wde-", dir=dst.parent)
    os.close(fd)
    try:
        writer(Path(tmp))
        if overwrite:
            os.replace(tmp, dst)
        else:
            # Same-directory hard link provides atomic no-clobber where supported.
            # Never fall back to replacing an existing path on unsupported filesystems.
            try:
                if os.name == "nt":
                    # Windows rename refuses to overwrite an existing destination.
                    os.rename(tmp, dst)
                else:
                    os.link(tmp, dst)
            except FileExistsError:
                raise FileExistsError("output exists; use --force to replace it") from None
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def distinct(src, dst):
    src, dst = Path(src), Path(dst)
    if src.resolve() == dst.resolve():
        raise ValueError("input and output must be different")
    try:
        if src.samefile(dst):
            raise ValueError("input and output must be different")
    except FileNotFoundError:
        pass


def encode(src, dst, profile, *, overwrite=True):
    distinct(src, dst)
    if profile not in PROFILES:
        raise ValueError("unknown profile")
    sr, x = load(src)
    rate, ch = PROFILES[profile]
    if ch == 1 and x.shape[1] == 2 and sr != rate:
        # Same per-channel polyphase resampling and arithmetic mean; avoid
        # materializing a full two-channel resampled stream just to downmix.
        mono = resample(x[:, :1], sr, rate)
        mono += resample(x[:, 1:2], sr, rate)
        mono *= 0.5
        x = mono
    else:
        x = resample(x, sr, rate)
        if ch == 1:
            x = x.mean(axis=1, keepdims=True)
        elif x.shape[1] == 1:
            x = np.broadcast_to(x, (len(x), 2))

    def write(tmp):
        with open(tmp, "wb") as f:
            f.write(HEAD.pack(MAGIC, profile, rate, ch, len(x)))
            for batch in transform_batches(x):
                for frame in batch:
                    for channel in frame:
                        f.write(enc_frame(channel, profile))

    atomic_write(dst, write, overwrite=overwrite)


def read_batches(f, info):
    for start in range(0, info.frames, BATCH_FRAMES):
        count = min(BATCH_FRAMES, info.frames - start)
        coefficients = np.empty((count, info.channels, N))
        for i in range(count):
            for j in range(info.channels):
                coefficients[i, j] = dec_frame(f.read(FRAME_BYTES), info.profile)
        yield start, coefficients
    if f.read(1):
        raise ValueError("trailing data")


def verify(src):
    """Validate all frames, without reconstructing the audio."""
    with open(src, "rb") as f:
        info = parse_header(f.read(HEAD.size), os.fstat(f.fileno()).st_size)
        for _ in read_batches(f, info):
            pass
    return info


def decode_raw(src):
    with open(src, "rb") as f:
        info = parse_header(f.read(HEAD.size), os.fstat(f.fileno()).st_size)
        y = np.zeros(((info.frames + 1) * N, info.channels))
        for start, coefficients in read_batches(f, info):
            overlap_add(y, coefficients, start)
    return info, y[N : N + info.samples]


def artistic_remix(x, rate, profile):
    if not profile:
        return x
    step = round(rate * 0.5)
    starts = list(range(0, len(x), step))
    order = list(range(len(starts)))
    if profile == 1:
        for i in range(1, len(order) - 1, 4):
            order[i], order[i + 1] = order[i + 1], order[i]
    else:
        order = np.random.default_rng(1977).permutation(len(starts)).tolist()
    result = np.empty_like(x)
    cursor = 0
    for i in order:
        start = starts[i]
        size = min(step, len(x) - start)
        p = result[cursor : cursor + size]
        p[:] = x[start : start + size]
        fade = min(round(rate * 0.025), size // 2)
        if fade:
            w = np.sin(np.linspace(0, np.pi / 2, fade)) ** 2
            p[:fade] *= w[:, None]
            p[-fade:] *= w[::-1, None]
        cursor += size
    return result


def preview_lowpass(x, rate, block_size=262144):
    """Blockwise zero-phase SOS filtering, matching odd-pad sosfiltfilt.

    Carry filter state between blocks in both directions; only the central
    samples are stored, rather than copying full forward/reverse extensions.
    """
    if len(x) <= 40:
        return x
    sos = butter(4, min(3200, rate * 0.4), fs=rate, output="sos")
    edge = 3 * (2 * len(sos) + 1 - min(np.sum(sos[:, 2] == 0), np.sum(sos[:, 5] == 0)))
    zi = sosfilt_zi(sos)
    out = np.empty(x.shape, dtype=np.float64)
    for ch in range(x.shape[1]):
        source = x[:, ch]
        left = 2 * source[0] - source[edge:0:-1]
        right = 2 * source[-1] - source[-2:-edge - 2:-1]
        _, state = sosfilt(sos, left, zi=zi * left[0])
        for start in range(0, len(source), block_size):
            block = source[start : start + block_size]
            filtered, state = sosfilt(sos, block, zi=state)
            out[start : start + len(block), ch] = filtered
        trailing, _ = sosfilt(sos, right, zi=state)
        _, state = sosfilt(sos, trailing[::-1], zi=zi * trailing[-1])
        for end in range(len(source), 0, -block_size):
            start = max(0, end - block_size)
            filtered, state = sosfilt(sos, out[start:end, ch][::-1], zi=state)
            out[start:end, ch] = filtered[::-1]
    return out


def safe_preview(x, rate):
    """Conservative digital preview: filter first, then peak/RMS-limited gain."""
    x = np.asarray(x)
    if x.ndim != 2 or len(x) == 0 or x.shape[1] not in (1, 2):
        raise ValueError("expected nonempty mono or stereo audio")
    x = preview_lowpass(x, rate)
    total, peak = 0.0, 0.0
    for start in range(0, len(x), 262144):
        block = x[start : start + 262144]
        if not np.all(np.isfinite(block)):
            raise ValueError("non-finite preview")
        total += float(np.sum(block * block, dtype=np.float64))
        peak = max(peak, float(np.max(np.abs(block))))
    rms = math.sqrt(total / x.size)
    gain = min(4, 10 ** (-30 / 20) / max(rms, 1e-12), 10 ** (-18 / 20) / max(peak, 1e-12))
    y = np.empty(x.shape, dtype=np.int16)
    for start in range(0, len(x), 262144):
        block = x[start : start + 262144]
        y[start : start + len(block)] = np.clip(
            np.rint(block * gain * 32767), -32767, 32767
        ).astype(np.int16)
    return y


def decode(src, dst, art=False, *, overwrite=True):
    distinct(src, dst)
    info, x = decode_raw(src)
    if art:
        x = artistic_remix(x, info.rate, info.profile)
    y = safe_preview(x, info.rate)
    atomic_write(dst, lambda p: wavfile.write(p, info.rate, y), overwrite=overwrite)
