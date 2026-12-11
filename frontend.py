"""Serve the static frontend on a port independent from the API."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

WEB = Path(__file__).with_name("web")
FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
         "/app.js": ("app.js", "text/javascript"), "/graph": ("graph.html", "text/html"),
         "/graph.js": ("graph.js", "text/javascript"),
         "/topics": ("knowledge.html", "text/html"), "/compare": ("knowledge.html", "text/html"),
         "/knowledge.js": ("knowledge.js", "text/javascript"),
         "/knowledge-ui.js": ("knowledge-ui.js", "text/javascript"),
         "/vendor/markdown-it.js": ("vendor/markdown-it.js", "text/javascript")}


def origin_url(value):
    parts = urlsplit(value)
    if (parts.scheme not in {"http", "https"} or not parts.hostname
            or not parts.netloc or parts.username is not None or parts.path
            or parts.query or parts.fragment or not value.isascii()
            or any(char.isspace() or char in ";'\\" for char in value)):
        raise ValueError("请输入 HTTP Origin，例如 http://127.0.0.1:8000")
    return value


def asset(path, api_origin=""):
    if path == "/api-config.js":
        script = "window.CLINIC_API_ORIGIN = " + json.dumps(api_origin) + ";"
        return script.encode(), "text/javascript"
    filename, media_type = FILES[path]
    return (WEB / filename).read_bytes(), media_type


class FrontendHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.partition("?")[0]
        if path not in FILES and path != "/api-config.js":
            self.send_error(404)
            return
        content, media_type = asset(path, self.server.api_origin)
        self.send_response(200)
        self.send_header("Content-Type", media_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         f"default-src 'self'; connect-src {self.server.api_origin}; "
                         "base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(content)


def create_frontend(port, api_origin):
    api_origin = origin_url(api_origin)
    server = ThreadingHTTPServer(("127.0.0.1", port), FrontendHandler)
    server.api_origin = api_origin
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5173)
    parser.add_argument("--api-origin", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    try:
        server = create_frontend(args.port, args.api_origin)
    except ValueError as exc:
        parser.error(str(exc))
    with server:
        print(f"前端已启动：http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
