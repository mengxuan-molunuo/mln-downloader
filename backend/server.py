"""MLN 后端服务：页面解析 + 资源下载。

仅依赖 Python 3.8 标准库，避免第三方包安装阻塞 MVP。
对外提供本地 HTTP 接口，供 Electron 前端调用。
"""
import argparse
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core.downloader import Downloader
VERSION = "0.1.0"
STATE = {"save_dir": None}


class MLNHandler(BaseHTTPRequestHandler):
    server_version = f"MLNBackend/{VERSION}"

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/health":
            self._send_json({"ok": True, "version": VERSION})
        else:
            self._send_json({"ok": False, "message": "not found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        body = self._read_body()

        if parsed.path == "/parse":
            platform = body.get("platform", "")
            url = body.get("url", "")
            # 前端已在 webview 内抓取好资源信息，后端直接采用并补齐字段
            resources = body.get("resources") or {}
            resources.setdefault("category", platform)
            resources.setdefault("source_url", url)
            self._send_json({"ok": True, "platform": platform, "resources": resources})
            return

        if parsed.path == "/download":
            resources = body.get("resources", {})
            save_dir = body.get("saveDir") or STATE.get("save_dir")
            if not save_dir:
                self._send_json({"ok": False, "message": "未提供保存目录"}, 400)
                return
            STATE["save_dir"] = save_dir
            os.makedirs(save_dir, exist_ok=True)
            downloader = Downloader(save_dir)
            saved = downloader.save_all(resources)
            self._send_json({"ok": True, "saved": saved})
            return

        self._send_json({"ok": False, "message": "not found"}, 404)

    def log_message(self, fmt, *args):
        sys.stdout.write("[backend] %s\n" % (fmt % args))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    port = int(os.environ.get("MLN_BACKEND_PORT", args.port))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), MLNHandler)
    print(f"MLN backend listening on 127.0.0.1:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
