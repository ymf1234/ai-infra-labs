"""第 26 季 · 球馆值班台。不开服务也能运行全部模拟和报告。"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys
import time

from drills import FAULTS, exercise
from monitor import metrics, replay
from venue import CASE, compare, load, require

HERE = Path(__file__).resolve().parent
STATES = dict(
    normal="未触发",
    pending="等待确认",
    firing="告警中",
    warming="窗口未齐",
    missing="缺样本",
    stale="样本过期",
    quiet="无流量",
    low="样本过少",
)
GATES = dict(
    quality="合格率",
    tail="成功请求 P95",
    budget="预算",
    savings="单位节省",
    no_regression="无退步票",
    allocated="费用分配",
)
STAGES = dict(
    queue="排队",
    search_timeout="检索超时",
    search_retry="二次检索",
    guard="并行检查",
    generate="生成",
)


def analyze(data):
    report = compare(data)
    conf = data["monitoring"]
    report["acceptance"] = data["acceptance"]
    report["policy"] = {k: v for k, v in conf.items() if k != "windows"}
    report["alerts"] = replay(conf)
    return report


def percent(r):
    return "未定义" if r is None else f"{100 * r:.2f}%"


def demo(report):
    out = ["球馆值班台  /  本地 CPU 模拟", "", "一、同一批票，两笔完整账单"]
    for mode, label in (("baseline", "基准"), ("expanded", "扩容")):
        data = report[mode]
        s, b, t = data["stats"], data["bill"], data["trace"]
        gap = "未定义" if t["max_gap_ms"] is None else f"{t['max_gap_ms']} ms"
        price = "未定义" if b["unit_fen"] is None else f"{b['unit_fen']:.2f} 分"
        out += [
            f"{label}  {s['deliveries']} 行 → {s['attempts']} 次执行 → {s['ingress']} 张票",
            f"  成功 {s['success']}，准时成功 {s['fast']}，合格 {s['good']}，合格率 {percent(s['good_rate'])}",
            f"  成功耗时 P95 {s['p95_ms']} ms，累计桶 {s['buckets']}（250、500、1000 ms 与无穷）",
            f"  总支出 {b['total_fen']} 分，含空闲 {b['idle_fen']:g} 分，每张合格票 {price}",
            f"  东队 {b['allocation_fen']['east']} 分，西队 {b['allocation_fen']['west']} 分，未分摊 {b['allocation_fen']['unassigned']} 分",
            f"  票 {t['q']}，首词 {t['ttft_ms']} ms，末字 {t['elapsed_ms']} ms，最大词间隔 {gap}",
        ]
    d = report["decision"]
    ta = report["baseline"]["trace"]
    path = " → ".join(f"{STAGES[k]} {ta['durations_ms'][k]}" for k in ta["critical"])
    out += [
        "",
        "二、从票号沿追踪号和跨度号定位",
        f"  子段相加 {ta['sum_child_ms']} ms，含重叠。关键路径为 {path}，共 {ta['elapsed_ms']} ms。",
        f"  关联日志 {'、'.join(ta['timeout_evidence']) or '缺少证据'}",
        f"  扩容后端到端变化 {-d['saved_ms']:+d} ms，排队变化 {-d['stage_saved_ms']['queue']:+d} ms。",
        "",
        "三、独立的分钟级值班回放（下列事件只写入终端）",
    ]
    for t in report["alerts"]:
        if (
            t["notify"]
            or t["minute"] == 1
            or report["alerts"][t["minute"] - 2]["state"] != t["state"]
        ):
            event = {"open": "生成一条告警", "resolve": "告警条件解除", None: ""}[t["notify"]]
            out.append(f"  {t['minute']:02d} 分钟  {STATES[t['state']]}  {event}".rstrip())
    blockers = [GATES[k] for k, v in d["checks"].items() if not v]
    out += [
        "",
        "四、扩容验收",
        f"  新增合格 {d['gained']}，退步 {d['lost']}，扩容后不合格 {d['remaining']}",
        f"  总支出变化 {d['bill_change_fen']:+d} 分，单位合格成本节省 {percent(d['saving_ratio'])}。",
        "  本次配对回放通过，保留候选继续验证。"
        if d["accept"]
        else "  暂缓。未通过 " + "、".join(blockers),
        "  十张票只用于教学验收，不能推断线上长期服务水平。",
    ]
    return "\n".join(out)


def page(report):
    template = (HERE / "report.html").read_text(encoding="utf-8")
    # script 标签内嵌 JSON，不能让自定义日志闭合标签。
    raw = json.dumps(report, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    tag = '<script id="payload" type="application/json">'
    prefix, rest = template.split(tag, 1)
    _, suffix = rest.split("</script>", 1)
    return prefix + tag + raw + "</script>" + suffix


def select_tick(report, minute):
    require(1 <= minute <= len(report["alerts"]), "分钟编号不在回放范围")
    return report["alerts"][minute - 1]


def server(report, port, clock=time.monotonic):
    # 仅提供本机只读演示。没有写接口、路径映射、外部通知或动态执行。
    start = clock()
    html = page(report).encode()
    period = report["policy"]["period_s"]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/metrics":
                age = max(0, int(clock() - start))
                tick = report["alerts"][(age // 60) % len(report["alerts"])]
                payload = metrics(report, tick, 1 + age // period).encode()
                kind = "text/plain; version=0.0.4; charset=utf-8"
            elif self.path == "/":
                payload, kind = html, "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    class Local(HTTPServer):
        def server_bind(self):
            from socketserver import TCPServer

            TCPServer.server_bind(self)
            self.server_name, self.server_port = self.server_address

        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(4)
            return sock, addr

    return Local(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=["demo", "json", "metrics", "html", "serve", "gate"],
        nargs="?",
        default="demo",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--input", type=Path, default=CASE)
    source.add_argument(
        "--fault", choices=FAULTS, help="。".join(f"{k} {v}" for k, v in FAULTS.items())
    )
    parser.add_argument("--minute", type=int, default=10, help="metrics 中读取的分钟（从一开始）")
    parser.add_argument("--rounds", type=int, default=5, help="metrics 的累计批次数")
    parser.add_argument("--port", type=int, default=9826)
    opt = parser.parse_args()
    try:
        report = analyze(exercise(opt.fault) if opt.fault else load(opt.input))
        if opt.command == "serve":
            require(0 <= opt.port <= 65535, "端口越界")
            with server(report, opt.port) as httpd:
                print(
                    f"本机演示 http://127.0.0.1:{httpd.server_port}/  指标 /metrics，按 Ctrl+C 退出。",
                    flush=True,
                )
                try:
                    httpd.serve_forever()
                except KeyboardInterrupt:
                    pass
        elif opt.command == "metrics":
            print(metrics(report, select_tick(report, opt.minute), opt.rounds), end="")
        elif opt.command == "html":
            print(page(report))
        elif opt.command in ("json", "gate"):
            print(
                json.dumps(
                    report if opt.command == "json" else report["decision"],
                    ensure_ascii=False,
                    allow_nan=False,
                    indent=2,
                )
            )
            if opt.command == "gate" and not report["decision"]["accept"]:
                return 1
        else:
            print(demo(report))
        return 0
    except (ValueError, OSError, RecursionError) as e:
        print(f"无法验收：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
