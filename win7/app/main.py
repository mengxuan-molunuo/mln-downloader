# -*- coding: utf-8 -*-
"""MLN Downloader · Win7 版入口（pywebview + Python 3.8）。

启动一个原生桌面窗口加载内置 HTML 界面；后端 API 由 api.Api 暴露给前端。
打包：PyInstaller 单文件，随包携带 ffmpeg。
"""
import os
import sys

import webview

from api import Api

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def resource_path(rel):
    """兼容 PyInstaller 解包目录 _MEIPASS。"""
    if getattr(sys, "_MEIPASS", None):
        return os.path.join(sys._MEIPASS, rel)
    return os.path.join(BASE_DIR, rel)


def main():
    api = Api()
    window = webview.create_window(
        "MLN Downloader",
        resource_path(os.path.join("ui", "index.html")),
        width=1280,
        height=820,
        min_size=(1024, 640),
        background_color="#15161a",
        js_api=api,
    )
    api.set_window(window)
    # gui="edgechromium" 调用系统 WebView2；无 WebView2 时回退 WinForms 原生控件
    webview.start(api.set_window, window, gui="edgechromium")


if __name__ == "__main__":
    main()
