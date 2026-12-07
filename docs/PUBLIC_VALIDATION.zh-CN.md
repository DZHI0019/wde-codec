# wdε：可验证工程结果

本项目面向公开的源码快照保留 WDE2 位流兼容，不包含旧 Git 提交历史或第三方原始真人录音。

## 0.4.0 RC1 新增网页工作台（本轮实际测量）

- 安装 wheel：Linux x86_64、Python 3.12.16、NumPy 2.3.5、SciPy 1.17.0、Node 24.22.3；26/26 自动化测试通过。新增 4 项专门的 JS 编码/MDCT、重采样、Python 互操作、试听 WAV 导出测试。12 组随机 PCM（4 个采样率 × 3 档）跨编码器文件结构和数值阈值均通过；不宣称跨后端总是逐字节相同。
- 实际 Chromium 158.0.8127.0、WPE WebKit 26.5、Firefox 153.0：按 EO 响应头在本地 HTTP 根路径、按静态项目部署的子路径、单文件离线 HTML，共 9 组使用场景，均通过真实编码、实际下载 WDE2/WAV 并在 Python 回读。各引擎桌面场景覆盖三个档位、取消、输出重导入。Chromium 与 WebKit 真实 Web Audio 播放、暂停、定位与停止均通过；Firefox 在此 Linux 主机只验证 OfflineAudioContext 数字图，未通过实时音频设备验收。
- 300 秒、44.1 kHz 立体声测试 WAV 52,920,044 B，实际 Chromium 读入 3.456 秒，完整编码与试听准备 29.786 秒，得到 53,334,813 B WDE2，导出试听 WAV 52,920,044 B 用时 2.176 秒；均回读校验成功。
- 真实 Chromium 5 种视口（375、768、1024、1440 及横屏）、44px 控件、键盘可见焦点、200% 根字号等再次通过。新增可直接试用示例与试听快捷入口，去除原独立实验说明块。
- 新建静态站点使用本地资源与限制网络连接的 CSP。3 款实际浏览器的 HTTP 访问均仅请求本站的静态文件；无外部请求、页面 JS 错误或 CSP 违规。
- 已完成 GitHub Pages 工作流与 EdgeOne Pages 构建配置。实际云平台上的发布、CDN/DNS 和 Windows/macOS 真实 CI 不属于本地验收，尚待平台开通后验证。

本轮机器可读结果见 evidence/v040-*.json，部署方法见 DEPLOYMENT.zh-CN.md。旧版 Python 解码与人声/语料验收如下，未将其冒充新版网页端录音测试。

## 0.3.2 RC1 历史验收（原 Python/JS 解码与播放器）

- 实际 Linux x86_64 安装轮子测试：Python 3.10.22 / NumPy 1.26.4 / SciPy 1.11.4 / Node 22.23.5；Python 3.12.16 / NumPy 2.3.5 / SciPy 1.17.0 / Node 22.23.5 和 24.22.3；Python 3.13.5 / NumPy 2.5.5 / SciPy 1.18.1 / Node 22.23.5。四组各 22/22 通过。
- 真实 Chromium 158.0.8127.0 和 Linux WPE WebKit 26.5 完成 file://、本地字体、真实 Web Audio transport、暂停/定位/停止、24 秒人声参考、300 秒文件与取消。Firefox 153.0 实际 UI、OfflineAudioContext 数字渲染和缺少音频设备时的超时恢复通过；此测试主机无法启动 Firefox 实时音频后端，故不宣称 Firefox 实时播放验收完成。
- 指定 UI/UX Pro Max skill 生成 OLED 色板与 Righteous/Poppins；实际 Chromium 375/768/1024/1440px 和景观视口、44px 控件、200% 根字号、可见键盘焦点、抽检语义色对比度和本地字体通过。不是正式 WCAG 认证。
- 三档 300 秒原始音乐样本均编/验/解通过（Profile 2 容器 53,334,813 bytes，本机编码约 11 秒）。同一实录 24 秒人声三档 WDE2 与历史兼容样本逐字节相同。
- 10 个合法/原创音频片段 × 3 档共 30 案例，Python/独立 JS 原始最大绝对误差低于 1e-10（实测最大 2.408490074046199e-14）。波形指标与听感严格区分；静音零分母为 null，立体声和爵士案例存在非单调反例。
- 未进行实体声学设备/听众评分，未将波形相似度冒充主观评价。Windows/macOS 实机 CI 有待本仓库托管运行结果。
- 测试输出 JSON 见 evidence/；媒体出处及许可见 MEDIA_CREDITS.md。可用 examples/validation_corpus.py 在本机对授权的录音重新运行；本仓库不分发第三方录音。

测试时间受设备、BLAS、浏览器及异步让步影响，不是通用性能保证。WDE2 检验不是安全认证。
