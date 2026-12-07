"""Generate a short original melody, then encode it to .wdε."""

import tempfile
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from wde.codec import encode

out = Path(__file__).resolve().parent
rate = 44100
notes = [60, 64, 67, 72, 69, 65, 62, 67]
chunks = []
for n in notes:
    t = np.arange(rate // 2) / rate
    e = np.sin(np.pi * t / 0.5) ** 2
    f = 440 * 2 ** ((n - 69) / 12)
    x = e * (0.025 * np.sin(2 * np.pi * f * t) + 0.008 * np.sin(4 * np.pi * f * t))
    chunks.append(np.column_stack((x, x * 0.94)))
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "demo.wav"
    wavfile.write(p, rate, np.rint(np.concatenate(chunks) * 32767).astype(np.int16))
    encode(p, out / "demo.wdε", 2)
print(out / "demo.wdε")
