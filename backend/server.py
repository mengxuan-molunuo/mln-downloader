"""MLN 后端服务：页面解析 + 资源下载。

对外只监听 127.0.0.1，并要求主进程下发的 X-MLN-Token，
避免本机其它网页/程序借用后端往任意目录写文件。
"""
import argparse
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core.downloader import Downloader
from core import video_extractor

VERSION = "0.2.0"
STATE = {"save_dir": None}
TOKEN = os.environ.get("MLN_TOKEN", "")

_LOG_PATH = os.environ.get("MLN_LOG_PATH", "")


def log(msg: str) -> None:
    line = "[backend] %s" % msg
    print(line)
    if _LOG_PATH:
        try:
            with open(_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass


class MLNHandler(BaseHTTPRequestHandler):
    server_version = "MLNBackend/%s" % VERSION

    # ---------- 基础工具 ----------
    def _cors_origin(self):
        """只放行 Electron（file:// / null）来源，其它网页的跨域请求一律不放行。"""
        origin = self.headers.get("Origin", "")
        if origin in ("null",) or origin.startswith("file://"):
            return origin
        return ""

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        origin = self._cors_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length == 0 or length > 8 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def _authorized(self):
        if not TOKEN:
            return True
        return self.headers.get("X-MLN-Token", "") == TOKEN

    def do_OPTIONS(self):
        self.send_response(204)
        origin = self._cors_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-MLN-Token")
        self.end_headers()

    # ---------- 路由 ----------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/health":
            self._send_json({
                "ok": True,
                "version": VERSION,
                "ytdlp": video_extractor.version(),
                "ytdlpReady": video_extractor.available(),
                "ffmpeg": video_extractor.ffmpeg_ready(),
                "proxy": video_extractor._system_proxy(),
            })
        elif parsed.path == "/logpath":
            self._send_json({"ok": True, "path": _LOG_PATH})
        else:
            self._send_json({"ok": False, "message": "not found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if not self._authorized():
            self._send_json({"ok": False, "message": "未授权调用"}, 403)
            return
        body = self._read_body()

        if parsed.path == "/parse":
            platform = body.get("platform", "")
            url = body.get("url", "")
            cookies_file = body.get("cookiesFile", "")
            resources = body.get("resources") or {}
            resources.setdefault("category", platform)
            resources.setdefault("source_url", url)

            if url and url.startswith("http") and video_extractor.available():
                probe = video_extractor.probe(url, cookies_file=cookies_file)
                if probe.get("extractable"):
                    resources["title"] = resources.get("title") or probe.get("title", "")
                    resources["author"] = resources.get("author") or probe.get("author", "")
                    resources["cover"] = resources.get("cover") or probe.get("cover", "")
                    resources["duration"] = probe.get("duration", "")
                    resources["source_url"] = probe.get("source_url") or url
                    resources["video"] = "可解析视频流（yt-dlp）"
                    resources["error"] = ""
                else:
                    resources.setdefault("video", "")
                    resources["error"] = probe.get("error", "")
            else:
                resources["error"] = "yt-dlp 不可用，无法解析视频"
            self._send_json({"ok": True, "platform": platform, "resources": resources})
            return

        if parsed.path == "/download":
            resources = body.get("resources", {})
            save_dir = body.get("saveDir") or STATE.get("save_dir")
            cookies_file = body.get("cookiesFile", "")
            if not save_dir:
                self._send_json({"ok": False, "message": "未提供保存目录"}, 400)
                return
            STATE["save_dir"] = save_dir
            os.makedirs(save_dir, exist_ok=True)
            downloader = Downloader(save_dir)
            saved = downloader.save_all(resources, cookies_file=cookies_file)
            vres = downloader.last_video_result or {}
            video_ok = bool(vres.get("ok"))
            message = ""
            if not video_ok:
                message = vres.get("error") or vres.get("message") or \
                    "未生成 MP4：该页面可能没有公开视频流"
            log("download -> %s | %s" % (save_dir, message or "ok"))
            self._send_json({
                "ok": True,
                "saved": saved,
                "videoOk": video_ok,
                "message": message,
            })
            return

        self._send_json({"ok": False, "message": "not found"}, 404)

    def log_message(self, fmt, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    port = int(os.environ.get("MLN_BACKEND_PORT", args.port))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), MLNHandler)
    log("listening on 127.0.0.1:%d | yt-dlp %s | ffmpeg %s" % (
        port, video_extractor.version() or "未就绪",
        "就绪" if video_extractor.ffmpeg_ready() else "缺失"))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
