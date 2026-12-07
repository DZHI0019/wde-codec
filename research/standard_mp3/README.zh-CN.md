# wdε 标准 MP3 研究原型 0.1 — 选型与验收

## 结论

保留原生 WDE2 与 0.4.0 RC1 网页工作台，另外提供独立的标准 MP3 CBR 128/192/320 kb/s 研究模式。只执行一次 PCM→MP3 标准编码，不做已压缩文件的 PCM 往返，不修改标准解码器，不追加人为填充。推荐 **cap 混合方案**（反向掩蔽权重 + 有界 MDCT 谱域精度上限），因为仅修改掩蔽目标在实测中仍呈传统的码率—保真关系。cap 在同一次编码中有两级量化，不等于纯逆向熵分配。

## 机制对照

官方 LAME 项目[源码下载](https://lame.sourceforge.net/download.php)，使用 [Debian 正式源码包](https://packages.debian.org/source/trixie/lame) 的上游原始 LAME 3.100 tarball（MD5 83e260acbe4389b54fe08e0bdbf7cddb 与官方包一致，SHA-256 ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e）。不是声称最新版本。原始 LGPL 源码和 COPYING 独立保留。修改 CBR iteration：calc_xmin 给出频带允许失真，outer_loop 搜索量化步、scalefactor 和 Huffman 位预算。

- stock：关闭修改；独立编译原版的一份 192 kb/s 歌唱输出与 opt-out 逐字节一致。
- mask：对活动频带原能量与阈值之比排序，再调整目标误差权重，弱排序更严格、强排序更宽松，并限制相对误差预算。保留原生量化和写入器。排序为启发式，不是经验证听觉模型。真实改写目标不保证实际高码率更差。
- cap：沿用上述目标，同时对活动带的选定部分以固定码率依赖曲线施加网格精度上限，向零舍入，不放大原始 MDCT 系数。随后使用原生 LAME 量化和封装。只进行一次标准编码，但不能将这个独立精度投影称为纯分配。依据三份探索样本选定曲线，另两份作为留出验证。
- compressed-edit：只编辑已压缩的 MPEG-1 单声道、无 CRC、无 reservoir 的普通 MP3，在长块所选中频 scalefactor 上小幅降低解码增益，处理 SCFSI 复用；不改变 Huffman、头、帧长或声明主数据；没有 PCM 往返。它不是增加逆向信息分配的方案，明确拒绝不支持的输入。

## 实测：音质指标、码率与主数据

全部比较采用同一输入、44.1 kHz PCM，只向下调节数字电平，FFmpeg 7.1.5 原生 mp3float 解码并对齐延迟。另以 LAME mpglib 解码各 MP3。SNR 是参考波形客观误差，不是主观评级；不对各输出另作增益匹配。每列均为 128 / 192 / 320 kb/s。MP3 统计 granule/channel 的 part2_3_length 声明主数据，Opus 统计 packet 字节，口径不同；声明主数据不等于证明独立信息量，未做每频带熵分解。

| 片段 | 模式 | SNR dB（三档） | 声明主数据/包 kb/s（三档） |
|---|---|---:|---:|
| 真人歌唱 Amazing Grace | stock | 23.56 / 29.05 / 43.50 | 116.6 / 175.1 / 296.0 |
| 真人歌唱 Amazing Grace | mask | 21.27 / 29.07 / 43.91 | 116.7 / 180.6 / 308.4 |
| 真人歌唱 Amazing Grace | cap | 21.17 / 16.92 / 14.94 | 116.7 / 180.6 / 308.4 |
| 真人歌唱 Amazing Grace | opus-stock | 25.11 / 27.33 / 29.95 | 128.1 / 192.2 / 320.3 |
| 真人朗读 Garth | stock | 24.45 / 30.28 / 52.55 | 114.8 / 175.2 / 297.4 |
| 真人朗读 Garth | mask | 24.56 / 30.29 / 53.14 | 116.2 / 180.1 / 307.7 |
| 真人朗读 Garth | cap | 24.24 / 16.85 / 14.71 | 116.3 / 180.1 / 307.7 |
| 真人朗读 Garth | opus-stock | 27.93 / 28.80 / 29.89 | 128.2 / 192.3 / 320.4 |
| 弦乐 | stock | 21.36 / 27.45 / 40.91 | 116.1 / 179.2 / 303.8 |
| 弦乐 | mask | 19.54 / 26.86 / 39.44 | 116.1 / 179.6 / 306.5 |
| 弦乐 | cap | 19.52 / 16.77 / 14.99 | 116.1 / 179.6 / 306.6 |
| 弦乐 | opus-stock | 22.26 / 24.98 / 28.82 | 128.2 / 192.2 / 320.4 |
| 留出：真人朗读 Heather | stock | 23.01 / 29.72 / 47.22 | 115.0 / 175.6 / 297.1 |
| 留出：真人朗读 Heather | mask | 23.46 / 29.75 / 47.17 | 116.3 / 180.1 / 307.5 |
| 留出：真人朗读 Heather | cap | 23.31 / 17.40 / 15.93 | 116.3 / 180.1 / 307.5 |
| 留出：真人朗读 Heather | opus-stock | 28.56 / 30.92 / 35.11 | 128.1 / 192.1 / 320.2 |
| 留出：爵士 | stock | 24.24 / 29.05 / 42.26 | 111.4 / 175.2 / 295.3 |
| 留出：爵士 | mask | 23.07 / 28.67 / 40.22 | 116.5 / 180.3 / 307.7 |
| 留出：爵士 | cap | 23.06 / 16.66 / 14.71 | 116.5 / 180.3 / 307.7 |
| 留出：爵士 | opus-stock | 24.21 / 25.94 / 27.42 | 128.2 / 192.2 / 320.4 |

五份 cap 样本均达到声明主数据递增、波形 SNR 递减。24 秒歌唱 320 档：整帧实际 320.000 kb/s，声明主数据 308.429 kb/s，未声明主数据容量 0.545 kb/s。其余为头和 side-info。标准 padding slot 是码率取整，不等于 ancillary 或 stuffing。声明区内部仍可能有 stuffing，因此不能将全部位视为独立信息。

全部 cap 输出的实测峰值最大 0.12199 FS，RMS 最大 0.01594 FS。媒体出处与许可证见 MEDIA_CREDITS.md；没有实体听感测量。

### 压缩域编辑结果

| 片段 | 修改/可修改 scalefactor 数 | 前后 SNR dB |
|---|---:|---:|
| 真人歌唱 Amazing Grace | 2555 / 2846 | 21.39 |
| 真人朗读 Garth | 453 / 566 | 39.23 |
| 弦乐 | 1205 / 1366 | 20.38 |
| 留出：真人朗读 Heather | 960 / 1158 | 18.96 |
| 留出：爵士 | 1428 / 1508 | 31.02 |

五份编辑输出均通过 FFmpeg 解码；声明数据位数、文件长度及帧头统计保持不变。歌唱编辑样本由真实 Chromium 播放；另用原创 PCM 生成文件检查 LAME 自带解码器。

## Opus/CELT 比较

[RFC 6716 §4.3](https://datatracker.ietf.org/doc/html/rfc6716#section-4.3) 规定 CELT 将带能量与归一化谱形分别编码，使用 PVQ；双方必须恢复一致的隐含位分配。官方 [celt_encoder.c](https://github.com/xiph/opus/blob/v1.5.2/celt/celt_encoder.c) 的 dynalloc_analysis 与 [rate.c](https://github.com/xiph/opus/blob/v1.5.2/celt/rate.c) 的 clt_compute_allocation 是后续研究入口。可研究编码端标准信令允许的 boost、trim、skip，而非修改双方共享解码规则。CELT 预算约束紧密，适合将来探索更纯粹的相对谱形分配，但实现复杂、目前 MP3 更合适。

FFmpeg libopus stock CBR 15 个文件的 TOC 实测全部 CELT-only（配置31），原生 Opus 解码通过；随着码率提高，波形 SNR 均改善。Chromium 播放歌唱 Opus 成功，但本地简单服务器未验证时长元数据。本轮没有修改 libopus 或完成反向 CELT。

## 复现

Linux 需要 gcc、make、patch、Python 3.10+、NumPy、SciPy、FFmpeg：

    cd research/standard_mp3
    ./build_lame.sh
    python encode_mp3.py original.wav demo.mp3 --bitrate 320 --mode cap
    python -m unittest test_standard -v
    python evaluate.py --lame build/lame-3.100/frontend/lame --output measurements/new /path/to/authorized.wav
    python check_opus.py measurements/new

入口只接受 128/192/320 CBR；输出标准 MP3，不覆盖已有文件。LAME 源码、补丁、原许可完整保留，可离线构建。尚未编译成浏览器 WASM 或接入线上 GUI，原有 WDE2 未改变。

## 验收与边界

45 份 MP3（5片段×3模式×3档）经 FFmpeg 与 LAME mpglib 解码；15 份 stock Opus、5 份合法编辑经 FFmpeg。真实 Chromium 158.0.8127.0 的 HTML audio 对三档 cap 歌唱、编辑 MP3 与 stock Opus 播放计时推进（静音设备输出）。原创 PCM 新回归通过；既有 wdε 26/26 通过。独立源码解包构建成功。未验证所有 Windows/macOS/手机实体播放器、听众盲听、纯逆向频带实际熵分配或反向 CELT。没有发布或覆盖已有项目。源码与评估录音分开；软件原许可证决定不变。

机器可读结果：results.json、browser-results.json、opus-toc.json。

## 可选 extreme 实验档
新增 opt-in `--mode extreme`，不改变默认 cap、mask、stock。以码率控制频带门限从 0.65 降至 0.25，显著成分网格下限降至 1.05，向零舍入，不进行系数放大。四首日系双声道曲目中，320 档客观 SNR 约 5.45–6.45 dB；开场曲 128/192/320 分别 17.07/5.66/5.45 dB，同一输入声明主数据量 116.1/179.8/307.0 kb/s。听觉主观验证仍由试听者完成。新增档位为从同源 PCM 一次真实 MP3 编码，不是后期附加失真。详见 extreme-anime-metrics.json；素材未入代码仓库。
## 跨平台构建与自动验收

独立研究模块要求可用的 POSIX shell、C 编译器、make、patch、tar、SHA-256 检查器（sha256sum 或 shasum）、FFmpeg 与 Python 3.10+（NumPy、SciPy）。Linux 和 macOS 的自动构建、生成音源回归测试见 .github/workflows/native-mp3.yml。Windows 可在已安装的 WSL/Linux 工具链中按 Linux 步骤运行；本机没有 WSL 发行版或 C 编译工具链时，不能声称原生构建已通过。Python CLI、静态站点和 WDE2 浏览器工作台独立支持 Windows/Linux/macOS，无须构建 LAME。

    sh research/standard_mp3/build_lame.sh
    cd research/standard_mp3
    python -m unittest -v test_standard
    python encode_mp3.py input.wav output.mp3 --mode extreme --bitrate 320

公开 CI 仅使用合成的原创测试音源。私有音频请留在仓库之外。evaluate.py 默认仍测 stock/mask/cap；附加 --include-extreme 可选择极端档。报告仅反映指定工具链上的实际测试结果，不保证所有播放器或听感；无已完成的浏览器 WASM 集成。
