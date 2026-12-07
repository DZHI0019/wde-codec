"""Independent Python/JS reconstruction check for arbitrary local WDE2 file."""

import argparse
import subprocess
import tempfile
from pathlib import Path
import numpy as np
from wde.codec import decode_raw

parser = argparse.ArgumentParser()
parser.add_argument("input", type=Path)
args = parser.parse_args()
script = Path(__file__).resolve().parent.parent / "tests" / "node_raw.cjs"
with tempfile.TemporaryDirectory() as d:
    out = Path(d) / "raw.f64"
    subprocess.run(
        ["node", str(script), str(args.input.resolve()), str(out)], check=True
    )
    info, x = decode_raw(args.input)
    y = np.fromfile(out, dtype="<f8").reshape(info.channels, info.samples).T
    err = float(np.max(np.abs(x - y)))
    print(f"max abs error: {err:.17g}")
    assert err < 1e-10
