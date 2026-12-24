"""第十八季本地压测与回放，Python 3.10+ 标准库。仅连接 IPv4 回环。"""
import argparse
import contextlib
import http.client
import json
import math
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import time

GOLD = ["东侧", "北门旁", "九点", "可以", "走坡道"]
QUESTIONS = ["北门在哪", "票亭在哪", "几点开门", "能否存包", "如何去无障碍席"]
MODEL = "gym"
VERSION = "0.19.0"
WORK = "球馆问答"
CARD = "北门在东侧。票亭在北门旁。九点开门。可以存包。去无障碍席要走坡道。"
PROMPTS = [f"{CARD}问题是{q}？只从东侧、北门旁、九点、可以、走坡道中选择一个原样回答，不加标点。" for q in QUESTIONS]
MAX_BYTES = 1_048_576

def require(ok, why):
    if not ok:
        raise ValueError(why)

def config(pattern="steady", workers=2):
    require(pattern in ("steady", "burst"), "到达模式无效")
    require(type(workers) is int and 1 <= workers <= 5, "并发范围为一至五")
    return dict(work=WORK, model=MODEL, api=VERSION, workers=workers,
                arrival_ms=[50*i if pattern=="steady" else 0 for i in range(5)],
                prompts=list(PROMPTS), max_completion_tokens=32, temperature=0,
                warmup=1, time_limits_ms=[40,180])

def request_body(i, stream):
    return dict(model=MODEL, messages=[dict(role="user", content=PROMPTS[i])],
                temperature=0, max_completion_tokens=32, stream=stream)

def fixture(fault="none"):
    """第 360 课的五张固定卡。时刻来自教学设定，未调用 GPU。"""
    rows = [dict(id=i, text=ans, finish="stop", done=True, first_ms=20+5*i,
                 end_ms=100+20*i, delay_ms=0, error=None) for i,ans in enumerate(GOLD)]
    report = dict(mode="fixture", config=config(workers=5), rows=rows, window_ms=1000)
    if fault == "late":
        rows[4]["end_ms"] += 1
    elif fault == "duplicate":
        rows[4] = rows[3].copy()
    elif fault == "drop":
        rows.pop()
    elif fault == "wrong":
        rows[0]["text"] = "西侧"
    elif fault == "short":
        report["config"]["prompts"][-1] = "嗨"
    elif fault == "eof":
        rows[1]["done"] = False
    elif fault == "length":
        rows[2]["finish"] = "length"
    elif fault != "none":
        raise ValueError("没有这项测试")
    return report

def finite(x):
    return type(x) in (int,float) and math.isfinite(x) and x>=0

def evaluate(report):
    require(report.get("mode") in ("fixture","loopback","live"),"报告模式不明")
    cfg = report["config"]
    require(any(cfg==config(s,cfg["workers"]) for s in ("steady","burst")), "实验配置或问题不匹配")
    if report["mode"]=="fixture":
        require(cfg==config(workers=5) and report["window_ms"]==1000, "教学基准变化")
    rows = report["rows"]
    require(isinstance(rows,list) and all(type(r.get("id")) is int for r in rows), "编号类型错误")
    require(sorted(r["id"] for r in rows)==list(range(len(GOLD))), "清单异常")
    elapsed = report["window_ms"]
    require(finite(elapsed) and elapsed>0,"时间窗无效")
    errors = {}
    for r in sorted(rows, key=lambda x:x["id"]):
        i, first, end, delay = r["id"], r["first_ms"], r["end_ms"], r["delay_ms"]
        reasons = []
        if r["error"] is not None:
            reasons.append("传输或解析失败")
        if r["text"] != GOLD[i]:
            reasons.append("内容不符")
        if r["finish"] != "stop" or r["done"] is not True:
            reasons.append("结束异常")
        if not finite(first) or not finite(end) or not finite(delay) or first>end:
            reasons.append("时间线异常")
        else:
            if first>40:
                reasons.append("首段超时")
            if end>180:
                reasons.append("整体超时")
            if cfg["arrival_ms"][i]+delay+end > elapsed + 0.005:
                reasons.append("超出报告窗口")
        if reasons:
            errors[str(i)] = reasons
    hits = len(rows)-len(errors)
    return dict(mode=report["mode"], accepted=hits, total=len(rows), ratio=hits/len(rows),
                goodput_per_second=round(1000*hits/elapsed,3), issues=errors,
                verdict="进入复验" if not errors else "保留旧版并复查")

def events(stream):
    """按二进制逐行读取。支持本例的 LF、CRLF、注释和多行 data。"""
    fields, total = [], 0
    while True:
        raw = stream.readline(MAX_BYTES+1)
        if not raw:
            require(not fields, "事件缺少末尾空行")
            return
        total += len(raw)
        require(total<=MAX_BYTES, "响应超长")
        require(raw.endswith(b"\n"),"事件行不完整")
        line = raw.decode("utf-8").rstrip("\r\n")
        if not line:
            if fields:
                yield "\n".join(fields)
            fields = []
        elif line=="data" or line.startswith("data:"):
            fields.append(line.partition(":")[2].removeprefix(" "))

def collect(stream, now):
    first = finish = None
    text = ""
    for event in events(stream):
        if event=="[DONE]":
            require(finish is not None and first is not None,"未交付完整候选")
            return dict(text=text, first_ms=first, finish=finish, done=True)
        d = json.loads(event)
        require(isinstance(d,dict) and "error" not in d,"服务报告错误")
        require(d.get("model")==MODEL,"回包模型错误")
        if d.get("choices")==[] and d.get("usage") is not None:
            continue
        choices = d["choices"]
        require(len(choices)==1 and choices[0].get("index")==0 and finish is None, "候选状态错误")
        c = choices[0]
        word = c["delta"].get("content")
        require(word is None or isinstance(word,str),"正文类型错误")
        if word:
            if first is None and word.strip():
                first = now()
            text += word
        finish = c.get("finish_reason")
    raise ValueError("提前断流")

