"""Measure aligned normalized waveform similarity and actual bytes, not subjective quality."""

import argparse
import json
import tempfile
from pathlib import Path
import numpy as np
from wde.codec import encode, decode, load, resample, inspect, PROFILES, decode_raw

p = argparse.ArgumentParser()
p.add_argument("input", type=Path)
a = p.parse_args()
sr, x = load(a.input)
b = x.mean(axis=1)
b = b / (np.linalg.norm(b) + 1e-12)
results = []
with tempfile.TemporaryDirectory() as d:
    for profile in PROFILES:
        f = Path(d) / f"test-{profile}.wdε"
        w = Path(d) / "out.wav"
        encode(a.input, f, profile)
        i = inspect(f)
        _, raw = decode_raw(f)
        ref_native = resample(x, sr, i.rate)
        if i.channels == 1:
            ref_native = ref_native.mean(axis=1, keepdims=True)
        elif x.shape[1] == 1:
            ref_native = np.repeat(ref_native, 2, axis=1)
        assert raw.shape == ref_native.shape
        delta = raw - ref_native
        raw_metrics = dict(
            raw_native_rmse=float(np.sqrt(np.mean(delta ** 2))),
            raw_native_relative_l2=float(np.linalg.norm(delta) / max(np.linalg.norm(ref_native), 1e-12)),
            raw_native_reference_rate=i.rate,
            raw_native_reference_channels=i.channels,
        )
        for art in (False, True) if profile else (False,):
            decode(f, w, art)
            r, y = load(w)
            v = resample(y.mean(axis=1), r, sr)
            m = min(len(v), len(b))
            v = v[:m]
            v /= np.linalg.norm(v) + 1e-12
            ref = b[:m]
            ref = ref / (np.linalg.norm(ref) + 1e-12)
            results.append(
                dict(
                    **raw_metrics,
                    profile=profile,
                    art=art,
                    actual_kbps=i.bitrate_kbps,
                    file_bytes=i.file_bytes,
                    preview_mono_correlation=float(v @ ref),
                    preview_mono_normalized_distance=float(np.linalg.norm(v - ref)),
                    comparison_samples=m,
                    source_samples=len(b),
                    decoded_resampled_samples=len(y)
                    if r == sr
                    else len(resample(y, r, sr)),
                )
            )
print(json.dumps(results, indent=2))
