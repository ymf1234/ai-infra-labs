"""可选。用本地权重采样，保留逐条请求和未经修订的回答。"""
import argparse
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
EXPECTED = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"


def tasks(data):
    intro = f"公告：{data['notice']}\n任务：{data['question']}\n"

    def item(row, index):
        return (intro + f"评分条件：{data['criteria'][index]}\n回答：{row[1]}\n"
                "只按本条条件判断回答。满足选A，不满足选B。只输出一个字母。")

    cases = data["cases"]
    for row in cases:
        for i in range(2):
            yield f"{row[0]}.{i}", item(row, i), 47, 0.0
    for i in range(0, len(cases), 2):
        for a, b in (cases[i:i+2], cases[i:i+2][::-1]):
            prompt = (intro + "条件：" + "".join(data["criteria"])
                      + f"\nA：{a[1]}\nB：{b[1]}\n哪份回答更符合条件？只输出A或B。")
            yield f"{a[0]}>{b[0]}", prompt, 47, 0.0
    for seed in range(47, 52):
        yield f"repeat.{seed}", item(cases[7], 1), seed, 0.8


def request(port, path, payload=None):
    conn = http.client.HTTPConnection(HOST, port, timeout=120)
    try:
        body = json.dumps(payload, ensure_ascii=False).encode() if payload else None
        conn.request("POST" if body else "GET", path, body=body,
                     headers={"Content-Type": "application/json"})
        with conn.getresponse() as response:
            raw = response.read()
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status}: {raw[:120]!r}")
            return json.loads(raw)
    finally:
        conn.close()


@contextlib.contextmanager
def local(server, model):
    with model.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != EXPECTED:
            raise ValueError("模型校验不符，请检查是否为课程指定的 Q4_K_M")
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    flags = ["--offline", "-m", str(model.resolve()), "-a", "running", "--host", HOST,
             "--port", str(port), "--device", "none", "-ngl", "0", "-np", "1",
             "-c", "1024", "-t", "2", "-tb", "2", "--no-webui", "--no-cache-prompt",
             "--cache-ram", "0", "--no-kv-offload", "--no-op-offload"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_")}
    with tempfile.TemporaryFile() as log:
        child = subprocess.Popen([server, *flags], env=env, stderr=log, stdout=log)
        try:
            for _ in range(600):
                if child.poll() is not None:
                    raise RuntimeError("服务启动失败，请核对版本及启动参数")
                try:
                    if request(port, "/health").get("status") == "ok":
                        break
                except (OSError, RuntimeError, http.client.HTTPException):
                    pass
                time.sleep(.15)
            else:
                raise TimeoutError("启动超时")
            yield port
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server", default="llama-server")
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    data = json.loads((ROOT / "calibration.json").read_text(encoding="utf-8"))
    version = subprocess.check_output([args.server, "--version"], text=True,
                                      stderr=subprocess.STDOUT).splitlines()[0]
    fixed = dict(model="running", max_tokens=4, stream=False, cache_prompt=False,
                 grammar='root ::= "A" | "B"', top_k=40, top_p=.9)
    raw = dict(model="Qwen2.5-0.5B-Instruct-GGUF Q4_K_M", sha256=EXPECTED,
               system=platform.system(), arch=platform.machine(), threads=2,
               slots=1, version=version, options=fixed, rows=[])
    with args.out.open("x", encoding="utf-8") as f, local(args.server, args.model) as port:
        for key, prompt, seed, temp in tasks(data):
            payload = dict(fixed, messages=[dict(role="user", content=prompt)],
                           seed=seed, temperature=temp)
            start = time.perf_counter_ns()
            obj = request(port, "/v1/chat/completions", payload)
            ms = round((time.perf_counter_ns() - start) / 1e6, 3)
            choice = obj["choices"][0]
            row = dict(key=key, prompt=prompt, seed=seed, temperature=temp,
                       answer=choice["message"]["content"], finish=choice["finish_reason"],
                       tokens=obj["usage"]["total_tokens"], ms=ms)
            raw["rows"].append(row)
            print(key, row["answer"], row["finish"], ms, flush=True)
        json.dump(raw, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
