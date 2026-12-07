# 前端设计来源及实现（用户指定 skill）

使用用户明确指定的 [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)，官方仓库固定提交 `81926e821c58e2fd2072db285ff21ae68c19d01f`。实际读取 SKILL.md、quick-reference、pro-rules，运行本地搜索引擎，不上传音频或项目数据。

设计系统生成查询：`music player media offline`，`--design-system -p "Offline Audio Player" --persist --tokens css`。Product 查询首选 Music Streaming（最接近音频播放器；不使用流媒体服务或营销页面的功能）。生成输出为 **Dark Mode (OLED)**、深紫蓝背景、绿色播放强调色，以及 Righteous/Poppins 排印。原始生成 MASTER、DTCG tokens.json 和 CSS tokens.css 在 `design-system/offline-audio-player/`，运行时 tokens.css 与生成文件逐字节一致。页面适配见 pages/player.md，而非擅自选择另一套视觉主题。

- 深色背景 #0F0F23、卡片 #1B1B30、品牌深紫 #1E1B4B、播放强调 #22C55E、正文 #F8FAFC；精确沿用生成 tokens。
- 依照 UX 查询 Focus States/Keyboard Navigation、Progress Indicators/Loading Indicators，保留原生输入、明确状态、无自动播放、可取消、无网络、键盘操作和明显焦点环。
- 适配纯 HTML/CSS/JS（html-tailwind 指南的语义 token / 响应式原则，不引入 Tailwind/CDN）。原始功能不被视觉重构替代。
- 使用真实、抽样的预览 PCM 包络图，非伪造音频图或主观保真衡量；低电平/静音也有正确空状态标识。
- Righteous 和 Poppins 字体取自 [Google Fonts 官方 Righteous](https://raw.githubusercontent.com/google/fonts/main/ofl/righteous/OFL.txt) 及 [Poppins](https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/OFL.txt)；原始 TTF、SIL OFL 1.1 许可证和 SHA256SUMS 在 player/fonts/ 中，单文件 HTML 将字体和许可证都嵌入。软件许可证仍未选择，不与字体许可混淆。中文缺字使用系统回退，不请求网络字体。

0.4 网页工作台没有重新决定视觉主题；复用上述生成 MASTER 和 token。新增真实编码档位、进度与取消、原创示例、下载/试听结果快捷入口和 WAV 导出。使用 skill 的 `file upload progress cancellation --domain ux`（Progress Indicators）及 `form progress button accessible feedback --stack html-tailwind`（Loading states、Button sizing）结果。位流信息独立为后置卡片，移动端可快速跳到试听。界面删除原独立说明块，保留常用播放控件。

验收：实际浏览器尺寸、可操作控件触控面积、键盘焦点、对比度、减少动态效果、字体加载与缩放，见 evidence/v040-ui-visual.json（此前 0.3.2 结果保留为 evidence/v032-ui-visual.json）。此为可复验设计/可访问性检查，并非完整 WCAG 认证。
