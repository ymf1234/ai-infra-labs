"""第六季球馆分流服务。仅用于本机或隔离实验网络。"""
import argparse
import json
import os
import signal
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import prod


SAMPLES = {
    "场地": ("预订场地", "查询空场"),
    "退费": ("申请退款", "退回费用"),
    "失物": ("丢了球拍", "寻找水杯"),
}


def train():
    bags = {label: Counter("".join(lines)) for label, lines in SAMPLES.items()}
    vocab = set().union(*bags.values())
    # 三类样本数相同、字符总数相同，先验和似然分母都是公共项。
    if any(len(v) != 2 for v in SAMPLES.values()) or any(sum(c.values()) != 8 for c in bags.values()):
        raise ValueError("更换训练数据时请改用第 102 课的完整打分公式")

    def predict(text):
        chars = [x for x in text if x in vocab]
        scores = {k: prod(c[x] + 1 for x in chars) for k, c in bags.items()}
        best = max(scores.values())
        winners = [k for k, v in scores.items() if v == best]
        return winners[0] if len(winners) == 1 else None

    return predict


class Service(ThreadingHTTPServer):
    daemon_threads = False  # 退出时等待已接收的处理线程
    request_queue_size = 16

    def __init__(self, address, model):
        if model not in ("v1", "v2"):
            raise ValueError("请选择 v1 或 v2")
        self.model = model
        self.draining = threading.Event()
        self.warm = threading.Event()
        self.counts = Counter()
        self.lock = threading.Lock()
        self.predict = train()
        if self.predict("球拍丢了") != "失物":
            raise RuntimeError("模型预热失败")
        self.warm.set()
        super().__init__(address, Handler)

    @property
    def ready(self):
        return self.warm.is_set() and not self.draining.is_set()

    def handle_error(self, request, client_address):
        # 标准库默认会在异常时打印客户端地址，教学服务只累计失败数。
        with self.lock:
            self.counts["handler_errors"] += 1

    def metrics(self):
        lines = ["# HELP gym_route_requests_total Completed route decisions by status.",
                 "# TYPE gym_route_requests_total counter"]
        with self.lock:
            for code in (200, 400, 411, 413, 422, 503):
                labels = f'model="{self.model}",code="{code}"'
                lines.append(f"gym_route_requests_total{{{labels}}} {self.counts[code]}")
            lines.append("# TYPE gym_handler_errors_total counter")
            lines.append(f'gym_handler_errors_total{{model="{self.model}"}} {self.counts["handler_errors"]}')
        return ("\n".join(lines) + "\n").encode()


class Handler(BaseHTTPRequestHandler):
    timeout = 3
    server_version = "GymLab"
    sys_version = ""

    def log_message(self, *args):
        pass  # 不记录访问地址、原始路径或问题

    def reply(self, code, body, mime="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/metrics":
            return self.reply(200, self.server.metrics(), "text/plain; version=0.0.4; charset=utf-8")
        states = {"/startup": self.server.warm.is_set(), "/ready": self.server.ready, "/live": True}
        if self.path not in states:
            return self.reply(404, {"error": "not_found"})
        ok = states[self.path]
        self.reply(200 if ok else 503, {"ok": ok})

    def route(self):
        if not self.server.ready:
            return 503, {"error": "draining"}
        sizes = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") or len(sizes) > 1:
            return 400, {"error": "bad_length"}
        if not sizes:
            return 411, {"error": "length_required"}
        size = sizes[0]
        if not (size.isascii() and size.isdigit()):
            return 400, {"error": "bad_length"}
        if len(size) > 6 or int(size) > 512:
            return 413, {"error": "too_large"}
        try:
            obj = json.loads(self.rfile.read(int(size)).decode("utf-8"))
        except ValueError:
            return 400, {"error": "bad_json"}
        if not isinstance(obj, dict) or set(obj) != {"text"} or not isinstance(obj["text"], str):
            return 422, {"error": "bad_fields"}
        text = obj["text"].strip()
        if not 1 <= len(text) <= 64:
            return 422, {"error": "bad_text"}
        label = self.server.predict(text)
        if label is None:
            return 422, {"error": "clarify"}
        if self.server.model == "v2" and label == "失物":
            label = "退费"  # 第 120 课故意注入的错分
        return 200, {"label": label, "model": self.server.model}

    def do_POST(self):
        if self.path != "/v1/route":
            return self.reply(404, {"error": "not_found"})
        code, result = self.route()
        with self.server.lock:
            self.server.counts[code] += 1
        self.reply(code, result)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", choices=("127.0.0.1", "0.0.0.0"), default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--model", choices=("v1", "v2"), default=os.getenv("MODEL_VERSION", "v1"))
    args = ap.parse_args()
    stop = threading.Event()
    with Service((args.host, args.port), args.model) as srv:
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())
        worker = threading.Thread(target=srv.serve_forever, args=(0.05,))
        worker.start()
        print(f"GymLab {srv.model} port={srv.server_port}", flush=True)
        try:
            while worker.is_alive() and not stop.wait(0.2):
                pass
        finally:
            srv.draining.set()
            time.sleep(2)  # 给本地观察就绪变化留两秒
            srv.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