@contextlib.contextmanager
def connection(port, path, body=None):
    require(type(port) is int and 1<=port<=65535,"端口无效")
    client = http.client.HTTPConnection("127.0.0.1",port,timeout=12)
    try:
        raw = json.dumps(body,ensure_ascii=False).encode() if body else None
        client.request("POST" if body else "GET",path,raw,{"Content-Type":"application/json"})
        resp = client.getresponse()
        require(resp.status==200, "HTTP "+str(resp.status))
        yield resp
    finally:
        client.close()

def preflight(port):
    with connection(port,"/health") as r:
        r.read(1024)
    with connection(port,"/v1/models") as r:
        require(MODEL in [x["id"] for x in json.loads(r.read(MAX_BYTES))["data"]],"目标别名未注册")
    with connection(port,"/v1/chat/completions",request_body(0,False)) as r:
        row = json.loads(r.read(MAX_BYTES))
        require(row["model"]==MODEL and row["choices"][0]["message"]["content"].strip(),"最小对话未返回文字")

def run(port, mode="live", pattern="steady", workers=2):
    cfg = config(pattern,workers)
    preflight(port)
    clock = time.perf_counter
    start = clock()
    def call(i):
        target = start+cfg["arrival_ms"][i]/1000
        while target>clock():
            time.sleep(max(0,target-clock()))
        send = clock()
        def duration():
            return (clock()-send)*1000
        result = dict(id=i,text="",first_ms=None,finish=None,done=False,error=None,delay_ms=(send-target)*1000)
        try:
            with connection(port,"/v1/chat/completions",request_body(i,True)) as resp:
                require(resp.headers.get_content_type()=="text/event-stream","预期流式响应")
                result.update(collect(resp,duration))
        except Exception as e:
            result["error"] = type(e).__name__+" "+str(e)[:120]
        result["end_ms"] = duration()
        return result
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(call,range(len(GOLD))))
    return dict(mode=mode, config=cfg, rows=rows, window_ms=(clock()-start)*1000)

class Local(BaseHTTPRequestHandler):
    """仅用于课堂的最小服务器，不加载模型。"""
    def log_message(self,*args):
        pass
    def send(self,content,kind="application/json"):
        data = content.encode() if isinstance(content,str) else json.dumps(content).encode()
        self.send_response(200)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.path=="/health":
            self.send("")
        elif self.path=="/v1/models":
            self.send(dict(data=[dict(id=MODEL)]))
        else:
            self.send_error(404)
    def do_POST(self):
        if self.path!="/v1/chat/completions":
            return self.send_error(404)
        try:
            size = int(self.headers["Content-Length"])
            require(0<size<=65536,"请求体过长")
            body = json.loads(self.rfile.read(size))
            i = PROMPTS.index(body["messages"][0]["content"])
            require(body==request_body(i,body["stream"]),"卡片不匹配")
        except (ValueError,IndexError,KeyError,TypeError):
            return self.send_error(400)
        if not body["stream"]:
            self.send(dict(model=MODEL,choices=[dict(message=dict(content=GOLD[i]))]))
            return
        def message(delta,finish=None):
            obj=dict(model=MODEL,choices=[dict(index=0,delta=delta,finish_reason=finish)])
            return "data: "+json.dumps(obj,ensure_ascii=False)+"\n\n"
        chunks = [message({"role":"assistant"})]+[message({"content":s}) for s in GOLD[i]]
        self.send("".join(chunks)+message({},"stop")+"data: [DONE]\n\n","text/event-stream")

@contextlib.contextmanager
def local_server():
    with ThreadingHTTPServer(("127.0.0.1",0),Local) as server:
        thread = threading.Thread(target=server.serve_forever,kwargs={"poll_interval":0.02},daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--fault",choices=["late","duplicate","drop","wrong","short","eof","length"])
    group.add_argument("--loopback",action="store_true")
    group.add_argument("--live",action="store_true",help="只请求 127.0.0.1:8001")
    group.add_argument("--read",type=Path)
    p.add_argument("--save",type=Path)
    p.add_argument("--arrival",choices=["steady","burst"],default="steady")
    p.add_argument("--workers",type=int,choices=range(1,6),default=2)
    a = p.parse_args()
    if not a.live and not a.loopback and (a.workers!=2 or a.arrival!="steady"):
        p.error("只有真实请求或回环请求可以改变调度参数")
    if a.save and a.save.exists():
        p.error("保存路径已存在")
    if a.loopback:
        with local_server() as port:
            report = run(port,"loopback",a.arrival,a.workers)
    elif a.live:
        report = run(8001,"live",a.arrival,a.workers)
    elif a.read:
        report = json.loads(a.read.read_text(encoding="utf-8"))
    else:
        report = fixture(a.fault or "none")
    if a.save:
        with a.save.open("x",encoding="utf-8") as f:
            json.dump(report,f,ensure_ascii=False,indent=2)
    result = evaluate(report)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 1 if result["issues"] else 0

if __name__=="__main__":
    try:
        raise SystemExit(main())
    except (ValueError,TypeError,KeyError,IndexError,OSError,http.client.HTTPException) as error:
        raise SystemExit("测试中止，保留旧版。"+str(error))
