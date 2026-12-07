"""Normal WAV formats accepted by the local, independent browser reference reader."""
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
ROOT = Path(__file__).resolve().parent.parent


def chunk(name, data, *, pad=True):
    return name + struct.pack("<I", len(data)) + data + (b"\0" if pad and len(data) % 2 else b"")


def example_wav(bits, channels=1, *, floating=False, extensible=False, valid_bits=None, pad=True):
    rate = 8000
    values = [[-0.5, 0.0, 0.25], [0.25, -0.25, 0.5]][:channels]
    tag = 3 if floating else 1
    align = channels * bits // 8
    fmt = struct.pack("<HHIIHH", 0xfffe if extensible else tag, channels, rate, rate * align, align, bits)
    if extensible:
        suffix = bytes.fromhex("00001000800000aa00389b71")
        fmt += struct.pack("<HHII", 22, valid_bits or bits, 3 if channels == 2 else 4, tag) + suffix
    frames = bytearray()
    for i in range(3):
        for ch in range(channels):
            v = values[ch][i]
            if floating:
                frames += struct.pack("<f", v)
            elif bits == 8:
                frames += bytes([int(v * 128) + 128])
            else:
                frames += int(v * (1 << (bits - 1))).to_bytes(bits // 8, "little", signed=True)
    body = b"WAVE" + chunk(b"fmt ", fmt) + chunk(b"JUNK", b"abc") + chunk(b"data", bytes(frames), pad=pad)
    return b"RIFF" + struct.pack("<I", len(body)) + body, values


@unittest.skipUnless(NODE, "Node is required for the independent WAV reader")
class TestReferenceWAV(unittest.TestCase):
    def test_common_pcm_float_and_extensible(self):
        fixtures = [
            ("pcm8", dict(bits=8, pad=False)),
            ("pcm16", dict(bits=16, channels=2)),
            ("pcm24", dict(bits=24)),
            ("pcm32", dict(bits=32)),
            ("float32", dict(bits=32, floating=True, channels=2)),
            ("extensible24", dict(bits=24, channels=2, extensible=True)),
            ("extensible24in32", dict(bits=32, channels=2, extensible=True, valid_bits=24)),
            ("extensibleFloat", dict(bits=32, extensible=True, floating=True)),
        ]
        with tempfile.TemporaryDirectory() as d:
            paths = []
            expected = []
            for name, args in fixtures:
                payload, values = example_wav(**args)
                dst = Path(d) / f"{name}.wav"
                dst.write_bytes(payload)
                paths.append(str(dst))
                expected.append(values)
            result = subprocess.run([NODE, str(ROOT / "tests/node_reference.cjs"), *paths],
                                    capture_output=True, encoding="utf-8", text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(len(data), len(fixtures))
            for measured, want in zip(data, expected):
                self.assertEqual(measured["channels"], want)
                self.assertEqual(measured["info"]["rate"], 8000)
                self.assertEqual(measured["info"]["samples"], 3)
                self.assertLessEqual(measured["peak"], 10 ** (-18 / 20) + 1e-7)
                self.assertLessEqual(measured["rms"], 10 ** (-30 / 20) + 1e-7)


if __name__ == "__main__":
    unittest.main()
