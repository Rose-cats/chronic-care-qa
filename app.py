"""Local educational web application. Run: python app.py."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os

from clinic import Clinic
from config import load_env
from frontend import FILES, asset, origin_url

MAX_HISTORY = 8


def valid_question(value):
    return (isinstance(value, str) and 1 <= len(value.strip()) <= 300
            and bool(value.encode("utf-8")))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Do not record questions or IP addresses.

    def send_data(self, status, content, media_type):
        self.send_response(status)
        self.send_header("Content-Type", media_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        if self.server.api_only and self.path.startswith("/api/"):
            self.send_header("Vary", "Origin")
            if self.headers.get("Origin") == self.server.frontend_origin:
                self.send_header("Access-Control-Allow-Origin", self.server.frontend_origin)
                if self.command == "OPTIONS":
                    self.send_header("Access-Control-Allow-Methods", "GET, POST")
                    self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, result):
        self.send_data(status, json.dumps(result, ensure_ascii=False).encode(), "application/json")

    def do_GET(self):
        path = self.path.partition("?")[0]
        if not self.server.api_only and (path in FILES or path == "/api-config.js"):
            self.send_data(200, *asset(path))
        elif self.path == "/api/knowledge":
            graph = self.server.clinic.kg
            self.send_json(200, {
                "nodes": len(graph.entities), "edges": len(graph.edges),
                "docs": len(graph.documents), "mode": graph.mode,
                "sources": list({row["source"]: {"name": row["source_name"], "url": row["url"]}
                                 for row in graph.documents.values()}.values()),
            })
        elif self.path == "/api/graph":
            try:
                snapshot = self.server.clinic.kg.snapshot()
            except Exception as exc:
                logging.error("图谱加载失败：%s", type(exc).__name__)
                self.send_json(503, {"error": "图谱暂不可用，请检查 Neo4j 连接。"})
                return
            self.send_json(200, snapshot)
        else:
            self.send_json(404, {"error": "找不到页面。"})

    def do_OPTIONS(self):
        if not self.server.api_only or self.path not in {"/api/knowledge", "/api/graph", "/api/ask"}:
            self.send_json(404, {"error": "找不到接口。"})
        elif self.headers.get("Origin") != self.server.frontend_origin:
            self.send_json(403, {"error": "该前端来源未配置。"})
        else:
            self.send_data(204, b"", "text/plain")

    def do_POST(self):
        if self.path != "/api/ask":
            self.send_json(404, {"error": "找不到接口。"})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "请使用 JSON 提交问题。"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 32768:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            question = body.get("question") if isinstance(body, dict) else None
            if not valid_question(question):
                raise ValueError
        except (UnicodeError, ValueError):
            self.send_json(400, {"error": "请输入 1 至 300 个字符的问题。"})
            return
        history = body.get("history", [])
        try:
            if (not isinstance(history, list) or len(history) > MAX_HISTORY
                    or not all(valid_question(item) for item in history)):
                raise ValueError
        except (UnicodeError, ValueError):
            self.send_json(400, {"error": "对话上下文最多包含 8 条问题，每条 1 至 300 个字符。"})
            return
        try:
            answer = self.server.clinic.ask(question.strip(), history)
        except Exception as exc:
            logging.error("问答失败：%s", type(exc).__name__)
            self.send_json(503, {"error": "检索服务暂不可用。已启用 Neo4j 时，请检查连接与导入状态。"})
            return
        self.send_json(200, answer)


def create_server(port=8765, *, api_only=False, frontend_origin="http://127.0.0.1:5173"):
    clinic = Clinic()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        if clinic.kg.driver:
            clinic.kg.driver.close()
        raise
    server.clinic = clinic
    server.api_only = api_only
    server.frontend_origin = frontend_origin
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int)
    parser.add_argument("--api-only", action="store_true", help="读取 .env 并单独启动后端 API")
    args = parser.parse_args()
    frontend_origin = "http://127.0.0.1:5173"
    if args.api_only:
        try:
            load_env(("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY", "NEO4J_URI", "NEO4J_PASSWORD"))
            frontend_origin = origin_url(os.getenv("FRONTEND_ORIGIN", frontend_origin))
        except ValueError as exc:
            parser.error(str(exc))
    default_port = 8000 if args.api_only else 8765
    port = default_port if args.port is None else args.port
    with create_server(port, api_only=args.api_only, frontend_origin=frontend_origin) as server:
        try:
            label = "后端 API" if args.api_only else "慢病知识问答"
            print(f"{label}已启动：http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if server.clinic.kg.driver:
                server.clinic.kg.driver.close()
