"""Cross-check browser-side encoder, polyphase resampling, and WAV export."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

from wde.codec import encode, decode_raw, verify, PROFILES

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node is required for independent web encoder tests")
class WebEncoder(unittest.TestCase):
    def run_node(self, *args):
        result = subprocess.run([NODE, str(ROOT/"tests/node_encode.cjs"), *map(str,args)],
                                capture_output=True, text=True, encoding="utf-8", timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_forward_transform_and_control(self):
        self.assertIn("PASS", self.run_node("checks"))

    def test_polyphase_reference(self):
        rng=np.random.default_rng(771203)
        x=rng.normal(0,.02,205)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"samples.json"
            p.write_text(json.dumps(x.tolist()),encoding="utf-8")
            for a,b in [(44100,8000),(48000,20000),(8000,44100),(44100,44100),(12345,44100)]:
                y=np.array(json.loads(self.run_node("resample",a,b,p)))
                expected=resample_poly(x,b,a)
                self.assertEqual(y.shape,expected.shape)
                self.assertLess(np.max(np.abs(y-expected)),2e-12,(a,b))

    def test_python_browser_encode_interop(self):
        rng=np.random.default_rng(1301)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            for rate,channel_count in [(8000,1),(44100,2),(48000,2),(96000,1)]:
                n=rate//13+11
                x=np.rint(rng.normal(0,1400,(n,channel_count))).astype(np.int16)
                source=p/"原音.wav"
                wavfile.write(source,rate,x)
                for profile,(dest,ch) in PROFILES.items():
                    a,b=p/"python.wdε",p/"browser.wdε"
                    encode(source,a,profile)
                    info=json.loads(self.run_node("encode",source,profile,b))
                    i,y=decode_raw(b)
                    j,z=decode_raw(a)
                    self.assertEqual(i,j)
                    self.assertEqual((info["profile"],info["rate"],info["channels"]),(profile,dest,ch))
                    self.assertEqual(verify(b),i)
                    # Same numeric encoder policy; permit rare quantization/near-tie
                    # choices rather than asserting universal byte identity.
                    self.assertLess(float(np.max(np.abs(y-z))),1e-4,(rate,profile))
                    self.assertLess(float(np.sqrt(np.mean((y-z)**2))),2e-6,(rate,profile))

    def test_preview_export(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            source=p/"input.wav"
            wavfile.write(source,44100,np.int16(900*np.sin(2*np.pi*330*np.arange(12345)/44100)))
            wde=p/"file.wdε"
            self.run_node("encode",source,2,wde)
            out=p/"preview.wav"
            self.run_node("preview",wde,out)
            rate,x=wavfile.read(out)
            self.assertEqual((rate,x.shape,x.dtype),(44100,(12345,2),np.dtype("int16")))
            x=x.astype(float)/32768
            self.assertGreater(np.max(np.abs(x)),0)
            self.assertLessEqual(np.max(np.abs(x)),10**(-18/20)+1/32768)
            self.assertLessEqual(np.sqrt(np.mean(x*x)),10**(-30/20)+1/32768)


if __name__ == "__main__":
    unittest.main()
