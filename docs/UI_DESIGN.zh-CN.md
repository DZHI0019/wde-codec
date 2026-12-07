# wdε 界面设计与实现

## 当前获批界面：Signal Laboratory / Instrument

0.4.0 RC1 当前页面以 wdε 自绘矢量标识、`SIGNAL LABORATORY / 001` 与「反向保真」为品牌识别。采用 UI/UX Pro Max 中 Motion-Driven / Swiss grid 的设计方向：黑灰底、白色排印、克制的橙红强调色，优先展示信号观测而非装饰。

- 当前实际配色：背景 #101216、卡片 #181B20、正文 #F7F7F5、强调 #FF6A55。主题覆盖位于 `src/wde/player/style.css` 末尾；此前生成的 `tokens.css` 是基础排印、间距与历史设计基线，并非当前最终颜色。
- 顶部信号观测台显示真实码率、等级、采样率、声道、时长、文件大小及真实抽样 PCM 包络。仪表式波形不是装饰性虚构数据，也不等于听感测量。
- 桌面端在观测台下方双栏组织输入转换和试听控制；手机端按观测台 → 输入 → 试听的顺序单栏布局。
- 支持本地 WAV 编码、WDE2 解码、三档选择、原创旋律示例、真实下载、A/B 试听、进度及取消、PCM16 试听 WAV 导出，不自动播放，不上传音频。独立标准 MP3 原生研究模块尚未接入网页。
- 保留原生输入、可见键盘焦点、明确状态、最小 44px 控件、减弱动态效果和缩放支持。

## 真实截图

截图为当前源码在真实浏览器运行四秒原创合成示例后生成，非设计稿。

- [桌面 1440px](player-desktop.png)
- [移动 375px](player-mobile.png)

## 历史设计来源与资产

用户明确指定的 [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) 固定提交 `81926e821c58e2fd2072db285ff21ae68c19d01f`。原始 music player media offline 查询生成了 OLED 深紫蓝/绿色版本，MASTER、DTCG tokens.json、CSS tokens.css 保留于 `design-system/offline-audio-player/`，仅作为早期基线与追溯证据。后续获批仪器方向见 `INSTRUMENT-DIRECTION.md`；当前运行时的实际颜色由 style.css 覆盖。

Righteous、Poppins 字体及 SIL OFL 1.1 原始许可证、哈希记录保留在 player/fonts/。离线 HTML 嵌入字体及许可；中文采用本机系统回退，不请求网络字体。项目软件许可证尚未选定，不与字体许可混淆。

## 验收

参见 [当前合并验收](CONSOLIDATED_ACCEPTANCE.md) 与历史 evidence/v040-ui-visual.json、v032-ui-visual.json。后者为各自版本的历史记录，不代表当前截图颜色。实际测试覆盖响应式布局、触控区、焦点、对比度、减少动态和本地字体，并非完整 WCAG 认证。
