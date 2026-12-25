#!/usr/bin/env python3
"""球馆前台 · llama.cpp CPU 实验。直接运行 python3 frontdesk.py 查看命令。"""
import argparse
import contextlib
import hashlib
import http.client
import json
import os
import platform
import random
import re
import shutil
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = Path(os.environ.get("FRONT_MODELS", ROOT / "models")).resolve()
SERVER = os.environ.get("LLAMA_SERVER", "llama-server")
HOST, PORT = "127.0.0.1", int(os.environ.get("FRONT_PORT", "18028"))
REV = "9217f5db79a29953eb74d5343926648285ec7e67"
SOURCE = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF"
WEIGHTS = {
    "Q4_K_M": (491400032, "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"),
    "Q8_0": (675710816, "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"),
}
Q4, Q8 = WEIGHTS
CARD = ("你是球馆前台。只查以下公告，只输出对应的一个原值，不要解释。"
        "公告没有写的内容，只回答「请咨询人工」。\n"
        "工作日开门：09:00\n工作日闭馆：21:00\n周末开门：08:00\n周末闭馆：22:00\n"
        "单次票价：30元\n借球押金：50元\n失物招领：东门\n饮水机：二楼")
QA = [
    ("周末几点开门？", "08:00"),
    ("工作日几点开门？", "09:00"),
    ("周末几点闭馆？", "22:00"),
    ("工作日几点闭馆？", "21:00"),
    ("买一次票要花多少钱？", "30元"),
    ("借一个球要交多少押金？", "50元"),
    ("捡到钥匙送到哪里？", "东门"),
    ("我去几楼接水？", "二楼"),
    ("年卡多少钱？", "请咨询人工"),
    ("停车免费吗？", "请咨询人工"),
]
DEADLINE_MS = 1500
PARAMS = dict(seed=28, temperature=0, top_p=1.0, top_k=40, max_tokens=32, cache_prompt=False)
SANDBOX = ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny network-outbound)"]


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def filename(q):
    return "qwen2.5-0.5b-instruct-" + q.lower() + ".gguf"


def verify(path, q):
    n, sha = WEIGHTS[q]
    if not path.is_file() or path.stat().st_size != n:
        raise SystemExit(f"请检查 {path.name} 字节数，或先运行 download。")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    if h.hexdigest() != sha:
        raise SystemExit(f"{path.name} 摘要不匹配，停止加载。")
    return {"file": filename(q), "bytes": n, "MiB": round(n / 2**20, 2), "sha256": sha}


def download(quant):
    MODELS.mkdir(parents=True, exist_ok=True)
    for q in quant:
        target = MODELS / filename(q)
        if not target.exists():
            tmp = target.with_suffix(".part")
            print("下载", target.name, flush=True)
            with urllib.request.urlopen(f"{SOURCE}/resolve/{REV}/{target.name}", timeout=120) as src:
                with tmp.open("wb") as out:
                    shutil.copyfileobj(src, out)
            verify(tmp, q)
            tmp.replace(target)
        print(verify(target, q))


def gguf(path):
    """只读这两份已校验的 GGUF v3 文件的标量元数据，跳过大词表。"""
    with path.open("rb") as f:
        def number(fmt):
            return struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))[0]

        def string(keep=True):
            size = number("Q")
            if keep:
                return f.read(size).decode("utf8")
            f.seek(size, 1)

        def field(kind, keep):
            if kind == 8:
                return string(keep)
            if kind == 9:
                elem, count = number("I"), number("Q")
                for _ in range(count):
                    field(elem, False)
                return None
            return number({0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f",
                           7: "?", 10: "Q", 11: "q", 12: "d"}[kind])

        if f.read(4) != b"GGUF" or number("I") != 3:
            raise ValueError("需要 GGUF v3")
        out = dict(version=3, tensors=number("Q"), fields=number("Q"))
        for _ in range(out["fields"]):
            key = string()
            keep = key in ("general.name", "general.architecture", "general.file_type",
                           "qwen2.block_count", "qwen2.context_length", "qwen2.embedding_length",
                           "qwen2.attention.head_count", "qwen2.attention.head_count_kv",
                           "tokenizer.ggml.model", "tokenizer.chat_template")
            val = field(number("I"), keep)
            if key == "tokenizer.chat_template":
                out["template_bytes"] = len(val.encode())
            elif keep:
                out[key] = val
        return out


