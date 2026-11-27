# -*- coding: utf-8 -*-
"""B 站官方 API 客户端（WBI 签名 + 视频分片 + 登录态）。

仅使用公开接口；登录态 Cookie 保存在用户目录，便于下载高清晰度内容。
代码兼容 Python 3.8。
"""
import hashlib
import json
import os
import re
import time
import urllib.parse

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://www.bilibili.com/",
    "Origin": "https://www.bilibili.com",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

API_VIEW = "https://api.bilibili.com/x/web-interface/view"
API_TAGS = "https://api.bilibili.com/x/tag/archive/tags"
API_REPLY = "https://api.bilibili.com/x/v2/reply"
API_PLAYURL = "https://api.bilibili.com/x/player/playurl"
API_PLAYURL_WBI = "https://api.bilibili.com/x/player/wbi/playurl"
API_NAV = "https://api.bilibili.com/x/web-interface/nav"
API_QRCODE_GEN = "https://passport.bilibili.com/x/passport-login/web/qrcode/generate"
API_QRCODE_POLL = "https://passport.bilibili.com/x/passport-login/web/qrcode/poll"

BV_RE = re.compile(r"BV[0-9A-Za-z]{10}")
URL_RE = re.compile(r"https?://[^\s\"'<>，。；、]+")

WBI_SALT = "ea1db124af3c7062474693fa704f4ff8"
WBI_IDX = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
           27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
           37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
           22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52]
COOKIE_FILE = os.path.join(os.path.expanduser("~"), ".mln_crawler", "cookies.json")
LOGIN_COOKIE_KEYS = ("SESSDATA", "bili_jct", "DedeUserID", "DedeUserID__ckMd5")


def norm_pic(u):
    if not u:
        return u
    u = u.strip()
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("http://"):
        return "https://" + u[len("http://"):]
    return u


def strip_html(text):
    return re.sub(r"<[^>]+>", "", text or "").strip()


def fmt_size(num):
    num = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return "%.1f %s" % (num, unit) if unit != "B" else "%d B" % int(num)
        num /= 1024


def fmt_count(num):
    num = int(num or 0)
    if num >= 100000000:
        return "%.2f亿" % (num / 100000000)
    if num >= 10000:
        return "%.1f万" % (num / 10000)
    return str(num)


def fmt_duration(sec):
    sec = int(sec or 0)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return "%02d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


def safe_filename(name, max_len=80):
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", str(name)).strip()
    name = re.sub(r"\s+", " ", name)
    return (name[:max_len] if len(name) > max_len else name) or "untitled"


def describe_request_error(exc):
    """把 requests 异常翻译成可读中文，便于前端/日志定位。"""
    import requests as _rq
    if isinstance(exc, _rq.exceptions.Timeout):
        return "网络请求超时，请检查网络后重试"
    if isinstance(exc, _rq.exceptions.SSLError):
        return "证书校验失败（SSL），可能被安全软件/代理拦截"
    if isinstance(exc, _rq.exceptions.ProxyError):
        return "代理连接失败，请检查系统代理设置"
    if isinstance(exc, _rq.exceptions.ConnectionError):
        return "无法连接到 B 站服务器，可能是网络、防火墙或代理拦截"
    if isinstance(exc, _rq.exceptions.RequestException):
        return "网络请求失败：%s" % (exc or "未知错误")
    return str(exc) or "未知错误"


