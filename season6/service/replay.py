"""仅向本机回环地址发送第 120 课六道题。默认要求六题完全正确。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
import json
import threading
from time import perf_counter

CASES = [
    ("订场", "场地"), ("空场查询", "场地"),
    ("退款申请", "退费"), ("退费用", "退费"),
    ("球拍丢了", "失物"), ("找水杯", "失物"),
]


def request(port, path, text=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        if text is None:
            conn.request("GET", path)
        else:
            payload = json.dumps({"text": text}, ensure_ascii=False).encode()
            conn.request("POST", path, payload, {"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, resp.read(65536)
    finally:
        conn.close()


def measure(port, expected_model, clients, rounds, limit_ms):
    def ask(case):
        text, label = case
        before = perf_counter()
        try:
            code, raw = request(port, "/v1/route", text)
            obj = json.loads(raw)
        except (OSError, HTTPException, ValueError):
            return False, False, False, False
        elapsed = (perf_counter() - before) * 1000
        model_ok = isinstance(obj, dict) and obj.get("model") == expected_model
        right = code == 200 and model_ok and obj.get("label") == label
        return code == 200, model_ok, right, right and elapsed <= limit_ms

    for path in ("/startup", "/ready", "/live"):
        if request(port, path)[0] != 200:
            raise RuntimeError("探针失败 " + path)
    with ThreadPoolExecutor(max_workers=clients) as pool:
        list(pool.map(ask, CASES))  # 预热，不计入分母
        start = perf_counter()
        rows = list(pool.map(ask, CASES * rounds))
        seconds = perf_counter() - start
    n = len(rows)
    http, model, right, passed = map(sum, zip(*rows))
    misses = sorted({i % 6 + 1 for i, row in enumerate(rows) if not row[2]})
    print(f"{expected_model} HTTP 200 {http}/{n}  版本匹配 {model}/{n}  "
          f"判对 {right}/{n}  错题 {misses}")
    print(f"并发上限 {clients}  整轮 {seconds:.4f} 秒  "
          f"正确且 ≤{limit_ms} 毫秒 {passed}/{n}  有效吞吐 {passed/seconds:.1f} 条/秒")
    return http, model, right, passed, misses


@contextmanager
def temporary(version):
    from server import Service
    with Service(("127.0.0.1", 0), version) as srv:
        t = threading.Thread(target=srv.serve_forever, args=(0.02,))
        t.start()
        try:
            yield srv.server_port
        finally:
            srv.shutdown()
            t.join()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--model", choices=("v1", "v2"), default="v1")
    ap.add_argument("--clients", type=int, choices=range(1, 5), default=1)
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--limit-ms", type=int, default=1000)
    ap.add_argument("--drill", action="store_true", help="启动三个一次性服务，按顺序验收 v1、v2、v1")
    args = ap.parse_args()
    if not 1 <= args.rounds <= 20 or not 1 <= args.limit_ms <= 5000 or not 1 <= args.port <= 65535:
        ap.error("轮数限 1–20，时限为 1–5000 毫秒，端口为 1–65535")
    n = len(CASES) * args.rounds
    if not args.drill:
        actual = measure(args.port, args.model, args.clients, args.rounds, args.limit_ms)
        return 0 if actual[:4] == (n, n, n, n) else 1
    for model in ("v1", "v2", "v1"):
        with temporary(model) as port:
            http, matched, right, passed, misses = measure(
                port, model, args.clients, args.rounds, args.limit_ms)
            expected = (n, []) if model == "v1" else (4 * args.rounds, [5, 6])
            if http != n or matched != n or (right, misses) != expected or passed != right:
                raise RuntimeError("实际结果和演练预期不符，请检查版本、错题与耗时")
            if model == "v2":
                print("发现错分，停止放量。下一轮重新启动 v1。")
    print("演练通过，已复测 v1，临时服务均已关闭。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