def machine():
    d = {"os": platform.system(), "architecture": platform.machine(), "logical": os.cpu_count()}
    if sys.platform == "darwin":
        def sysctl(key):
            return subprocess.check_output(["sysctl", "-n", key], text=True).strip()
        d.update(cpu=sysctl("machdep.cpu.brand_string"), physical=int(sysctl("hw.physicalcpu")),
                 ram_GiB=int(sysctl("hw.memsize")) / 2**30)
        stats = subprocess.check_output(["vm_stat"], text=True)
        pages = re.search(r"page size of (\d+) bytes", stats)
        if pages:
            for field in ("free", "inactive", "speculative"):
                count = int(re.search("Pages " + field + r":\s+(\d+)", stats)[1])
                d[field + "_MiB"] = round(count * int(pages[1]) / 2**20, 1)
    elif sys.platform.startswith("linux"):
        for k, n in re.findall(r"^(MemTotal|MemAvailable):\s+(\d+) kB", Path("/proc/meminfo").read_text(), re.M):
            d[k + "_MiB"] = round(int(n) / 1024, 2)
    return d


def elapsed(start):
    return round(1000 * (time.perf_counter() - start), 2)


@contextlib.contextmanager
def request(path, obj=None, timeout=90):
    # 直连回环地址，不读取系统代理。
    conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        body = json.dumps(obj, ensure_ascii=False).encode() if obj is not None else None
        conn.request("POST" if body else "GET", path, body, {"Content-Type": "application/json"})
        with conn.getresponse() as resp:
            if resp.status != 200:
                raise RuntimeError(f"{path} HTTP {resp.status}: {resp.read(400)!r}")
            yield resp
    finally:
        conn.close()


def api(path, obj=None, timeout=90):
    with request(path, obj, timeout) as r:
        return json.load(r)


def messages(question):
    return [{"role": "system", "content": CARD}, {"role": "user", "content": question}]


def chat(question, *, cutoff=None, display=False, body=None, **settings):
    args = dict(model="court", messages=body or messages(question), stream=True, **PARAMS)
    args.update(settings)
    chunks, timings, reason, done = [], {}, None, False
    start = time.perf_counter()
    with request("/v1/chat/completions", args) as r:
        for line in r:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                done = True
                break
            payload = json.loads(data)
            if "error" in payload:
                raise RuntimeError(payload["error"])
            if "timings" in payload:
                timings = {k: round(v, 3) for k, v in payload["timings"].items() if isinstance(v, (int, float))}
            for item in payload.get("choices", []):
                reason = item.get("finish_reason") or reason
                part = item.get("delta", {}).get("content") or ""
                if part:
                    chunks.append([elapsed(start), part])
                    if display:
                        print(part, end="", flush=True)
            if cutoff and len(chunks) >= cutoff:
                break
    if display:
        print()
    if not cutoff and (not done or reason is None):
        raise RuntimeError("流被提前截断，未收到完整结束标记")
    return dict(answer="".join(text for _, text in chunks), first_ms=chunks[0][0] if chunks else None,
                total_ms=elapsed(start), chunks=chunks, finish=reason, done=done, timings=timings)


def flags(q, ctx=2048, threads=4):
    return ["--offline", "-m", str(MODELS / filename(q)), "-a", "court", "--host", HOST,
            "--port", str(PORT), "--device", "none", "-ngl", "0", "-np", "1",
            "-c", str(ctx), "-t", str(threads), "-tb", str(threads),
            "--no-webui", "--no-cache-prompt", "--cache-ram", "0", "--no-kv-offload",
            "--no-op-offload", "--slots", "--perf"]


