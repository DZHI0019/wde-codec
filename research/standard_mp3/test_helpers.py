"""Research helpers exercised without an installed native LAME binary."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from evaluate import load, measure


class ResearchHelpers(unittest.TestCase):
    def test_pcm_format_and_silence(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "fixture.wav"
            wavfile.write(fixture, 44100, np.full(1024, 128, dtype=np.uint8))
            result = load(fixture)
            self.assertEqual(result.shape, (1024, 2))
            self.assertEqual(result.dtype, np.int16)
            self.assertFalse(result.any())

    def test_invalid_pcm_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "invalid.wav"
            wavfile.write(fixture, 44100, np.full(32, np.nan, dtype=np.float32))
            with self.assertRaisesRegex(ValueError, "invalid PCM"):
                load(fixture)

    def test_no_gain_matching(self):
        reference = np.zeros((4096, 1))
        reference[1000, 0] = 0.1
        result = measure(reference, reference / 2)
        self.assertEqual(result["alignment"], 0)
        self.assertAlmostEqual(result["peak"], 0.05)
        self.assertAlmostEqual(result["snr_db"], 6.0205999, places=5)


if __name__ == "__main__":
    unittest.main()
