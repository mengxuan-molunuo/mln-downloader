# MLN Downloader

多平台视频 / 封面 / 简介下载工具。架构为 **Electron（JS + HTML 前端，内置浏览器）+ Python 后端（yt-dlp 解析 + ffmpeg 合流）**，按国内版、国外版、通用版分发包。

## 下载

- Windows 10 / 11 安装包：<https://github.com/mengxuan-molunuo/mln-downloader/releases>
- Windows 7 兼容版（单文件绿色版）：同上 Release 页
- 可视化下载页：<https://mengxuan-molunuo.github.io/mln-downloader/>

## v0.2.0 主要变化

- 后端升级到 **Python 3.13 + yt-dlp 2026.11.23**（旧 3.8 环境的 yt-dlp 停在 2024.10.22，已无法解析 B 站新版播放器）。
- 新增**登录态透传**：主进程从内置浏览器（`persist:mln` 会话）导出该平台 Cookie，交给 yt-dlp 使用，抖音 / 快手 / 小红书 / TikTok 等在登录后才有机会解析。
- 解析失败会回传**中文原因**（需要登录 / 需要代理 / 地址无效 / 合流失败），前端状态栏与预览面板直接显示。
- 下载编码优先 **H.264（avc1）+ AAC**，避免 AV1 在旧播放器/微信里无法播放。
- 后端接口增加本机 **Token 校验**，CORS 仅放行 Electron 来源，防止本机其它网页写盘。
- 去掉内置浏览器对摄像头/麦克风的权限申请；关闭窗口改为托盘提示。
- 单实例锁、后端端口自动避让、后端进程树清理、日志落盘（`%APPDATA%\MLN Downloader\logs`）。

### 各平台现状

| 平台 | 现状 |
|---|---|
| bilibili | 可用（公开视频已验证：解析 + 1080P 合流 + 音轨） |
| 小红书 / 快手 / Reddit | 走 yt-dlp，登录后可用；公开内容部分可直接解析 |
| TikTok / Twitch | 域名直连不通，**必须开系统代理** |
| 抖音 | 抖音 web 端增加了请求签名（a_bogus），yt-dlp 目前拿不到 `aweme/detail`，即使带 Cookie 也会失败；后续需等待 yt-dlp 适配或改用其它方案 |

## Win7 版（`win7/`）

pywebview + Python 3.8 单文件版，供 Windows 7 / 8 或装不上新运行时的机器使用。

- B 站走官方 API（扫码 / Cookie 登录）；其它平台走 yt-dlp（受 3.8 限制停在 2024.10.22）。
- **平台 Cookie 导入**：登录弹窗的「平台 Cookie」页签可直接粘贴 B 站 / 抖音 / 快手 / 小红书 / TikTok / Twitch / Reddit / X / YouTube 的 Cookie，裸串（`k=v; k=v`）或 Netscape 文件内容都行；保存后按目标 URL 的域名自动匹配对应 Cookie 文件。
  （旧版把 cookie 域硬编码成 `.bilibili.com`，导致除 B 站外所有平台的 Cookie 都不生效，已修复。）
- yt-dlp 参数：30s socket 超时、extractor 重试、`avc1+m4a` 优先、`windowsfilenames` 保守命名。
- 已知限制：yt-dlp 版本停在 2024.10.22（Python 3.8 上限），部分平台新接口可能解析失败；抖音同样受 a_bogus 限制。

## 目录结构

```
mln-downloader/
├── frontend/                # Electron 前端
│   ├── main.js              # 主进程：窗口、托盘、拉起后端、导出 Cookie
│   ├── preload.js           # 渲染进程桥接
│   ├── package.json
│   └── src/
│       ├── index.html
│       ├── styles.css
│       └── renderer.js      # 平台切换、解析、下载交互
└── backend/                 # Python 后端
    ├── server.py            # 本地 HTTP 服务（/health /parse /download）
    ├── config.py            # 版本线（cn / global / universal）与平台清单
    ├── core/downloader.py   # 资源下载与元信息落盘
    ├── core/video_extractor.py  # yt-dlp 解析 + ffmpeg 合流 + Cookie/代理
    ├── bin/ffmpeg.exe       # 随包 ffmpeg
    └── venv313/             # 随包 Python 3.13 环境（含 yt-dlp）

win7/                        # Windows 7 版（pywebview + Python 3.8）
└── app/
    ├── main.py              # 入口：pywebview 窗口 + 引擎自选
    ├── api.py               # 暴露给前端的 API（解析 / 下载 / Cookie）
    ├── ytdlp_helper.py     # 多平台解析下载 + 平台 Cookie 域名匹配
    ├── bilibili_client.py  # B 站官方 API
    ├── ui/                 # 内置界面
    └── MLN-Win7.spec       # PyInstaller 打包配置
```

## 本地运行

```bash
# 后端（需先准备 venv313）
cd backend
py -3.13 -m venv venv313
venv313\Scripts\pip install yt-dlp
venv313\Scripts\python server.py --port 8765

# 前端
cd frontend
npm install
npm start
```

主进程自动拉起后端；左侧选平台 → 内置浏览器打开官网 → 进入视频页自动解析 → 选目录下载。

## 版本线打包

| 版本线 | 包含平台 | 配置方式 |
|---|---|---|
| 国内版 cn | bilibili、抖音、快手、小红书 | `backend/config.py` 中 `REGION = "cn"` |
| 国外版 global | Twitch、Reddit、TikTok | `REGION = "global"` |
| 通用版 universal | 全部平台 | `REGION = "universal"` |

## 合规说明

仅下载用户本人有权保存的公开内容；不提供绕过平台限制、批量搬运或去水印功能。
