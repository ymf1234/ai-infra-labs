"""连接本机练习网关，指定网关启动时打印的第一个端口。"""
import argparse
import json
from http.client import HTTPException

from gateway import ticket
from net import call


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--id", default="A1")
    parser.add_argument("--text", default="南门在哪")
    parser.add_argument("--tenant", choices=("tickets","clinic"), default="tickets")
    parser.add_argument("--model", default="guide")
    parser.add_argument("--cap", type=int, default=2)
    parser.add_argument("--deadline", type=int, default=80)
    parser.add_argument("--game")
    parser.add_argument("--image", action="store_true")
    parser.add_argument("--ledger", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("请填写实际端口")
    data = ticket(args.id, text=args.text, tenant=args.tenant, model=args.model,
                  cap=args.cap, deadline_ms=args.deadline, game=args.game,
                  image="east-map" if args.image else None)
    try:
        status, obj, delay = (call(args.port, "/ledger") if args.ledger
                              else call(args.port, "/ask", data))
    except (OSError, ValueError, HTTPException) as error:
        parser.exit(1, f"本机请求未完成，请检查网关端口。{error}\n")
    print(json.dumps(dict(status=status, retry_after=delay, result=obj),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
