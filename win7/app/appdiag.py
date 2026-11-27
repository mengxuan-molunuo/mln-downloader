# -*- coding: utf-8 -*-
"""应急兜底模块：运行时自检、日志落盘、异常钩子、系统代理读取。

打包后的 exe 为 console=False，stderr 不可见；所有关键信息统一写到
%APPDATA%\\MLN\\downloader.log，便于在出问题的机器上回看根因。
兼容 Python 3.8 / Windows 7 及以上。
"""
import os
import sys
import ctypes
import traceback
import winreg
import platform
from datetime import datetime

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

APP_NAME = "MLN"


def app_data_dir():
    """返回程序数据目录（%APPDATA%\\MLN），不存在则创建。"""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_NAME)
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def log_path():
    return os.path.join(app_data_dir(), "downloader.log")


# ---------------------------------------------------------------------------
# 日志落盘
# ---------------------------------------------------------------------------

_LOG_BUF = []  # 内存缓冲，供诊断接口回读尾部


def log(level, msg):
    """写一条日志到文件与内存缓冲。level: INFO/WARN/ERROR。"""
    line = "[%s] [%s] %s" % (
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"), level, msg)
    _LOG_BUF.append(line)
    if len(_LOG_BUF) > 500:
        del _LOG_BUF[:100]
    try:
        with open(log_path(), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    return line


def tail_log(n=80):
    """读取日志尾部 n 行（优先文件，失败用内存缓冲）。"""
    try:
        with open(log_path(), "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        return "".join(lines[-n:]).strip()
    except Exception:
        return "\n".join(_LOG_BUF[-n:])


# ---------------------------------------------------------------------------
# 运行时自检（口径对齐 pywebview winforms._is_chromium）
# ---------------------------------------------------------------------------

_WV2_GUIDS = [
    ("{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}", "WebView2 Runtime"),
    ("{2CD8A007-E189-409D-A2C8-9AF4EF3C72AA}", "WebView2 Beta"),
    ("{0D50BFEC-CD6A-4F9A-964C-C7416E3ACB10}", "WebView2 Developer"),
    ("{65C35B14-6C1D-4122-AC46-7148CC9D6497}", "WebView2 Canary"),
]


def _edge_build(key_type, guid):
    try:
        if platform.machine() == "x86" or key_type == "HKEY_CURRENT_USER":
            sub = r"Microsoft\EdgeUpdate\Clients\%s" % guid
        else:
            sub = r"WOW6432Node\Microsoft\EdgeUpdate\Clients\%s" % guid
        with winreg.OpenKey(getattr(winreg, key_type), r"SOFTWARE\%s" % sub) as k:
            build, _ = winreg.QueryValueEx(k, "pv")
            return str(build)
    except Exception:
        return "0"
    return "0"


def check_dotnet():
    """返回 (是否满足 4.6.2+, Release 版本号字符串)。"""
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full") as k:
            release, _ = winreg.QueryValueEx(k, "Release")
        return (int(release) >= 394802, str(release))
    except Exception:
        return False, "未检测到"


def check_webview2():
    """返回 (是否可用, 版本/说明)。"""
    dotnet_ok, _ = check_dotnet()
    if not dotnet_ok:
        return False, ".NET Framework 4.6.2 或以上未安装"
    for guid, desc in _WV2_GUIDS:
        for kt in ("HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE"):
            build = _edge_build(kt, guid)
            if build and build != "0":
                # 86.0.622.0 为 WebView2 最低可用版本
                if _version_ge(build, "86.0.622.0"):
                    return True, "%s %s" % (desc, build)
    return False, "未检测到 WebView2 Runtime"


def _version_ge(a, b):
    pa = (a.split(".") + ["0", "0", "0", "0"])[:4]
    pb = (b.split(".") + ["0", "0", "0", "0"])[:4]
    for x, y in zip(pa, pb):
        try:
            if int(x) > int(y):
                return True
            if int(x) < int(y):
                return False
        except ValueError:
            pass
    return True


# ---------------------------------------------------------------------------
# 系统代理（读取 Windows Internet 设置，兼容公司代理环境）
# ---------------------------------------------------------------------------

def read_system_proxy():
    """返回 requests 可用的 proxies 字典；无代理返回 None。"""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as k:
            enable, _ = winreg.QueryValueEx(k, "ProxyEnable")
            if not enable:
                return None
            server, _ = winreg.QueryValueEx(k, "ProxyServer")
        if not server:
            return None
        server = str(server).strip()
        # 形如 http=127.0.0.1:7890;https=127.0.0.1:7890
        proxies = {}
        if "=" in server and ";" in server:
            for part in server.split(";"):
                if "=" in part:
                    scheme, addr = part.split("=", 1)
                    proxies[scheme.strip()] = addr.strip()
        else:
            proxies["http"] = server
            proxies["https"] = server
        # 补全缺省 scheme
        if proxies.get("http") and not proxies["http"].startswith("http"):
            proxies["http"] = "http://" + proxies["http"]
        if proxies.get("https") and not proxies["https"].startswith("http"):
            proxies["https"] = "http://" + proxies["https"]
        return proxies or None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 弹窗 / 异常钩子
# ---------------------------------------------------------------------------

def message_box(title, text, icon=0x40):
    """原生 MessageBox 弹窗。icon: 0x10 错误, 0x40 信息, 0x30 警告。"""
    try:
        ctypes.windll.user32.MessageBoxW(0, str(text), str(title), icon | 0x1000)
    except Exception:
        pass


def system_info():
    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "frozen": bool(getattr(sys, "frozen", False)),
        "meipass": getattr(sys, "_MEIPASS", ""),
        "app_data": app_data_dir(),
        "log": log_path(),
    }


def install_excepthook():
    """安装全局未捕获异常钩子，写入日志文件。"""
    def _hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            return
        msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        log("ERROR", "未捕获异常:\n" + msg)

    sys.excepthook = _hook
    log("INFO", "程序启动，诊断钩子已安装。")
    log("INFO", "系统信息: %s" % system_info())
    ok, desc = check_webview2()
    log("INFO", "WebView2 检测: %s (%s)" % ("可用" if ok else "缺失", desc))
    proxies = read_system_proxy()
    log("INFO", "系统代理: %s" % (proxies if proxies else "无"))
    return ok, desc


def safe_worker(fn):
    """包装后台线程函数：捕获异常并写日志，避免线程静默死掉。"""
    def wrapper(*args, **kwargs):
        try:
            fn(*args, **kwargs)
        except Exception as e:
            log("ERROR", "后台任务异常: %s\n%s" % (e, traceback.format_exc()))
    return wrapper
