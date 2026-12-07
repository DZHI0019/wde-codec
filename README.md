# wdε — reverse-fidelity audio codec

**High bitrate. Questionable fidelity.**

wdε includes a WDE2 browser workbench and a Python CLI. Current release candidate: **0.4.0 RC1**.

[中文说明](docs/README.zh-CN.md) · [Web deployment](docs/DEPLOYMENT.zh-CN.md) · [WDE2 bitstream](docs/FORMAT.md) · [Validation](docs/PUBLIC_VALIDATION.zh-CN.md)

![Actual browser workbench](docs/player-desktop.png)

## Web workbench

Open the published website, or open `src/wde/player/index.html` locally:

1. Choose a PCM/float32 WAV, select profile 0, 1, or 2, and choose **编码为 wdε**.
2. Download the WDE2 file, or open an existing `.wdε` / legacy WDE2 `.wde`.
3. Audition the decoded and reference audio, and download a PCM16 preview WAV.
4. No sample? **试用示例** generates an original short melody locally.

The page is a zero-dependency static app. All user audio stays in browser memory; files are never sent to a server. The input limit for the browser is 64 MiB, 300 seconds, 8–96 kHz, mono or stereo. The browser encodes only PCM/float32 RIFF/WAVE.

### Build & deploy

Node.js 22+ (no install step, no npm dependencies):

```sh
node tools/build_web.mjs
python -m http.server 8000 --directory dist/web
```

Open `http://localhost:8000/`. The generated `dist/web/` is the entire website, with relative URLs, bundled fonts, and an entry-point `index.html`. It also runs at a repository subpath.

- **GitHub Pages:** set Pages source to GitHub Actions; `.github/workflows/pages.yml` builds and deploys `dist/web`.
- **Tencent EdgeOne Pages:** import the repository; `edgeone.json` preconfigures the build command, Node 22, output directory, and response headers. Alternatively upload the built folder directly.
- **Offline:** export a single self-contained HTML file via the Python CLI below.

See [deployment instructions](docs/DEPLOYMENT.zh-CN.md) for both paths.

## Python CLI

Python 3.10+:

```sh
python -m pip install .
wde --version
wde encode input.wav output.wdε --profile 2
wde inspect output.wdε
wde verify output.wdε
wde decode output.wdε preview.wav
wde player
wde player --export wde-workbench.html
```

The extension ends with Greek lowercase epsilon (U+03B5). The WDE2 format is distinct from MP3. `verify` checks structure and frames; the format has no embedded checksum or signature.

## Profiles

| Profile | Sample rate | Channels | Nominal coefficient+mask bitrate |
|---:|---:|---:|---:|
| 0 | 8,000 Hz | 1 | 128 kb/s |
| 1 | 20,000 Hz | 1 | 320 kb/s |
| 2 | 44,100 Hz | 2 | 1,411.2 kb/s |

WDE2 uses a sine-window MDCT, overlap-add reconstruction, and heuristic Bark-band salience allocation. Higher profiles allocate less precision to prominent coefficients. Real file rates include overhead (asymptotic: 129, 322.5 and 1422.225 kb/s). The independent browser encoder uses a folded FFT MDCT and Kaiser(5) polyphase resampler. The original Python encoder remains available.

## Standard MP3 research (separate module)

The repository also contains a standalone LAME 3.100 CBR research implementation in
[research/standard_mp3](research/standard_mp3/README.zh-CN.md).
Its opt-in `extreme` mode performs one PCM-to-standard-MP3 encoding using a
modified quantizer policy. It is **not WDE2**, is not integrated into the web UI,
and does not modify MP3 decoders. The default research policy remains `cap`.
Upstream source, patch and LGPL notice are retained separately. Research
measurements are waveform metrics, not subjective listener ratings.

## Development and verification

```sh
python -m pip install .
python tools/release_check.py
python -m pip install playwright
python -m playwright install chromium
python tests/smoke_browser.py --engine chromium
python tests/smoke_web.py --engine chromium
```

See [validation](docs/PUBLIC_VALIDATION.zh-CN.md), [media credits](docs/MEDIA_CREDITS.md), and [design system](docs/UI_DESIGN.zh-CN.md). Third-party evaluation audio is not included. Software license selection is pending; see [LICENSE_PENDING.md](LICENSE_PENDING.md). Bundled fonts retain their OFL licenses.
