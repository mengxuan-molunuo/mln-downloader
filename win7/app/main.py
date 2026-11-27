# -*- coding: utf-8 -*-
"""MLN Downloader · Win7 版入口（pywebview + Python 3.8）。

启动一个原生桌面窗口加载内置 HTML 界面；后端 API 由 api.Api 暴露给前端。
打包：PyInstaller 单文件，随包携带 ffmpeg。

应急兜底：
- 启动即安装全局异常钩子，关键信息落盘到 %APPDATA%\\MLN\\downloader.log；
- 自检 WebView2 / .NET / 系统代理，结果写入日志；
- Win10 及以上缺少 WebView2 时弹原生提示，避免静默白屏；
- 引擎自动选择：有 WebView2 走 Chromium，缺失时回退 mshtml。
"""
import os
import sys
import platform

import webview

import appdiag
from api import Api

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def resource_path(rel):
    """兼容 PyInstaller 解包目录 _MEIPASS。"""
    if getattr(sys, "_MEIPASS", None):
        return os.path.join(sys._MEIPASS, rel)
    return os.path.join(BASE_DIR, rel)


def _warn_runtime_if_needed():
    """Win10+ 缺少 WebView2 时弹窗提示；Win7 无 WebView2 属正常，不打扰。"""
    try:
        ok, desc = appdiag.check_webview2()
        if ok:
            return
        is_win10_plus = sys.getwindowsversion().major >= 10
        appdiag.log("WARN", "WebView2 不可用：%s" % desc)
        if is_win10_plus:
            appdiag.message_box(
                "MLN Downloader · 运行环境提示",
                "未检测到 WebView2 运行时（%s）。\n\n"
                "界面可能显示异常（空白、按钮错位、弹窗打不开）。\n"
                "请安装 “Microsoft Edge WebView2 Runtime”（x64）后重新打开本程序：\n"
                "developer.microsoft.com/microsoft-edge/webview2/\n\n"
                "若仍有问题，日志见：%s" % (desc, appdiag.log_path()),
                icon=0x30)
    except Exception as e:
        appdiag.log("ERROR", "运行时自检失败：%s" % e)


def main():
    # 1. 先装异常钩子与日志，再做任何初始化
    appdiag.install_excepthook()
    _warn_runtime_if_needed()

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

    # 不传死 gui：pywebview 自动选择引擎（有 WebView2 用 Chromium，否则回退 mshtml）
    appdiag.log("INFO", "启动桌面窗口，平台：%s %s" %
                (platform.platform(), platform.machine()))
    webview.start(api.set_window, window)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        appdiag.log("ERROR", "主流程崩溃：%s" % e)
        appdiag.message_box(
            "MLN Downloader · 启动失败",
            "程序启动时发生错误：\n%s\n\n详情见日志：%s" % (e, appdiag.log_path()),
            icon=0x10)
        raise
