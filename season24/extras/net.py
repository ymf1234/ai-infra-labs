"""只连接 127.0.0.1。单请求单响应，不读代理变量，不记录正文。"""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from threading import Thread

HOST = "127.0.0.1"
MAX_BODY = 8192


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def decode(body):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("重复字段")
        return obj
    value = json.loads(body.decode("utf-8"), object_pairs_hook=unique)
    encode(value)
    return value


def call(port, path, payload=None):
    conn = HTTPConnection(HOST, int(port), timeout=4)
    try:
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, encode(payload), {"Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError("演练记录过多，请重启本机演练")
        return response.status, decode(data), response.getheader("Retry-After")
    finally:
        conn.close()


class LocalServer(ThreadingHTTPServer):
    def server_bind(self):
        from socketserver import TCPServer
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address


@contextmanager
def listen(handler, port=0):
    class Request(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def log_message(self, *args):
            pass

        def send(self, status, payload):
            blob = encode(payload)
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(blob)))
                self.send_header("Cache-Control", "no-store")
                if "retry_s" in payload:
                    self.send_header("Retry-After", str(payload["retry_s"]))
                self.end_headers()
                self.wfile.write(blob)
            except OSError:
                pass

        def do_GET(self):
            self.send(*handler("GET", self.path, None))

        def do_POST(self):
            lengths = self.headers.get_all("Content-Length", [])
            types = self.headers.get_all("Content-Type", [])
            if "Transfer-Encoding" in self.headers or len(lengths) != 1 or not re.fullmatch(
                    r"[0-9]{1,8}", lengths[0]):
                return self.send(400, {"state": "length"})
            if len(types) != 1 or self.headers.get_content_type() != "application/json":
                return self.send(415, {"state": "media"})
            size = int(lengths[0])
            if size > MAX_BODY:
                return self.send(413, {"state": "too_large"})
            try:
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError("未收齐")
                data = decode(raw)
            except (ValueError, OSError, RecursionError, OverflowError):
                return self.send(400, {"state": "json"})
            self.send(*handler("POST", self.path, data))

    with LocalServer((HOST, port), Request) as httpd:
        worker = Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            yield httpd.server_port
        finally:
            httpd.shutdown()
            worker.join()
