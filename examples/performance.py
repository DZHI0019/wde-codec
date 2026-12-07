"""Measure actual WDE2 operation times and resource use on a local fixture."""

import argparse
import hashlib
import json
import platform
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

from wde import __version__
from wde.codec import encode, verify, decode_raw, safe_preview


def generate(path, seconds):
    """Original conservative-amplitude stereo musical test fixture, not speech."""
    rate = 44100
    t = np.arange(rate) / rate
    e = np.sin(np.pi * t) ** 2
    x = e * (0.022 * np.sin(2*np.pi*261.6256*t) + 0.008*np.sin(2*np.pi*392*t))
    y = e * (0.019 * np.sin(2*np.pi*329.6276*t) + 0.006*np.sin(2*np.pi*523.2511*t))
    block = np.rint(np.column_stack((x, y)) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, rate, rate * seconds, "NONE", "not compressed"))
        for _ in range(seconds):
            f.writeframesraw(block)


def timed(fn):
    t = time.perf_counter()
    value = fn()
    return value, round(time.perf_counter() - t, 6)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def peak_rss_mib():
    try:
        import resource
    except ImportError:
        return None
    n = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(n / (1024 ** 2 if platform.system() == "Darwin" else 1024), 2)


def run(source, dest, profile):
    _, enc = timed(lambda: encode(source, dest, profile, overwrite=False))
    info, ver = timed(lambda: verify(dest))
    (info, x), dec = timed(lambda: decode_raw(dest))
    preview, prev = timed(lambda: safe_preview(x, info.rate))
    h = hashlib.sha256()
    peak, energy = 0., 0.
    for start in range(0, len(preview), 262144):
        block = preview[start:start+262144]
        h.update(block.astype("<i2", copy=False).tobytes())
        v = block.astype(np.float64) / 32767
        peak = max(peak,float(np.max(np.abs(v))))
        energy += float(np.sum(v*v))
    return dict(version=__version__, profile=profile, samples=info.samples, duration_s=info.duration,
                file_bytes=info.file_bytes, actual_kbps=info.bitrate_kbps,
                source_sha256=digest(source), sha256=digest(dest), preview_pcm_sha256=h.hexdigest(),
                encode_s=enc, verify_s=ver, raw_decode_s=dec, safe_preview_s=prev,
                process_peak_rss_mib=peak_rss_mib(), preview_peak=peak,
                preview_rms=float(np.sqrt(energy / preview.size)), raw_shape=list(x.shape))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--input", type=Path)
    group.add_argument("--generate-seconds", type=int, choices=range(1,301), metavar="1..300")
    parser.add_argument("--profile", type=int, choices=(0,1,2), default=2)
    parser.add_argument("--container", type=Path, help="keep the encoded file (must not already exist)")
    a = parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        source = a.input
        if source is None:
            source = p / "original.wav"
            generate(source, a.generate_seconds)
        dest = a.container or p / "sample.wdε"
        print(json.dumps(run(source,dest,a.profile),indent=2))


if __name__ == "__main__":
    main()
