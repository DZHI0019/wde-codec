# wdε 音频工作台（0.4.0 RC1）

wdε 的内部魔数为 WDE2，文件扩展名为 `.wdε`（希腊小写 ε），兼容 0.2 的 WDE2 流。0.1 WRS1 为不同格式。

## 直接使用

打开网页或本地 `src/wde/player/index.html`，无需安装 Python、服务端或浏览器插件。

- **编码：**打开 WAV → 选择档位 → 编码为 wdε → 下载。没有素材，可试用页面内置的四秒原创旋律。
- **解码：**打开已有 `.wdε` / WDE2 `.wde`，试听，下载 PCM16 试听 WAV。
- **A/B：**在原音参考和解码音频之间选择；播放/暂停/停止、进度调整、取消读取/编码、音量控制。
- **文件限制：**普通 RIFF/WAVE PCM 8/16/24/32 位、float32（含对应 extensible 子格式），8–96 kHz、1–2 声道、≤300 秒、≤64 MiB。音频不上传。

[静态网页部署说明](DEPLOYMENT.zh-CN.md)（GitHub Pages / 腾讯 EdgeOne Pages）。

独立的标准 MP3 CBR 原生 LAME 研究实现（含可选 extreme）见 [标准 MP3 研究](../research/standard_mp3/README.zh-CN.md)。当前网页仅支持 WDE2，不包含 MP3 编码。

## Python CLI

```sh
python -m pip install .
wde --version
wde encode input.wav output.wdε --profile 2
wde inspect output.wdε
wde verify output.wdε
wde decode output.wdε preview.wav
wde player
wde player --export wdε-workbench.html
```

默认 CLI 不覆盖已存在的文件；仅在有意替换时用 --force。inspect 查看头与文件尺寸，verify 验证全部帧。Python WAV 输入支持 8–192 kHz、1–2 声道、≤300 秒、≤256 MiB。浏览器与 Python 的原始解码算法跨实现一致；试听滤波不同。

三个档位的名义码率为 128 / 320 / 1411.2 kb/s，渐近实际码率为 129 / 322.5 / 1422.225 kb/s。编码采用 Bark 启发式显著性分带、MDCT 与反向位分配；码率和客观数值不能替代听感实测。`--art` 是 CLI 单独的时间重排效果。

详见 [位流规范](FORMAT.md)、[验收报告](PUBLIC_VALIDATION.zh-CN.md)。
