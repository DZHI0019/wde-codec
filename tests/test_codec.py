import unittest
import tempfile
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from wde.codec import (
    N,
    HEAD,
    MAGIC,
    PROFILES,
    transform,
    inverse,
    layout,
    pack_bits,
    unpack_bits,
    enc_frame,
    dec_frame,
    encode,
    decode,
    load,
    decode_raw,
    inspect,
    verify,
    BATCH_FRAMES,
    safe_preview,
    transform_batches,
    M, WIN,
    atomic_write,
    preview_lowpass, artistic_remix,
)


class TestCodec(unittest.TestCase):
    def test_mdct(self):
        rng = np.random.default_rng(42)
        for length in (1, 255, 256, 257, 2345):
            x = rng.normal(size=(length, 2))
            self.assertLess(np.max(np.abs(x - inverse(transform(x), len(x)))), 1e-10)

    def test_mdct_batch_boundary(self):
        rng = np.random.default_rng(124)
        length = N * BATCH_FRAMES + 17
        x = rng.normal(size=(length, 2))
        self.assertLess(np.max(np.abs(x - inverse(transform(x), length))), 1e-10)

    def test_bitrate_and_verify(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            wavfile.write(p / "source.wav", 8000, np.zeros(5, dtype=np.int16))
            for profile, (rate, channels) in PROFILES.items():
                dest = p / "test.wdε"
                encode(p / "source.wav", dest, profile)
                info = verify(dest)
                self.assertEqual(inspect(dest), info)
                self.assertEqual(decode_raw(dest)[0], info)
                self.assertEqual(info.file_bytes, HEAD.size + info.frames * channels * 516)
                self.assertAlmostEqual(info.bitrate_kbps, dest.stat().st_size * 8 / info.duration / 1000)

    def test_preview_bounds(self):
        short = np.array([[0.4], [0.2]])
        before = short.copy()
        safe_preview(short, 8000)
        np.testing.assert_array_equal(short, before)
        rng = np.random.default_rng(42)
        y = safe_preview(rng.normal(size=(1025, 2)), 44100).astype(float) / 32767
        self.assertLessEqual(np.max(np.abs(y)), 10 ** (-18 / 20) + 1 / 32767)
        self.assertLessEqual(np.sqrt(np.mean(y ** 2)), 10 ** (-30 / 20) + 1 / 32767)

    def test_frame_and_bits(self):
        c = np.random.default_rng(42).normal(size=N)
        for p in PROFILES:
            mask = np.zeros(N, bool)
            mask[: N // 4] = True
            b = layout(mask, p)
            self.assertEqual(b.sum() + (N if p else 0), 4096)
            limit = (1 << (b.astype(np.int64) - 1)) - 1
            q = np.arange(N) % limit
            self.assertTrue(np.array_equal(q, unpack_bits(pack_bits(q, b), b)))
            a = enc_frame(c, p)
            self.assertEqual(len(a), 516)
            self.assertEqual(a, enc_frame(c, p))
            self.assertTrue(np.all(np.isfinite(dec_frame(a, p))))

    def test_blockwise_preview_filter_matches_scipy(self):
        from scipy.signal import butter, sosfiltfilt
        rng = np.random.default_rng(12)
        for rate in (8000, 20000, 44100):
            for length in (41, 255, 256, 257, 2323):
                x = rng.normal(size=(length, 2)) * 0.04
                before = x.copy()
                sos = butter(4, min(3200, rate * .4), fs=rate, output="sos")
                expected = sosfiltfilt(sos, x, axis=0)
                np.testing.assert_allclose(preview_lowpass(x, rate, block_size=137), expected,
                                           rtol=1e-13, atol=1e-14)
                np.testing.assert_array_equal(x, before)

    def test_artistic_remix_preserves_length_and_input(self):
        x = np.random.default_rng(67).normal(size=(17321, 2)) * .02
        before = x.copy()
        for profile in PROFILES:
            y = artistic_remix(x, 8000, profile)
            self.assertEqual(y.shape, x.shape)
            np.testing.assert_array_equal(y, artistic_remix(x, 8000, profile))
            np.testing.assert_array_equal(x, before)

    def test_pack_bits_independent_reference(self):
        rng = np.random.default_rng(813)
        for profile in PROFILES:
            for _ in range(12):
                mask = np.zeros(N, dtype=bool)
                mask[rng.choice(N, size=N // 4, replace=False)] = True
                widths = layout(mask, profile).astype(np.int64)
                codes = rng.integers(0, 1 << widths, size=N, dtype=np.int64)
                codes[0], codes[-1] = 0, (1 << widths[-1]) - 1
                bits = "".join(format(int(v), f"0{int(w)}b") for v, w in zip(codes, widths))
                ref = int(bits, 2).to_bytes(len(bits) // 8, "big")
                self.assertEqual(pack_bits(codes, widths), ref)
                np.testing.assert_array_equal(unpack_bits(ref, widths), codes)

    def test_block_window_matches_padded_reference(self):
        rng = np.random.default_rng(8)
        for length in (1, N - 1, N, N + 1, BATCH_FRAMES * N, BATCH_FRAMES * N + 17):
            for channels in (1, 2):
                x = rng.normal(size=(length, channels)) * 0.03
                padded = np.pad(x, ((N, N + (-length % N)), (0, 0)))
                windows = np.lib.stride_tricks.sliding_window_view(padded, 2 * N, axis=0)[::N]
                want = (windows * WIN) @ M
                got = np.concatenate(list(transform_batches(x)))
                np.testing.assert_allclose(got, want, rtol=1e-11, atol=1e-12)

    def test_wav_normalization_formats(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "audio.wav"
            for dtype, samples, target in (
                (np.uint8, [64, 128, 160], [-0.5, 0, 0.25]),
                (np.int16, [-16384, 0, 8192], [-0.5, 0, 0.25]),
                (np.int32, [-1073741824, 0, 536870912], [-0.5, 0, 0.25]),
                (np.float32, [-0.5, 0, 0.25], [-0.5, 0, 0.25]),
            ):
                wavfile.write(path, 8000, np.asarray(samples, dtype=dtype))
                rate, x = load(path)
                self.assertEqual(rate, 8000)
                np.testing.assert_array_equal(x[:, 0], target)
            wavfile.write(path, 8000, np.zeros((8, 3), dtype=np.int16))
            with self.assertRaises(ValueError):
                load(path)
            wavfile.write(path, 8000, np.array([0.0, float("nan")], dtype=np.float32))
            with self.assertRaises(ValueError):
                load(path)

    def test_atomic_no_clobber_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            dst = p / "out"
            def writer(tmp):
                tmp.write_bytes(b"new")
                dst.write_bytes(b"another writer")
            with self.assertRaises(FileExistsError):
                atomic_write(dst, writer, overwrite=False)
            self.assertEqual(dst.read_bytes(), b"another writer")
            self.assertEqual(list(p.glob(".wde-*")), [])
            atomic_write(dst, lambda tmp: tmp.write_bytes(b"new"), overwrite=True)
            self.assertEqual(dst.read_bytes(), b"new")

    def test_empty_or_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.wde"
            p.write_bytes(HEAD.pack(MAGIC, 2, 44100, 2, 10))
            self.assertRaises(ValueError, decode, p, Path(d) / "out.wav")

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            t = np.arange(4410) / 44100
            wavfile.write(
                p / "source.wav", 44100, np.int16(1000 * np.sin(2 * np.pi * 400 * t))
            )
            for mode, (rate, ch) in PROFILES.items():
                encode(p / "source.wav", p / "audio.wde", mode)
                decode(p / "audio.wde", p / "out.wav")
                r, x = load(p / "out.wav")
                self.assertEqual((r, x.shape), (rate, (rate // 10, ch)))
                self.assertLessEqual(np.abs(x).max(), 0.126)


if __name__ == "__main__":
    unittest.main()
