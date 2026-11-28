## v0.2.0 — 多平台真正可用

上一版只有 B 站能下，根因是旧包内**没有 yt-dlp**，前端只能在网页里抓 `og:*` 与 `<video>.src`，而抖音/快手/小红书等平台是 m3u8 / blob 流，抓不到直链。本版把下载能力整体搬到后端 yt-dlp。

### 主要变化
- **后端升级**：Python 3.13 + yt-dlp 2026.11.23，随包 ffmpeg，不依赖本机环境。
- **多平台解析/下载**：快手、小红书、Reddit、Twitter/X、YouTube、Twitch 等走 yt-dlp 解析，视频/封面/简介一并落盘。
- **Cookie 透传**：解析与下载前自动从应用内登录会话导出 Netscape cookie，交给 yt-dlp，解决"需登录"平台取不到高清流。
- **B 站**：优先 H.264(avc1)+AAC（兼容性更好）；元信息接口加超时与重试，偶发超时自动重试。
- **错误中文化**：需登录 / 需代理 / 会员专享 / 地区限制，直接给中文原因。
- **安全加固**：后端仅本机监听 + 随机 token 校验、CORS 白名单（file:// / null）、下载路径规范化。
- **稳定性**：单实例锁、端口自动选择、进程树收尾、日志落盘（日志目录可从托盘打开）。

### Win7 版（同步升级）
- 修掉 Cookie 域被硬编码成 `.bilibili.com` 的 bug：以前除了 B 站，任何平台的 Cookie 都不可能生效。
- 新增「平台 Cookie」导入面板：抖音 / 快手 / 小红书 / TikTok / Twitch / Reddit / X / YouTube / B 站，裸 Cookie 串或 Netscape 文件均可粘贴，解析与下载时按目标 URL 域名自动匹配对应 Cookie。
- yt-dlp 参数补齐：30s socket 超时、extractor 重试、avc1+m4a 优先、Windows 文件名保守处理。
- 错误提示中文化（需登录 / 需代理 / 会员专享 / 地区限制 / a_bogus 风控）。
- 已知限制：Win7 版受 Python 3.8 所限，yt-dlp 只能到 2024.10.22，部分平台的新接口可能解析失败。

### 已知限制
- **抖音**：yt-dlp 的 Douyin extractor 卡在 `a_bogus` 签名风控（详情接口返回空），带完整浏览器 Cookie 亦无效，需等上游修复。
- **TikTok / Twitch**：国内直连不可达，需开启系统代理（应用会自动读取系统代理）。
