import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from wde.codec import (
    encode,
    decode,
    decode_raw,
    HEAD,
    PROFILES,
    MAX_SECONDS,
)

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = Path(self.tmp.name)
        t = np.arange(11025) / 44100
        x = np.column_stack(
            (0.03 * np.sin(2 * np.pi * 440 * t), 0.02 * np.sin(2 * np.pi * 660 * t))
        )
        wavfile.write(self.p / "input.wav", 44100, np.rint(x * 32767).astype(np.int16))

    def tearDown(self):
        self.tmp.cleanup()

    def cmd(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "wde", *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONUTF8": "1"},
        )

    def test_cli_unicode_extension(self):
        dest = self.p / "测试.wdε"
        self.assertEqual(
            self.cmd("encode", self.p / "input.wav", dest, "--profile", 2).returncode, 0
        )
        a = self.cmd("verify", dest)
        self.assertEqual(a.returncode, 0, a.stderr)
        i = json.loads(a.stdout)
        self.assertTrue(i["verified"])
        self.assertEqual(i["channels"], 2)
        self.assertEqual(i["rate"], 44100)
        self.assertEqual(self.cmd("encode", self.p / "input.wav", dest).returncode, 2)
        self.assertEqual(
            self.cmd("encode", self.p / "input.wav", self.p / "bad.wde").returncode, 2
        )
        wav = self.p / "decoded.wav"
        self.assertEqual(self.cmd("decode", dest, wav).returncode, 0)
        self.assertTrue(wav.is_file())

    def test_malformed_files(self):
        src = self.p / "ok.wdε"
        encode(self.p / "input.wav", src, 2)
        b = src.read_bytes()
        invalid = [
            b[:20],
            b[:-1],
            b + b"\0",
            b"NOPE" + b[4:],
            b[:13] + struct.pack("<Q", 44100 * (MAX_SECONDS + 1)) + b[21:],
        ]
        # NaN scale, invalid allocation mask and invalid codewords.
        invalid += [
            b[: HEAD.size] + struct.pack("<f", float("nan")) + b[HEAD.size + 4 :],
            b[: HEAD.size + 4] + b"\xff" * 32 + b[HEAD.size + 36 :],
        ]
        code = bytearray(b)
        first_marked = bool(code[HEAD.size + 4] & 0x80)
        width = 3 if first_marked else 19
        for bit in range(width):
            code[HEAD.size + 36 + bit // 8] |= 1 << (7 - bit % 8)
        invalid.append(bytes(code))
        for j, raw in enumerate(invalid):
            p = self.p / f"bad-{j}.wdε"
            p.write_bytes(raw)
            dst = self.p / "fail.wav"
            with self.assertRaises(ValueError):
                decode(p, dst)
            self.assertFalse(dst.exists())
            dst.write_bytes(b"existing output")
            with self.assertRaises(ValueError):
                decode(p, dst)
            self.assertEqual(dst.read_bytes(), b"existing output")
            dst.unlink()
            if NODE:
                q = subprocess.run(
                    [NODE, str(ROOT / "tests/node_decode.cjs"), str(p)],
                    capture_output=True,
                )
                self.assertNotEqual(q.returncode, 0)

    def test_source_overwrite(self):
        inp = self.p / "input.wav"
        old = inp.read_bytes()
        with self.assertRaises(ValueError):
            encode(inp, inp, 2)
        self.assertEqual(inp.read_bytes(), old)

    def test_player_export_and_local_url(self):
        result = self.cmd("player", "--url")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip().startswith("file:"))
        dst = self.p / "离线播放器.html"
        result = self.cmd("player", "--export", dst)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = dst.read_text(encoding="utf-8")
        self.assertIn("Independent WDE2 decoder", html)
        self.assertIn('id="file"', html)
        self.assertNotIn('src="decoder.js"', html)
        self.assertNotIn('src="encoder.js"', html)
        self.assertNotIn('src="app.js"', html)
        self.assertNotIn('href="style.css"', html)
        self.assertNotIn('href="tokens.css"', html)
        self.assertNotIn('url("fonts/', html)
        self.assertEqual(html.count("data:font/ttf;base64,"), 3)
        self.assertIn("SIL OPEN FONT LICENSE", html)
        self.assertEqual(self.cmd("player", "--export", dst).returncode, 2)
        self.assertEqual(self.cmd("player", "--export", dst, "--force").returncode, 0)

    def test_source_hardlink_rejected(self):
        inp = self.p / "input.wav"
        dst = self.p / "alias.wdε"
        try:
            os.link(inp, dst)
        except OSError:
            self.skipTest("hard links unavailable on test filesystem")
        original = inp.read_bytes()
        with self.assertRaises(ValueError):
            encode(inp, dst, 2)
        self.assertEqual(inp.read_bytes(), original)

    @unittest.skipUnless(NODE, "Node is required for independent preview checks")
    def test_browser_preview_limits_and_cancellation(self):
        src = self.p / "preview.wdε"
        # Cross at least one cooperative-yield and one Python batch boundary.
        t = np.arange(44100) / 44100
        wavfile.write(self.p / "longer.wav", 44100, np.int16(1200 * np.sin(2*np.pi*330*t)))
        encode(self.p / "longer.wav", src, 2)
        p = subprocess.run([NODE, str(ROOT / "tests/node_preview.cjs"), str(src)],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)

    @unittest.skipUnless(NODE, "Node is required for independent decoder cross-check")
    def test_python_js_crosscheck(self):
        for profile, (rate, ch) in PROFILES.items():
            src = self.p / f"音频-{profile}.wdε"
            encode(self.p / "input.wav", src, profile)
            info, x = decode_raw(src)
            p = subprocess.run(
                [NODE, str(ROOT / "tests/node_decode.cjs"), str(src)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            r = json.loads(p.stdout)
            y = np.array(r["channels"]).T
            self.assertEqual(y.shape, x.shape)
            self.assertEqual(r["info"]["samples"], info.samples)
            self.assertLess(np.max(np.abs(x - y)), 1e-10)

    @unittest.skipUnless(NODE, "Node is required for UI state mock")
    def test_ui_state_machine(self):
        src = self.p / "demo.wdε"
        encode(self.p / "input.wav", src, 2)
        p = subprocess.run(
            [NODE, str(ROOT / "tests/node_ui.cjs"), str(src)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