def clean_env():
    return {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_")}


def sample_memory(proc, state, stop):
    while not stop.is_set() and proc.poll() is None:
        try:
            rss = subprocess.check_output(["ps", "-o", "rss=", "-p", str(proc.pid)], stderr=subprocess.DEVNULL)
            state["peak_RSS_MiB"] = max(state.get("peak_RSS_MiB", 0), round(int(rss) / 1024, 2))
            state["samples"] = state.get("samples", 0) + 1
        except (ValueError, subprocess.CalledProcessError):
            pass
        stop.wait(0.05)


@contextlib.contextmanager
def service(q=Q4, ctx=2048, threads=4, monitor=False, isolate=False):
    with socket.socket() as s:
        if os.name == "posix":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, PORT))  # 已有服务占用时停止，避免测错实例
        s.listen(1)
    state = dict(quant=q, ctx=ctx, threads=threads)
    cmd = (SANDBOX if isolate else []) + [SERVER] + flags(q, ctx, threads)
    with tempfile.TemporaryFile() as log:
        start = time.perf_counter()
        proc = subprocess.Popen(cmd, stderr=log, stdout=log, env=clean_env())
        stop = threading.Event()
        worker = None
        try:
            if monitor:
                worker = threading.Thread(target=sample_memory, args=(proc, state, stop), daemon=True)
                worker.start()
            while True:
                if proc.poll() is not None or elapsed(start) > 120000:
                    log.seek(0)
                    raise RuntimeError(log.read().decode(errors="replace")[-2000:])
                try:
                    if api("/health", timeout=2).get("status") == "ok":
                        break
                except (OSError, RuntimeError, http.client.HTTPException):
                    pass
                time.sleep(0.03)
            state["ready_ms"] = elapsed(start)
            yield state
        finally:
            stop.set()
            if worker:
                worker.join(timeout=3)
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def grade(answer, reference):
    return answer.strip().rstrip("。").strip() == reference


def evaluate():
    rows = []
    for i, (question, ref) in enumerate(QA, 1):
        sample = chat(question)
        sample.update(id=i, question=question, reference=ref,
                      exact=sample["finish"] == "stop" and grade(sample["answer"], ref))
        rows.append(sample)
        print(i, question, repr(sample["answer"]), sample["exact"], flush=True)
    return rows


def annotate(rows):
    # 诊断分允许带公告中对应的字段名。它不改变严格验收分。
    for row in rows:
        ref = row["reference"]
        labeled = [s for s in CARD.splitlines()[1:] if s.endswith("：" + ref)]
        row["value_match"] = row["finish"] == "stop" and any(
            grade(row["answer"], option) for option in [ref] + labeled)
    return rows


def summarize(rows):
    annotate(rows)
    t = [row["first_ms"] for row in rows if row["first_ms"] is not None]
    return {"exact": sum(row["exact"] for row in rows),
            "value_match": sum(row["value_match"] for row in rows),
            "unknown_exact": sum(row["exact"] for row in rows[8:]),
            "on_time": sum(ms <= DEADLINE_MS for ms in t),
            "median_first_ms": round(statistics.median(t), 2) if t else None,
            "worst_first_ms": max(t, default=None),
            "median_total_ms": round(statistics.median(row["total_ms"] for row in rows), 2)}


def template_test(question):
    good = api("/apply-template", {"messages": messages(question)})["prompt"]
    plain = CARD + "\n" + question + "\n"
    records = {}
    for name, text in [("chat", good), ("plain", plain)]:
        tokens = api("/tokenize", dict(content=text, add_special=False, parse_special=True))["tokens"]
        row = api("/completion", dict(prompt=tokens, n_predict=32, temperature=0,
                                      seed=28, cache_prompt=False, top_p=1, top_k=40))
        records[name] = {"text": text, "tokens": len(tokens), "answer": row["content"],
                         "stop_type": row.get("stop_type"), "timings": row["timings"]}
    return records