class BilibiliClient:
    def __init__(self, proxies=None):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        if proxies:
            self.session.proxies.update(proxies)
        self._wbi_keys = None
        self.logged_in = False
        self.logged_uname = ""
        self._init_cookies()
        self.load_cookies()

    def _init_cookies(self):
        try:
            self.session.get("https://www.bilibili.com/", timeout=10)
        except Exception:
            pass

    # ---------- 链接 / BV 提取 ----------
    def extract_bvids(self, text):
        bvids = []
        for url in URL_RE.findall(text or ""):
            if "b23.tv" in url:
                url = self._expand(url)
            m = BV_RE.search(url)
            if m:
                bvids.append(m.group(0))
        for m in BV_RE.finditer(text or ""):
            bv = m.group(0)
            if bv not in bvids:
                bvids.append(bv)
        return bvids

    def _expand(self, url):
        try:
            return self.session.get(url, allow_redirects=True, timeout=10).url
        except Exception:
            return url

    # ---------- WBI 签名 ----------
    @staticmethod
    def _mixin_key(orig):
        return "".join(orig[i] for i in WBI_IDX) + WBI_SALT

    def _wbi_sign(self, params):
        try:
            if self._wbi_keys is None:
                j = self.session.get(API_NAV, timeout=10).json()
                wbi = ((j.get("data") or {}).get("wbi_img")) or {}
                img = wbi.get("img_url", "").rsplit("/", 1)[-1].split(".")[0]
                sub = wbi.get("sub_url", "").rsplit("/", 1)[-1].split(".")[0]
                if not img or not sub:
                    return params
                self._wbi_keys = (img, sub)
            img, sub = self._wbi_keys
            mixin = self._mixin_key(img + sub)
            p = dict(params)
            p["wts"] = int(time.time())
            p = dict(sorted(p.items()))
            p["w_rid"] = hashlib.md5((urllib.parse.urlencode(p) + mixin).encode()).hexdigest()
            return p
        except Exception:
            return params

    # ---------- 信息抓取 ----------
    def fetch_view(self, bvid):
        try:
            r = self.session.get(API_VIEW, params={"bvid": bvid}, timeout=15)
            j = r.json()
        except Exception as e:
            raise RuntimeError(describe_request_error(e))
        if j.get("code") != 0:
            raise RuntimeError("%s %s" % (j.get("code"), j.get("message", "获取视频信息失败")))
        return j["data"]

    def fetch_video(self, bvid, pindex=1, cid=None):
        view = self.fetch_view(bvid)
        pages = view.get("pages") or []
        pg = None
        for p in pages:
            if cid and p.get("cid") == cid:
                pg = p
                break
            if not cid and p.get("page") == pindex:
                pg = p
                break
        if pg is None and pages:
            pg = pages[0]
        cid = (pg or {}).get("cid") or view.get("cid")
        part = (pg or {}).get("part") or ""
        duration = (pg or {}).get("duration") or view.get("duration", 0)
        info = {
            "bvid": bvid, "cid": cid, "page": (pg or {}).get("page", pindex), "part": part,
            "title": view.get("title", "未命名视频"),
            "desc": (view.get("desc") or "").strip() or "（视频暂无简介）",
            "pic": norm_pic(view.get("pic")),
            "face": norm_pic((view.get("owner") or {}).get("face")),
            "owner": (view.get("owner") or {}).get("name", "未知UP主"),
            "pubdate": view.get("pubdate", 0), "duration": duration,
            "stats": view.get("stat", {}), "total_pages": len(pages),
            "tags": [], "comments": [], "streams": {},
        }
        info["tags"] = self._fetch_tags(bvid)
        info["comments"] = self._fetch_comments(cid, 6)
        info["streams"] = self._fetch_streams(bvid, cid)
        return info

    def _fetch_tags(self, bvid):
        try:
            r = self.session.get(API_TAGS, params={"bvid": bvid}, timeout=10)
            j = r.json()
            if j.get("code") == 0:
                return [t.get("tag_name", "") for t in (j.get("data") or []) if t.get("tag_name")]
        except Exception:
            pass
        return []

    def _fetch_comments(self, cid, count):
        out = []
        if not cid:
            return out
        try:
            r = self.session.get(API_REPLY, params={"type": 1, "oid": cid, "sort": 2, "ps": count}, timeout=10)
            j = r.json()
            if j.get("code") == 0:
                for rep in (j.get("data") or {}).get("replies") or []:
                    out.append({
                        "user": (rep.get("member") or {}).get("uname", "匿名"),
                        "time": rep.get("ctime", 0),
                        "text": strip_html((rep.get("content") or {}).get("message", "")),
                    })
        except Exception:
            pass
        return out

    @staticmethod
    def _quality_name(code):
        return {
            127: "超清 8K", 126: "杜比视界", 125: "杜比全景声", 120: "超清 4K",
            116: "高清 1080P60", 112: "高清 1080P+", 80: "高清 1080P",
            74: "高清 720P60", 64: "高清 720P", 32: "清晰 480P", 16: "流畅 360P",
        }.get(code)

    def _fetch_streams(self, bvid, cid):
        streams = {}
        if not cid:
            return streams
        for api, sign in ((API_PLAYURL_WBI, True), (API_PLAYURL, False)):
            try:
                params = {"bvid": bvid, "cid": cid, "fnval": 4048, "fourk": 1}
                if sign:
                    params = self._wbi_sign(params)
                r = self.session.get(api, params=params, timeout=15)
                j = r.json()
                if j.get("code") != 0:
                    continue
                dash = (j.get("data") or {}).get("dash") or {}
                audios = dash.get("audio") or []
                audio = max(audios, key=lambda a: a.get("bandwidth", 0), default=None)
                got = False
                for v in dash.get("video") or []:
                    name = self._quality_name(v.get("id"))
                    vurl = v.get("baseUrl") or v.get("base_url")
                    if not name or not vurl:
                        continue
                    aurl = (audio.get("baseUrl") or audio.get("base_url")) if audio else None
                    size = (v.get("size") or 0) + (audio.get("size") or 0 if audio else 0)
                    if name not in streams:
                        streams[name] = {"video": vurl, "audio": aurl, "size": size}
                        got = True
                if got or streams:
                    break
            except Exception:
                continue
        return streams

    # ---------- 登录态 ----------
    def login_status(self):
        try:
            j = self.session.get(API_NAV, timeout=10).json()
            d = j.get("data") or {}
            if j.get("code") == 0 and d.get("isLogin"):
                self.logged_in = True
                self.logged_uname = d.get("uname", "已登录")
                return True, self.logged_uname
        except Exception:
            pass
        self.logged_in = False
        self.logged_uname = ""
        return False, ""

    def save_cookies(self):
        data = {}
        for k in LOGIN_COOKIE_KEYS:
            v = self.session.cookies.get(k)
            if v:
                data[k] = v
        if not data.get("SESSDATA"):
            return False
        try:
            os.makedirs(os.path.dirname(COOKIE_FILE), exist_ok=True)
            with open(COOKIE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception:
            return False

    def load_cookies(self):
        if not os.path.exists(COOKIE_FILE):
            return False
        try:
            with open(COOKIE_FILE, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not data.get("SESSDATA"):
                return False
            for k, v in data.items():
                self.session.cookies.set(k, v, domain=".bilibili.com")
            ok, _ = self.login_status()
            return ok
        except Exception:
            return False

    def logout(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self._init_cookies()
        self._wbi_keys = None
        self.logged_in = False
        self.logged_uname = ""
        try:
            if os.path.exists(COOKIE_FILE):
                os.remove(COOKIE_FILE)
        except Exception:
            pass

    @staticmethod
    def _parse_cookie_str(cookie_str):
        cookies = {}
        for part in re.split(r"[;,]", cookie_str or ""):
            part = part.strip()
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k, v = k.strip(), v.strip().strip("\"'")
            if not k or not v:
                continue
            if k.lower() in ("path", "domain", "expires", "max-age",
                             "samesite", "secure", "httponly"):
                continue
            cookies[k] = v
        return cookies

    def login_by_cookies(self, cookie_str):
        cookies = self._parse_cookie_str(cookie_str)
        if not cookies:
            raise RuntimeError("未能从输入中解析出有效的 Cookie")
        for k, v in cookies.items():
            self.session.cookies.set(k, v, domain=".bilibili.com")
        ok, uname = self.login_status()
        if not ok:
            raise RuntimeError("Cookie 无效或已过期，请重新从浏览器复制")
        return uname

    def qrcode_generate(self):
        try:
            r = self.session.get(API_QRCODE_GEN, timeout=10)
            j = r.json()
        except Exception as e:
            raise RuntimeError(describe_request_error(e))
        if j.get("code") != 0:
            raise RuntimeError(j.get("message", "二维码生成失败"))
        d = j.get("data") or {}
        return d.get("url"), d.get("qrcode_key")

    def qrcode_poll(self, key):
        r = self.session.get(API_QRCODE_POLL, params={"qrcode_key": key}, timeout=10)
        j = r.json()
        if j.get("code") != 0:
            return "fail", j.get("message", "轮询失败")
        code = (j.get("data") or {}).get("code")
        if code == 86101:
            return "wait", "等待扫码：请用手机 B 站 App 扫描二维码"
        if code == 86090:
            return "scan", "已扫码，请在手机上确认登录"
        if code == 86038:
            return "expired", "二维码已过期，请点击刷新"
        if code == 0:
            return "ok", "登录成功"
        return "wait", "等待扫码…"

    def _direct_session(self):
        """构造一个绕过系统代理的直连会话（代理切断 TLS 时兜底用）。"""
        s = requests.Session()
        s.headers.update(HEADERS)
        s.trust_env = False
        s.proxies = {"http": None, "https": None}
        for ck in self.session.cookies:
            try:
                s.cookies.set(ck.name, ck.value, domain=ck.domain or ".bilibili.com")
            except Exception:
                pass
        return s

    def download_file(self, url, path, cancel=None, progress=None, direct=False):
        sess = self._direct_session() if direct else self.session
        with sess.get(url, stream=True, timeout=30) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length") or 0)
            done = 0
            with open(path, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if cancel is not None and cancel():
                        raise RuntimeError("已取消")
                    if chunk:
                        f.write(chunk)
                        done += len(chunk)
                        if progress and total:
                            progress(done / total * 100)
            if progress:
                progress(100)
        return path
