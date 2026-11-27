# -*- coding: utf-8 -*-
"""pywebview 后端 API：前端通过 window.pywebview.api 调用。

兼容 Python 3.8；B站走官方 API，其他平台走 yt-dlp 兜底。
"""
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import base64

try:
    import qrcode as _qrcode
    HAS_QR = True
except Exception:
    HAS_QR = False

from bilibili_client import (
    BilibiliClient, BV_RE, URL_RE, strip_html, fmt_count, fmt_duration,
    safe_filename,
)
from ytdlp_helper import YtDlpHelper

QUALITY_KEY = {"高清 1080P": "1080P", "高清 720P": "720P",
               "清晰 480P": "480P", "流畅 360P": "360P"}

SITE_PATTERNS = [
    (r"(bilibili\.com|b23\.tv)", "Bilibili"),
    (r"(youtube\.com|youtu\.be)", "YouTube"),
    (r"(xiaohongshu\.com|xhslink\.com)", "小红书"),
    (r"(douyin\.com|iesdouyin\.com)", "抖音"),
    (r"(kuaishou\.com|gifshow\.com)", "快手"),
    (r"(weibo\.com|weibocdn\.com)", "微博"),
    (r"(twitter\.com|x\.com|t\.co)", "Twitter/X"),
    (r"(youku\.com)", "优酷"),
    (r"(v\.qq\.com|qq\.com)", "腾讯视频"),
    (r"(iqiyi\.com)", "爱奇艺"),
    (r"(mgtv\.com)", "芒果TV"),
    (r"(music\.163\.com)", "网易云音乐"),
    (r"(tiktok\.com)", "TikTok"),
    (r"(instagram\.com)", "Instagram"),
    (r"(vimeo\.com)", "Vimeo"),
    (r"(twitch\.tv)", "Twitch"),
]


def detect_platform(url):
    for pat, name in SITE_PATTERNS:
        if re.search(pat, url, re.I):
            return name
    return "通用网页"


def find_ffmpeg():
    # 优先随包携带的 bin/ffmpeg.exe（兼容 PyInstaller 解包目录）
    here = os.path.dirname(os.path.abspath(__file__))
    bundled = os.path.join(here, "bin", "ffmpeg.exe")
    if os.path.isfile(bundled):
        return bundled
    bundled2 = os.path.join(getattr(sys, "_MEIPASS", here), "bin", "ffmpeg.exe")
    if os.path.isfile(bundled2):
        return bundled2
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


FFMPEG = find_ffmpeg()


