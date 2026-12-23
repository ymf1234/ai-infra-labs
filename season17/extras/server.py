"""球馆本机教学接口。仅供回环演练，单线程，不对公网提供服务。

GET /metrics 只看最近 100 次已完成且非 4xx 的 POST，每批算一次。
从调用服务前计时，到生成响应正文为止，不含排队、读包、解析和网络回传。
失败率为 503 次数除以样本数。P95 取升序第 ceil(0.95*n) 个样本。
"""
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import re
from socketserver import TCPServer
from time import perf_counter_ns

MAX_BODY = 65536
IDLE_SECONDS = 3


class _LocalServer(HTTPServer):
    def server_bind(self):
        # 本机地址固定，无需反向查询主机名。
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address


def _encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def _check_depth(data, depth=0):
    if isinstance(data, (list, dict)):
        if depth >= 32:
            raise ValueError("nesting")
        for child in data.values() if isinstance(data, dict) else data:
            _check_depth(child, depth+1)


def _parse(body):
    data = json.loads(body.decode("utf-8"), object_pairs_hook=_object)
    _check_depth(data)
    # 遇到非有限数、数值溢出到无穷大或孤立代理码位，同样拒绝。
    _encode(data)
    return data


def _metrics(samples):
    delays = sorted(ms for ms, _ in samples)
    n = len(delays)
    failures = sum(failed for _, failed in samples)
    return dict(window=100, requests=n, failures=failures,
                failure_rate=failures / n if n else None,
                mean_ms=sum(delays) / n if n else None,
                p95_ms=delays[math.ceil(0.95*n)-1] if n else None)


def make_server(service, port=0):
    """返回尚未启动的 HTTPServer。端口为零时可从 server_port 读取所分配的端口。"""
    samples = deque(maxlen=100)

    class Handler(BaseHTTPRequestHandler):
        timeout = IDLE_SECONDS
        server_version = "Venue"
        sys_version = ""

        def log_message(self, *args):
            pass  # 不记录查询内容

        def reply(self, status, body):
            self.close_connection = True
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)
            except OSError:
                pass  # 客户端可能已离开

        def send_error(self, code, message=None, explain=None):
            if code == 501:
                code = 404
            self.reply(code, _encode({"error": "not_found" if code == 404 else "bad_request"}))

        def invoke(self, method, expected, *args):
            start = perf_counter_ns()
            try:
                try:
                    result = getattr(service, method)(*args)
                except ValueError:
                    return self.send_error(400)
                if not isinstance(result, expected):
                    raise TypeError("response shape")
                status, body = 200, _encode(result)
            except Exception:
                status, body = 503, _encode({"error": "unavailable"})
            if self.command == "POST":
                samples.append(((perf_counter_ns()-start)/1_000_000, status == 503))
            self.reply(status, body)

        def do_GET(self):
            if self.path == "/health":
                return self.invoke("status", dict)
            if self.path == "/metrics":
                return self.reply(200, _encode(_metrics(samples)))
            self.send_error(404)

        def do_POST(self):
            routes = {"/visit": ("visit", dict), "/batch": ("batch", list)}
            if self.path not in routes:
                return self.send_error(404)
            if "Transfer-Encoding" in self.headers:
                return self.send_error(400)
            lengths = self.headers.get_all("Content-Length", [])
            if not lengths:
                return self.send_error(411)
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
                return self.send_error(400)
            size = int(lengths[0])
            if size > MAX_BODY:
                return self.send_error(413)
            types = self.headers.get_all("Content-Type", [])
            media = r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?'
            if len(types) != 1 or not re.fullmatch(media, types[0].strip(), re.I):
                return self.send_error(415)
            try:
                body = self.rfile.read(size)
                if len(body) != size:
                    return self.send_error(400)
                payload = _parse(body)
            except TimeoutError:
                return self.send_error(408)
            except (ValueError, RecursionError, OverflowError, OSError):
                return self.send_error(400)
            self.invoke(*routes[self.path], payload)

    return _LocalServer(("127.0.0.1", port), Handler)
