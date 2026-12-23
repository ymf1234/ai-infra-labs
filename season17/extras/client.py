"""另开一个终端，向正在运行的本机球馆服务提交五张演练单。"""
import argparse
import json
from http.client import HTTPConnection


def call(port, path, data=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        if data is None:
            conn.request("GET", path)
        else:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            conn.request("POST", path, body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        result = json.loads(response.read())
        if response.status != 200:
            raise RuntimeError(f"{path} 返回 {response.status}，{result}")
        return result
    finally:
        conn.close()


def replay(port):
    base = dict(id="S1", game="E02", hall="东馆", day=10, booked=100, text="南门停车")
    rows = [dict(base, id="N1", text="北门停车", booked=80),
            dict(base, id="B1", text="存包"),
            dict(base, id="P1", text="停车"),
            dict(base, id="S2", game="E03")]
    return {"health": call(port, "/health"),
            "visit": call(port, "/visit", base),
            "batch": call(port, "/batch", rows),
            "metrics": call(port, "/metrics")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("请填入服务启动时显示的实际端口")
    try:
        print(json.dumps(replay(args.port), ensure_ascii=False, indent=2))
    except (ValueError, OSError, RuntimeError) as error:
        raise SystemExit(f"请求未完成，请检查服务地址与端口。{error}") from None
