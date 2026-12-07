# 网页部署：GitHub Pages / 腾讯 EdgeOne Pages

## 部署产物

网站不依赖 Python、后端、账号、数据库、CDN 字体、API 或环境变量。编码、解码、示例音频和文件下载均由当前浏览器完成。发布端仅提供 HTML、JS、CSS 与本地字体文件。

```sh
node tools/build_web.mjs
python -m http.server 8000 --directory dist/web
```

Node.js 22+，无需安装 npm 依赖。输出目录为 `dist/web`，须包含顶层 `index.html`。线上使用 HTTPS；所有静态路径为相对路径，兼容根域和 GitHub 仓库子路径。未使用 SPA API 路由、代理和 Pages Functions。

## EdgeOne Pages（推荐正式部署）

将公开 GitHub 仓库导入腾讯云 EdgeOne Pages。根目录文件 `edgeone.json` 含以下配置：

| 项目 | 值 |
|---|---|
| 根目录 | 仓库根目录 ./ |
| 框架 | 自定义 / 静态 |
| Node.js | 22.11.0 |
| 安装命令 | `echo No external dependencies` |
| 构建命令 | `node tools/build_web.mjs` |
| 输出目录 | `dist/web` |
| 环境变量 | 无 |

可直接上传已构建的 `dist/web` 文件夹而无需 Git 构建。安全响应头在 EdgeOne 项目配置中；CSP 禁止网络连接，避免第三方访问。构建输出也带有 CSP meta，因而 GitHub Pages 仍有基础约束。禁止外部 iframe 嵌入；若将来需要嵌入，应经审查后单独修改。

官方参考：[EdgeOne Pages 构建指南](https://edgeone.cloud.tencent.com/pages/document/162936788693114880) · [edgeone.json](https://edgeone.cloud.tencent.com/pages/document/162936771610066944)。正式域名、HTTPS、地域选择及账户条件以控制台实际状态为准。

## GitHub Pages（演示地址）

仓库管理员进入 **Settings → Pages → Build and deployment → Source → GitHub Actions**。仓库中的 `.github/workflows/pages.yml` 在 main 推送或手动触发时构建同一份静态目录并部署。工作流执行完成后，应从 Pages 设置复制实际地址，再访问验证。项目站点的常规路径形如 `https://<owner>.github.io/<repository>/`，此示例不是已部署地址。

官方参考：[设置发布源](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)。

## 运行核对

- 无文件时选择“试用示例”；真实编码并生成四秒演示文件，没有自动播放。
- 导入 WAV、选择三个档位、编码、下载 `.wdε`；重新导入，试听并下载 PCM16 WAV。
- 页面成功加载后没有外部 API 调用或媒体上传。可离线继续使用已加载页面。
- 本地用 `python tests/smoke_web.py --engine chromium` 验证网站根路径、项目子路径和导出的离线 HTML；`--engine webkit` 或 `firefox` 可测试其他引擎。此测试不会访问 EdgeOne 或 GitHub 平台。

一次生成多个环境时，应从同一提交重建，不复制第三方样本或私人文件。站点无需包含项目的 Python 源码、证据报告或测试录音。
