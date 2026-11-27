# MLN Downloader

多平台视频 / 封面 / 头像 / 简介下载工具。架构为 **Electron（JS + HTML 前端，内置浏览器）+ Python 3.8（解析下载后端）**，计划开源发布于 GitHub，按国内版、国外版、通用版分发包。

## 下载

- [Windows 10 / 11 安装包（约 104 MB）](https://github.com/mengxuan-molunuo/mln-downloader/releases/download/v0.1.0/MLN-0.1.0-x64-setup.exe)
- [Windows 7 兼容版（约 60 MB，单文件绿色版）](https://github.com/mengxuan-molunuo/mln-downloader/releases/download/v0.1.0/MLN-0.1.0-win7-x64.exe)
- 可视化下载页：<https://mengxuan-molunuo.github.io/mln-downloader/> · [源文件](docs/index.html) · [Release 页面](https://github.com/mengxuan-molunuo/mln-downloader/releases/tag/v0.1.0)

## 目录结构

```
mln-downloader/
├── frontend/                # Electron 前端
│   ├── main.js              # 主进程：窗口、托盘、拉起 Python 后端
│   ├── preload.js           # 渲染进程桥接
│   ├── package.json
│   └── src/
│       ├── index.html
│       ├── styles.css
│       ├── renderer.js      # 平台切换、解析、下载交互
│       └── assets/
└── backend/                 # Python 3.8 后端
    ├── server.py            # 本地 HTTP 服务（/health /parse /download）
    ├── config.py            # 版本线（cn / global / universal）与平台清单
    ├── core/downloader.py   # 资源下载与元信息落盘
    └── parsers/             # 各平台解析器（占位，待接入真实规则）
```

## 本地运行

### 1. 后端（可单独验证）

```bash
cd backend
py -3.8 server.py --port 8765
# 健康检查：http://127.0.0.1:8765/health
```

### 2. 前端

```bash
cd frontend
npm install
npm start
```

主进程会自动在后台拉起 Python 后端；前端左侧选择平台 → 内置浏览器打开官网 → 进入视频页后自动解析 → 选择保存目录并下载。

## 版本线打包

| 版本线 | 包含平台 | 配置方式 |
|---|---|---|
| 国内版 cn | bilibili、抖音、快手、小红书 | `backend/config.py` 中 `REGION = "cn"` |
| 国外版 global | Twitch、Reddit、TikTok | `REGION = "global"` |
| 通用版 universal | 全部平台 | `REGION = "universal"` |

Electron Builder 按 Windows 7 / 10 / 11 分别产出 `.exe`；构建时按版本线裁剪平台清单与解析模块。

## 当前状态（MVP 骨架）

- 已完成：双栏界面、平台切换、内置 WebView、目录选择、后端健康检查、解析结果面板、下载框架与简介落盘。
- 待接入：各平台真实页面解析（视频地址、封面、作者、简介）、登录态保持、多语言词条、托盘退出细节。

## 合规说明

仅下载用户本人有权保存的公开内容；不提供绕过平台限制、批量搬运或去水印功能。
