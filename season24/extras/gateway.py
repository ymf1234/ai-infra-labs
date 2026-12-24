"""第 480 课。请从本目录运行 python3 -B gateway.py demo。"""
import argparse
from contextlib import contextmanager, ExitStack
import json
from threading import Event

from engine import Gateway
from providers import Backend, FAST, DEEP
from net import HOST, call, listen


@contextmanager
def platform(fast=(), deep=(), *, port=0, **settings):
    with ExitStack() as stack:
        servers = {FAST: Backend(FAST, fast), DEEP: Backend(DEEP, deep)}
        ports = {model: stack.enter_context(listen(fn)) for model, fn in servers.items()}
        gw = Gateway(ports, **settings)
        entry = stack.enter_context(listen(gw, port))
        yield entry, gw, servers


def ticket(key="A1", **changes):
    return {**dict(tenant="tickets", id=key, text="南门在哪", cap=2, model="guide"), **changes}


def demo():
    """七次到达，走本机 HTTP，事件时间只由显式时钟推进。"""
    times = [0, 50, 60, 100, 200, 1000, 6000]
    requests = [ticket(), ticket(), ticket(text="北门在哪"), ticket("A2"),
                ticket("A3"), ticket("A3"), ticket("A4")]
    tick = 0
    replies = []
    with platform(["busy", "busy"], clock=lambda: tick) as (port, _, services):
        for tick, query in zip(times, requests):
            code, body, retry = call(port, "/ask", query)
            replies.append(dict(status=code, receipt=body, retry_after=retry))
        code, ledger, _ = call(port, "/ledger")
        if code != 200:
            raise RuntimeError("未能读到账本")
        count = {m.name: service.calls for m, service in services.items()}
    return dict(replies=replies, ledger=ledger, backend_calls=count)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="回放第 480 课")
    serve = commands.add_parser("serve", help="启动交互服务，Ctrl+C 退出")
    serve.add_argument("--port", type=int, default=0)
    serve.add_argument("--scenario", choices=("normal","drill","unknown","partial","timeout"),
                       default="normal")
    serve.add_argument("--trial", type=int, default=0, help="同价时试放精读的桶数，0 到 100")
    args = p.parse_args()
    if args.command == "demo":
        print(json.dumps(demo(), ensure_ascii=False, indent=2, sort_keys=True))
        return
    if not 0 <= args.port <= 65535 or not 0 <= args.trial <= 100:
        p.error("端口或试放数量超出范围")
    faults = dict(normal=[], drill=["busy", "busy"], unknown=["missing"],
                  partial=["partial"], timeout=["timeout"])[args.scenario]
    try:
        with platform(faults, port=args.port, trial=args.trial) as (port, gw, _):
            print(f"网关 http://{HOST}:{port}    快线 {gw.ports[FAST]}    精读 {gw.ports[DEEP]}",
                  flush=True)
            Event().wait()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        p.exit(1, f"本机启动失败，请检查端口。{error}\n")


if __name__ == "__main__":
    main()