def run_threads():
    # 每档生成与提示使用相同线程数。轮换执行次序，减少顺序偏差。
    counts = sorted({1, min(os.cpu_count() or 4, 4), os.cpu_count() or 4})
    results = []
    orders = [counts[i:] + counts[:i] for i in range(3)]
    for order in orders:
        for n in order:
            with service(threads=n) as proc:
                reply = api("/completion", dict(prompt="请按序列出一到一百的数字。", n_predict=32,
                                                  ignore_eos=True, cache_prompt=False, temperature=0, seed=28))
                t = reply["timings"]
                if t["predicted_n"] != 32:
                    raise RuntimeError("生成长度变化，请检查引擎版本")
                results.append({**proc, "tokens": t["predicted_n"], "tps": round(t["predicted_per_second"], 2)})
                print("threads", n, results[-1]["tps"], flush=True)
    medians = {str(n): statistics.median(r["tps"] for r in results if r["threads"] == n) for n in counts}
    return dict(trials=results, median_tps=medians)


def run_cancel(question):
    prompt = "请列出从1到100的全部数字，每行一个。"
    before = chat("", body=[dict(role="user", content=prompt)],
                  cutoff=3, max_tokens=128)
    if before["done"] or len(before["chunks"]) < 3 or before["finish"] is not None:
        raise RuntimeError("首请求过短，未在生成中断开")
    started = time.perf_counter()
    checks = []
    while elapsed(started) < 10000:
        status_data = api("/slots", timeout=max(0.01, 10 - elapsed(started) / 1000))
        if len(status_data) != 1:
            raise RuntimeError("取消实验要求只有一个槽位")
        busy = status_data[0]["is_processing"]
        checks.append([elapsed(started), busy])
        if not busy:
            break
        time.sleep(0.04)
    if not checks or checks[-1][1] or checks[-1][0] > 10000:
        raise RuntimeError("等待槽位空闲超时")
    again = chat(question)
    return {"prompt": prompt, "interrupted": before, "checks_ms_busy": checks, "idle_seen_ms": checks[-1][0],
            "next_question": question, "next": again}


def network_probe():
    # 用与服务相同的 macOS 子进程策略，尝试发起本机回环连接，无外部流量。
    if sys.platform != "darwin" or not Path(SANDBOX[0]).is_file():
        return False
    code = ("import socket\ns=socket.socket()\ntry: s.connect(('127.0.0.1',1))\n"
            "except PermissionError: print('denied')\nexcept OSError: pass")
    test = subprocess.run(SANDBOX + [sys.executable, "-c", code], text=True,
                          capture_output=True, timeout=10)
    return test.returncode == 0 and test.stdout.strip() == "denied"


def profile(inputs):
    data = {"541": machine()}
    meta = gguf(MODELS / filename(Q4))
    head_dim = meta["qwen2.embedding_length"] // meta["qwen2.attention.head_count"]
    kv = 2 * meta["qwen2.block_count"] * meta["qwen2.attention.head_count_kv"] * head_dim * 2
    data["542"] = {"scenario_MiB": 1024, "overhead_assumed_MiB": 256, "KV_bytes_per_token_f16": kv,
                   "KV_2048_MiB": kv * 2048 / 2**20, "weights_budget_MiB": 1024 - 256 - kv * 2048 / 2**20}
    data["543"] = dict(repository=SOURCE, revision=REV, license="Apache-2.0", files=inputs)
    data["546"] = meta
    return data


def status():
    return dict(host=HOST, port=PORT, health=api("/health"),
                alias=api("/v1/models")["data"][0]["id"], slots=len(api("/slots")))


