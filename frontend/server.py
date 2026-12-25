"""仅本机使用的标准库 HTTP 网页操作台。启动：python frontend/server.py"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import RLock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from frontend.console import Console
from frontend.comparison import compare

STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/index.html": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8")}
WEB_ROOT = Path(__file__).resolve().parent


def make_server(port=8765, demo=True):
    console = Console(demo=demo)
    lock = RLock()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, data, mime, status=200, download=None):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if download:
                self.send_header("Content-Disposition", f'attachment; filename="{download}"')
            self.end_headers()
            self.wfile.write(data)

        def _json(self, obj, status=200, download=None):
            self._send(json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                       "application/json; charset=utf-8", status, download)

        def do_GET(self):
            route = urlsplit(self.path).path
            if route in STATIC:
                name, mime = STATIC[route]
                self._send((WEB_ROOT/name).read_bytes(), mime)
            elif route in ("/api/state", "/api/export"):
                with lock:
                    self._json(console.state(full_log=route == "/api/export"),
                               download="agentswitch_session.json" if route == "/api/export" else None)
            else:
                self._json({"error": "页面不存在"}, 404)

        def do_POST(self):
            if urlsplit(self.path).path != "/api/action":
                self._json({"error": "接口不存在"}, 404)
                return
            try:
                if self.headers.get_content_type() != "application/json":
                    raise ValueError("请求类型必须为 application/json")
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise ValueError("请求大小不合规")
                body = json.loads(self.rfile.read(length))
                if isinstance(body, dict) and body.get("action") == "compare":
                    # 已写入的日志不会再修改。复制列表后释放锁，避免占用交互会话。
                    with lock:
                        history = list(console.logs)
                    self._json(compare(history))
                    return
                with lock:
                    console.command(body)
                    self._json(console.state())
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, 400)

        def log_message(self, format, *args):
            # 操作台事件保留在 session 日志，避免轮询不断占用终端。
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.console = console
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--empty", action="store_true", help="启动时仅注册节点，不加载演示任务")
    args = parser.parse_args()
    server = make_server(args.port, demo=not args.empty)
    print(f"AgentSwitch 操作台： http://127.0.0.1:{server.server_port}/", flush=True)
    print("按 Ctrl+C 停止。会话在内存中；可先从网页导出事件日志。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
