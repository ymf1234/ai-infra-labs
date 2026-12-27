"""Bounded cooperative CPU service. Each tick runs one sampler step."""
from collections import deque
from html import escape
from string import Template
import base64
import json
import re

from tiny import ROOT, trajectory, grid, schedule

EVENT = json.loads((ROOT/"event.json").read_text(encoding="utf8"))
LAYOUT = Template((ROOT/"layout.html.in").read_text(encoding="utf8"))
SIZES = {"wide": (1536,1024), "portrait": (1080,1440)}


def poster(shape, dots, event=None, embed=False):
    if shape not in SIZES:
        raise ValueError("unknown layout")
    info = dict(EVENT if event is None else event)
    if info.pop("source") != "lake.png" or not re.fullmatch(
            r"(?:[01]\d|2[0-3]):[0-5]\d", info["time"]):
        raise ValueError("invalid image or time")
    image = "lake.png"
    if embed:
        image = "data:image/png;base64,"+base64.b64encode((ROOT/image).read_bytes()).decode()
    cells = "".join('<i></i>' if s=="#" else '<i class="off"></i>' for line in dots for s in line)
    return LAYOUT.substitute({k:escape(v) for k,v in info.items()}, image=image,
                             shape=shape, cells=cells)


class Queue:
    def __init__(self, limit=3, history=48):
        self.limit = limit
        self.history = history
        self.jobs = {}
        self.wait = deque()
        self.active = None

    def submit(self, key, seed=44, steps=8, label="圆月", time=None):
        if type(key) != str or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", key):
            raise ValueError("invalid job key")
        if type(seed) != int or not 0 <= seed <= 2**32-1 or label not in ("弯道", "圆月"):
            raise ValueError("invalid seed or label")
        schedule(steps)
        time = EVENT["time"] if time is None else time
        if type(time) != str or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", time):
            raise ValueError("invalid time")
        spec = dict(seed=seed, steps=steps, label=label, time=time)
        if key in self.jobs:
            if self.jobs[key]["spec"] != spec:
                raise ValueError("key conflict")
            return self.jobs[key]
        if len(self.wait) + int(self.active is not None) >= self.limit or len(self.jobs) >= self.history:
            raise OverflowError("queue or history full")
        self.jobs[key] = dict(key=key, spec=spec, state="queued", done=0)
        self.wait.append(key)
        return self.jobs[key]

    def cancel(self, key):
        job = self.jobs[key]
        if job["state"] == "queued":
            self.wait.remove(key)
            job["state"] = "cancelled"
        elif job["state"] == "running":
            job["state"] = "cancelling"
        return job

    def tick(self):
        if self.active is None:
            if not self.wait:
                return None
            key = self.wait.popleft()
            job = self.jobs[key]
            params = dict(job["spec"])
            params.pop("time")
            self.active = (key, trajectory(**params))
            job["state"] = "running"
        key, iterator = self.active
        job = self.jobs[key]
        try:
            if job["state"] == "cancelling":
                job["state"] = "cancelled"
            else:
                if job["done"] == 0:
                    next(iterator)  # initial noise is not a denoising step
                t, z = next(iterator)
                job["done"] += 1
                if t == 0:
                    job.update(state="ready", dots=grid(z))
        except Exception:
            job["state"] = "failed"
            raise
        finally:
            if job["state"] != "running":
                iterator.close()
                self.active = None
        return job

    def render(self, key, shape, embed=False):
        job = self.jobs[key]
        if job["state"] != "ready":
            raise ValueError("job not ready")
        return poster(shape, job["dots"], dict(EVENT, time=job["spec"]["time"]), embed)


def server():
    """Single threaded, local demonstration. POST /step drives one step."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    queue = Queue()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, data, html=False):
            payload = (data if html else json.dumps(data, ensure_ascii=False)).encode("utf8")
            self.send_response(code)
            self.send_header("Content-Type", ("text/html" if html else "application/json")+"; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            try:
                if self.headers.get_content_type() != "application/json":
                    raise ValueError("JSON required")
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 1024:
                    raise ValueError("body size")
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError("object expected")
                if self.path == "/jobs":
                    self.reply(200, queue.submit(**data))
                elif self.path == "/step":
                    self.reply(200, queue.tick())
                elif self.path == "/cancel":
                    self.reply(200, queue.cancel(data["key"]))
                else:
                    self.reply(404, "unknown operation")
            except OverflowError:
                self.reply(429, "queue or history full")
            except (TypeError, KeyError, ValueError):
                self.reply(400, "invalid request or conflicting key")

        def do_GET(self):
            parts = self.path.split("/")
            if len(parts) not in (3,4) or parts[1] != "jobs" or parts[2] not in queue.jobs:
                self.reply(404, "unknown job")
            elif len(parts) == 3:
                self.reply(200, queue.jobs[parts[2]])
            else:
                try:
                    self.reply(200, queue.render(parts[2],parts[3],True), True)
                except ValueError:
                    self.reply(409, "job not ready or layout unknown")
    return HTTPServer(("127.0.0.1", 0), Handler)


if __name__ == "__main__":
    with server() as http:
        print("http://127.0.0.1:%d" % http.server_port, flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