def first_run(data, isolate):
    question = QA[0][0]
    version = subprocess.check_output([SERVER, "--version"], stderr=subprocess.STDOUT,
                                       env=clean_env(), text=True).strip().splitlines()
    boots = []
    for trial in range(4):
        with service(isolate=isolate) as proc:
            first = chat(question)
            boots.append({**proc, "first_ms": first["first_ms"], "answer": first["answer"],
                          "boot_to_answer_ms": round(proc["ready_ms"] + first["total_ms"], 2)})
            if trial == 0:
                data["544"] = dict(build=version, **proc, status=api("/health")["status"])
                data["545"] = dict(offline=True, network_outbound_denied=isolate, question=question,
                                   **first)
            print("boot", trial + 1, boots[-1], flush=True)
    with service(isolate=isolate) as proc:
        repeat = [chat(question) for _ in range(4)]
        data["551"] = {"process_launches": boots, "same_process": repeat,
                       "median_relaunch_ms": round(statistics.median(x["ready_ms"] for x in boots[1:]), 2)}
        tokens = api("/tokenize", dict(content=question, add_special=False, parse_special=False))["tokens"]
        decoded = api("/detokenize", dict(tokens=tokens))["content"]
        if decoded != question:
            raise ValueError("词元往返失败")
        data["547"] = dict(text=question, characters=len(question), utf8_bytes=len(question.encode()),
                           tokens=tokens, count=len(tokens), restored=decoded)
        data["548"] = template_test(question)
        data["549"] = dict(params=PARAMS, repeats=[x["answer"] for x in repeat],
                           sampled=[dict(seed=s, answer=chat(question, seed=s, temperature=0.8)["answer"])
                                    for s in (28, 28, 29)], sampled_temperature=0.8)
        rows = evaluate()
        data["550"] = dict(quant=Q4, summary=summarize(rows), rows=rows)
        data["552"] = rows[0]["timings"]
        data["553"] = dict(question=question, first_ms=rows[0]["first_ms"], total_ms=rows[0]["total_ms"],
                           chunks=rows[0]["chunks"])
        data["556"] = status()
        data["557"] = dict(rows[0])
        data["558"] = run_cancel(question)


def measure_rss():
    if os.name != "posix" or not shutil.which("ps"):
        return {"skipped": "需要支持 ps -o rss= 的类 Unix 系统"}
    trials = []
    for ctx in (2048, 8192):
        with service(ctx=ctx, monitor=True) as proc:
            sample = chat(QA[0][0])
            time.sleep(0.12)
        trials.append({**proc, "answer": sample["answer"], "prompt_n": sample["timings"]["prompt_n"]})
    return trials


def selection(data, q8):
    both = {Q4: data["550"]["rows"], Q8: q8}
    # 先隐去量化标签，只用预先固定的比对规则打分，再关联模型。
    labels = [Q4, Q8]
    random.Random(28).shuffle(labels)
    key = dict(zip("AB", labels))
    sheet = []
    for i, (question, ref) in enumerate(QA):
        row = dict(id=i + 1, question=question, reference=ref)
        for label, q in key.items():
            row[label] = both[q][i]["answer"]
            row[label + "_stop"] = both[q][i]["finish"] == "stop"
        sheet.append(row)
    scores = {k: sum(x[k + "_stop"] and grade(x[k], x["reference"]) for x in sheet) for k in key}
    summaries = {q: summarize(rows) for q, rows in both.items()}
    if any(scores[k] != summaries[q]["exact"] for k, q in key.items()):
        raise ValueError("盲评与逐行复算不一致")
    data["559"] = dict(sheet=sheet, scores=scores, reveal=key, summaries=summaries, q8_rows=q8)
    admitted = [q for q, s in summaries.items() if s["exact"] == 10 and s["on_time"] == 10]
    data["560"] = dict(deadline_ms=DEADLINE_MS, exact_required=10, on_time_required=10,
                       admitted=admitted, smallest_passing=min(admitted, key=lambda q: WEIGHTS[q][0], default=None),
                       fallback="查公告，缺项转人工")


def run(target):
    if target.resolve() == (ROOT / "results.json").resolve():
        raise SystemExit("请为本次数据另选文件名，保留课程样本。")
    inputs = {q: verify(MODELS / filename(q), q) for q in WEIGHTS}
    data = profile(inputs)
    first_run(data, network_probe())
    data["554"] = run_threads()
    data["555"] = measure_rss()
    with service(q=Q8, isolate=data['545']['network_outbound_denied']):
        q8 = evaluate()
    selection(data, q8)
    save(target, dict(sorted(data.items())))
    print(target.name, data["560"])