class Api:
    def __init__(self):
        self._bili = BilibiliClient()
        self._ytdlp = YtDlpHelper()
        self._window = None
        self._cancel_flag = False
        self._items = []
        self._idc = 0

    def set_window(self, w):
        self._window = w

    # ---------- 前端回推 ----------
    def _push(self, fn, payload):
        try:
            self._window.evaluate_js(
                "window.onPy('%s', %s)" % (fn, json.dumps(payload, ensure_ascii=False)))
        except Exception:
            pass

    def _log(self, text):
        self._push("log", {"text": text, "ts": datetime.datetime.now().strftime("%H:%M:%S")})

    # ---------- 基础 ----------
    def ping(self):
        return "pong"

    def login_status(self):
        ok, uname = self._bili.login_status()
        return {"ok": ok, "uname": uname, "ffmpeg": bool(FFMPEG),
                "ytdlp": self._ytdlp.available()}

    # ---------- 解析 ----------
    def resolve_texts(self, texts):
        threading.Thread(target=self._resolve_worker, args=(texts,), daemon=True).start()
        return {"started": True}

    def _resolve_worker(self, texts):
        bvids = self._bili.extract_bvids(texts)
        other = [u for u in URL_RE.findall(texts)
                 if "bilibili.com" not in u and "b23.tv" not in u]
        self._log("识别到 %d 个B站视频 / %d 个其他平台链接，开始解析…" % (len(bvids), len(other)))
        for bv in bvids:
            try:
                view = self._bili.fetch_view(bv)
                pages = view.get("pages") or []
                if len(pages) > 1:
                    self._log("%s 含 %d 个分P，逐个抓取…" % (bv, len(pages)))
                    for pg in pages:
                        info = self._bili.fetch_video(bv, cid=pg.get("cid"))
                        self._add_bili_items(info)
                else:
                    info = self._bili.fetch_video(bv)
                    self._add_bili_items(info)
            except Exception as e:
                self._log("✗ 解析失败 %s：%s" % (bv, e))
        for url in other:
            try:
                if self._ytdlp.available():
                    info = self._ytdlp.fetch_formats(url)
                    if info.get("ok"):
                        self._add_multi_item(url, info)
                        continue
                    self._log("✗ 多平台解析失败：%s" % str(info.get("error", "?"))[:120])
                else:
                    self._log("✗ 未安装 yt-dlp，无法解析非B站链接")
            except Exception as e:
                self._log("✗ 解析失败 %s：%s" % (url[:60], e))
        self._push("resolveDone", self._summary())

    def _add_bili_items(self, info):
        bvid = info["bvid"]
        title = info["title"]
        if info.get("total_pages", 1) > 1:
            title = "%s · P%d %s" % (title, info["page"], info.get("part", ""))
        streams = info["streams"]
        best = next(iter(streams), None)
        size = streams[best]["size"] if best else 0
        pub = datetime.datetime.fromtimestamp(info["pubdate"]).strftime("%Y-%m-%d") if info.get("pubdate") else "未知"
        st = info.get("stats") or {}
        meta = dict(info)
        meta["raw_url"] = "https://www.bilibili.com/video/%s" % bvid

        self._idc += 1
        vid = self._idc
        self._items.append({"id": vid, "kind": "video", "badge": "视频", "badge_cls": "video",
                            "title": "视频 · %s" % title, "info": info["owner"],
                            "meta": meta, "thumb": info.get("pic"), "checked": True})
        self._idc += 1
        self._items.append({"id": self._idc, "kind": "cover", "badge": "封面", "badge_cls": "img",
                            "title": "封面 · %s" % title, "info": "封面图",
                            "meta": {"url": info.get("pic"), "path": "%s_cover.jpg" % safe_filename(title)},
                            "thumb": info.get("pic"), "checked": True})
        self._idc += 1
        self._items.append({"id": self._idc, "kind": "avatar", "badge": "头像", "badge_cls": "img",
                            "title": "UP主头像 · %s" % info["owner"], "info": info["owner"],
                            "meta": {"url": info.get("face"), "path": "%s_avatar.jpg" % safe_filename(info["owner"])},
                            "thumb": info.get("face"), "checked": True})
        self._idc += 1
        self._items.append({"id": self._idc, "kind": "text_desc", "badge": "简介", "badge_cls": "text",
                            "title": "简介 · %s" % title, "info": "%s · %s · 播放 %s" % (
                                info["owner"], pub, fmt_count(st.get("view"))),
                            "meta": meta, "thumb": None, "checked": True})

    def _add_multi_item(self, url, info):
        self._idc += 1
        self._items.append({"id": self._idc, "kind": "multi", "badge": detect_platform(url),
                            "badge_cls": "multi", "title": "视频 · %s" % info.get("title", "未知"),
                            "info": info.get("uploader", "未知"), "meta": info,
                            "thumb": info.get("thumbnail"), "checked": True})

    def _summary(self):
        return {"count": len(self._items), "items": self._items}

    # ---------- 下载 ----------
    def download(self, ids, options):
        threading.Thread(target=self._download_worker, args=(ids, options), daemon=True).start()
        return {"started": True}

    def cancel(self):
        self._cancel_flag = True

    def _download_worker(self, ids, options):
        if self._window is None:
            self._log("窗口未就绪")
            return
        dest = self._window.create_file_dialog(webview.FOLDER_DIALOG)  # noqa: F821
        if not dest or not dest[0]:
            self._log("已取消选择保存目录")
            return
        dest = dest[0]
        selected = [it for it in self._items if it["id"] in set(ids or [])]
        if not selected:
            self._log("没有勾选任何内容")
            return
        quality = options.get("quality", "最高可用")
        want_thumb = bool(options.get("thumb"))
        want_subs = bool(options.get("subs"))
        want_audio = bool(options.get("audio"))
        self._cancel_flag = False
        total = len(selected)
        for i, it in enumerate(selected):
            if self._cancel_flag:
                self._log("已停止，共完成 %d/%d 项" % (i, total))
                break
            self._push("progress", {"pct": 0, "status": "准备下载 %d/%d：%s" % (i + 1, total, it["title"][:30])})
            try:
                if it["kind"] == "video":
                    out, msg = self._dl_bili_video(it, quality, dest)
                elif it["kind"] == "multi":
                    q = "audio" if want_audio else "best"
                    ok, msg = self._ytdlp.download(it["meta"]["raw_url"], dest, quality=q,
                                                   want_thumbnail=want_thumb, want_subs=want_subs,
                                                   progress_cb=lambda p: self._push("progress", {"pct": p, "status": "下载多平台视频…"}),
                                                   cancel_check=lambda: self._cancel_flag)
                    if not ok:
                        raise RuntimeError(msg)
                    msg = "多平台下载完成：%s" % it["meta"].get("title", "")[:40]
                elif it["kind"] in ("cover", "avatar"):
                    out, msg = self._dl_image(it, dest)
                else:
                    out, msg = self._dl_text(it, dest)
                self._log("✓ [%d/%d] %s" % (i + 1, total, msg))
            except Exception as e:
                self._log("✗ [%d/%d] %s 失败：%s" % (i + 1, total, it["title"][:30], e))
        self._push("progress", {"pct": 100, "status": "下载结束"})
        self._push("downloadDone", {"total": total})

    def _dl_bili_video(self, it, want, dest):
        info = it["meta"]
        streams = info.get("streams") or {}
        qname = None
        if streams:
            if want == "最高可用":
                qname = next(iter(streams))
            else:
                key = QUALITY_KEY.get(want)
                if key:
                    qname = next((n for n in streams if key in n), None) or next(iter(streams))
                else:
                    qname = next(iter(streams))
        if qname is None:
            raise RuntimeError("该视频没有可用播放流（可能需登录）")
        st = streams[qname]
        tmpdir = tempfile.mkdtemp(prefix="mln_tmp_")
        try:
            vpath = os.path.join(tmpdir, "video.m4s")
            self._bili.download_file(st["video"], vpath,
                                     cancel=lambda: self._cancel_flag,
                                     progress=lambda p: self._push("progress", {"pct": p, "status": "下载视频流 %s …" % qname}))
            audio_ok = False
            apath = None
            if FFMPEG and st.get("audio"):
                apath = os.path.join(tmpdir, "audio.m4s")
                try:
                    self._bili.download_file(st["audio"], apath,
                                              cancel=lambda: self._cancel_flag,
                                              progress=lambda p: self._push("progress", {"pct": p, "status": "下载音频流 %s …" % qname}))
                    audio_ok = True
                except Exception:
                    audio_ok = False
            base = safe_filename("%s_%s" % (info["title"], qname))
            if audio_ok:
                out = os.path.join(dest, base + ".mp4")
                sub = subprocess.run([FFMPEG, "-y", "-i", vpath, "-i", apath, "-c", "copy", out],
                                     capture_output=True)
                if sub.returncode == 0:
                    return out, "视频已保存：%s" % os.path.basename(out)
                out = os.path.join(dest, base + "_无音轨.m4s")
                shutil.move(vpath, out)
                return out, "音画合并失败，已保存无音轨视频流：%s" % os.path.basename(out)
            out = os.path.join(dest, base + "_无音轨.m4s")
            shutil.move(vpath, out)
            return out, ("未检测到 ffmpeg，已保存无音轨视频流：%s" % os.path.basename(out)
                         if not FFMPEG else "音频流不可用，已保存无音轨视频流：%s" % os.path.basename(out))
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def _dl_image(self, it, dest):
        m = it["meta"]
        path = os.path.join(dest, m["path"])
        self._bili.download_file(m["url"], path, cancel=lambda: self._cancel_flag)
        return path, "图片已保存：%s" % m["path"]

    def _dl_text(self, it, dest):
        kind = it["kind"]
        m = it["meta"]
        title = safe_filename(m.get("title") or it["title"])
        st = m.get("stats") or {}
        pub = datetime.datetime.fromtimestamp(m["pubdate"]).strftime("%Y-%m-%d") if m.get("pubdate") else "未知"
        if kind == "text_desc":
            lines = ["标题：%s" % m["title"], "UP主：%s" % m["owner"], "发布时间：%s" % pub,
                     "时长：%s" % fmt_duration(m["duration"]),
                     "链接：https://www.bilibili.com/video/%s" % m["bvid"], "",
                     "播放 %s｜点赞 %s｜投币 %s｜收藏 %s｜分享 %s" % (
                         fmt_count(st.get("view")), fmt_count(st.get("like")),
                         fmt_count(st.get("coin")), fmt_count(st.get("favorite")),
                         fmt_count(st.get("share"))), "─" * 40, "", m["desc"]]
            if m.get("tags"):
                lines += ["", "标签：" + "、".join("#%s" % t for t in m["tags"])]
            content = "\n".join(lines)
            fname = "%s_简介.txt" % title
        else:
            parts = []
            for idx, c in enumerate(m.get("comments", []), 1):
                t = datetime.datetime.fromtimestamp(c["time"]).strftime("%Y-%m-%d %H:%M") if c.get("time") else ""
                parts.append("第 %d 条｜%s｜%s\n%s\n" % (idx, c["user"], t, c["text"]) + "─" * 30)
            content = "\n".join(parts)
            fname = "%s_评论.txt" % title
        path = os.path.join(dest, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content + "\n")
        return path, "文本已保存：%s" % fname

    # ---------- 登录 ----------
    def qrcode_login(self):
        if not HAS_QR:
            return {"ok": False, "err": "未安装 qrcode 库"}
        try:
            url, key = self._bili.qrcode_generate()
            img = _qrcode.make(url).convert("RGB")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            data = base64.b64encode(buf.getvalue()).decode()
            return {"ok": True, "key": key, "img": "data:image/png;base64," + data}
        except Exception as e:
            return {"ok": False, "err": str(e)}

    def qrcode_poll(self, key):
        return self._bili.qrcode_poll(key)

    def login_by_cookies(self, cookie_str):
        try:
            uname = self._bili.login_by_cookies(cookie_str)
            self._bili.save_cookies()
            return {"ok": True, "uname": uname}
        except Exception as e:
            return {"ok": False, "err": str(e)}

    def logout(self):
        self._bili.logout()
        return {"ok": True}