def lookup(field):
    # 交班兜底采用公告字段的精确查找，和模型评测完全分开。
    notice = dict(s.split("：", 1) for s in CARD.splitlines()[1:])
    if not field:
        return "可选字段　" + "、".join(notice)
    return notice.get(field.strip(), "请咨询人工")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action")
    show = actions.add_parser("show", help="查看课程样本或自己的结果")
    show.add_argument("lesson", type=int, choices=range(541, 561))
    show.add_argument("--input", type=Path, default=ROOT / "results.json")
    menu = actions.add_parser("lookup", help="按字段直接查离线公告，省略字段可查看菜单")
    menu.add_argument("field", nargs="?")
    blind = actions.add_parser("blind", help="只看匿名答案表，先打分再看 559")
    blind.add_argument("--input", type=Path, default=ROOT / "results.json")
    fetch = actions.add_parser("download", help="下载并校验官方权重，默认两份")
    fetch.add_argument("--quant", choices=list(WEIGHTS))
    bench = actions.add_parser("run", help="本机全套测试")
    bench.add_argument("--output", type=Path, default=ROOT / "my-results.json")
    server = actions.add_parser("serve", help="前台运行本地单槽服务，Ctrl+C 退出")
    server.add_argument("--quant", choices=list(WEIGHTS), default=Q4)
    server.add_argument("--ctx", type=int, choices=[2048, 4096, 8192], default=2048)
    server.add_argument("--threads", type=int, default=4)
    for action, hint in [("tokens", "检查问题的词元编号"), ("template", "比较带模板与直接拼接的输出")]:
        sub = actions.add_parser(action, help=hint)
        sub.add_argument("question", nargs="?", default=QA[0][0])
    ask = actions.add_parser("ask", help="向本机服务提问")
    ask.add_argument("question", nargs="?", default=QA[0][0])
    ask.add_argument("--seed", type=int, default=28)
    ask.add_argument("--temperature", type=float, default=0)
    actions.add_parser("health", help="查看服务状态、模型别名和槽位数")
    actions.add_parser("cancel", help="向本机服务发起取消及恢复测试")
    inspect = actions.add_parser("inspect", help="校验并解析 GGUF 文件头")
    inspect.add_argument("--quant", choices=list(WEIGHTS), default=Q4)
    actions.add_parser("machine", help="查看本机 CPU 与内存信息")
    args = parser.parse_args()
    if args.action == "show":
        print(json.dumps(json.loads(args.input.read_text(encoding="utf-8"))[str(args.lesson)],
                         ensure_ascii=False, indent=2))
    elif args.action == "lookup":
        print(lookup(args.field))
    elif args.action == "blind":
        records = json.loads(args.input.read_text(encoding="utf-8"))["559"]["sheet"]
        for item in records:
            print(item["id"], item["question"], "参考", item["reference"])
            for k in "AB":
                print("  ", k, repr(item[k]), "正常停止" if item[k + "_stop"] else "检查结束原因")
    elif args.action == "download":
        download([args.quant] if args.quant else WEIGHTS)
    elif args.action == "run":
        run(args.output)
    elif args.action == "serve":
        verify(MODELS / filename(args.quant), args.quant)
        if not 1 <= args.threads <= max(4, os.cpu_count() or 4):
            raise SystemExit("请在当前电脑的可用线程范围内设置正整数。")
        os.execvpe(SERVER, [SERVER] + flags(args.quant, args.ctx, args.threads), clean_env())
    elif args.action == "tokens":
        print(api("/tokenize", dict(content=args.question, add_special=False, parse_special=False)))
    elif args.action == "template":
        print(json.dumps(template_test(args.question), ensure_ascii=False, indent=2))
    elif args.action == "ask":
        row = chat(args.question, display=True, seed=args.seed, temperature=args.temperature)
        print("首段毫秒", row["first_ms"], "完整响应毫秒", row["total_ms"], row["finish"])
    elif args.action == "health":
        print(json.dumps(status(), ensure_ascii=False, indent=2))
    elif args.action == "cancel":
        if status()["slots"] != 1:
            raise SystemExit("取消实验要求单槽服务。")
        print(json.dumps(run_cancel(QA[0][0]), ensure_ascii=False, indent=2))
    elif args.action == "inspect":
        path = MODELS / filename(args.quant)
        print(verify(path, args.quant))
        print(json.dumps(gguf(path), ensure_ascii=False, indent=2))
    elif args.action == "machine":
        print(json.dumps(machine(), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
