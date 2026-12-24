"""Four local workers, a two-column reduction and an acknowledged fan-out.

Run this file as a script. All communication is through private process pipes.
"""
from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
from multiprocessing.connection import wait
import sys
import time

FLAGS = ("10", "1100000", "11100", "11110000")
FAULTS = ("none", "missing", "duplicate", "order", "exception", "exit",
          "shape", "wrong-total", "swapped", "rank", "stall", "extra")


class Rejected(Exception):
    def __init__(self, reason, rank, phase):
        self.reason, self.rank, self.phase = reason, rank, phase
        super().__init__(f"{reason} · rank={rank}, phase={phase}")


def labels(rows):
    if not isinstance(rows, (list, tuple)) or not 2 <= len(rows) <= 8:
        raise ValueError("请提供二至八个机位的标注")
    if any(not isinstance(s,str) or not 1 <= len(s) <= 512 or set(s)-set("01") for s in rows):
        raise ValueError("每个机位需提供一到五百一十二个零或一")
    # Independent oracle uses integer addition rather than the worker's count.
    return tuple((sum(int(x) for x in s),sum(1-int(x) for x in s)) for s in rows)


def worker(conn, rank, bits, fault):
    """Child side. Remain alive between local count and acknowledgement."""
    try:
        if fault == "exception":
            try:
                raise ArithmeticError("故障演练")
            except ArithmeticError as e:
                conn.send((rank,0,"error",type(e).__name__))
                raise SystemExit(6)
        local = bits.count("1"), bits.count("0")
        if fault == "shape":
            local = local[:1]
        if fault == "swapped":
            local = local[::-1]
        identity = rank+1 if fault == "rank" else rank
        report = identity,1,"local",local
        if fault == "order":
            conn.send((rank,2,"ack",local))
            return
        conn.send(report)
        if fault == "duplicate":
            conn.send(report)
        if not conn.poll(180):
            raise SystemExit(8)
        owner, sequence, kind, total = conn.recv()
        if (owner,sequence,kind) != (rank,2,"total"):
            raise SystemExit(9)
        if fault == "missing":
            return
        if fault == "stall":
            # Parent enforces its own shorter deadline and closes this pipe.
            conn.poll(180)
            return
        if fault == "wrong-total":
            total = total[0]+1,total[1]
        conn.send((rank,2,"ack",total))
        if fault == "extra":
            conn.send((rank,2,"ack",total))
        if fault == "exit":
            raise SystemExit(7)
    except (EOFError,BrokenPipeError,ConnectionResetError):
        # The coordinator can close early if another member failed.
        raise SystemExit(10)
    finally:
        conn.close()


def inspect(message, rank, phase, expected):
    if type(message) is not tuple or len(message)!=4:
        raise Rejected("format",rank,phase)
    source,seq,op,value = message
    if type(source) is not int or source!=rank:
        raise Rejected("rank",rank,phase)
    if op == "error":
        raise Rejected("exception",rank,phase)
    if type(seq) is not int or seq!=phase or op!={1:"local",2:"ack"}[phase]:
        tag = "duplicate" if phase==2 and seq==1 and op=="local" else "order"
        raise Rejected(tag,rank,phase)
    if type(value) is not tuple or len(value)!=2 or any(type(x) is not int or x<0 for x in value):
        raise Rejected("shape",rank,phase)
    if value != expected:
        raise Rejected("local-value" if phase==1 else "total-value",rank,phase)
    return value


def collect(conns, phase, expected, deadline):
    """Single deadline per phase, preserving per-pipe order."""
    pending = {c:i for i,c in enumerate(conns)}
    results = [None] * len(conns)
    while pending:
        remaining = deadline-time.monotonic()
        if remaining <= 0:
            raise Rejected("timeout",sorted(pending.values()),phase)
        ready = wait(list(pending),timeout=remaining)
        if not ready:
            raise Rejected("timeout",sorted(pending.values()),phase)
        for conn in ready:
            rank = pending.pop(conn)
            try:
                msg = conn.recv()
            except (EOFError,OSError):
                raise Rejected("missing",rank,phase) from None
            results[rank]=inspect(msg,rank,phase,expected[rank])
    return results


def shutdown(conns, workers):
    for conn in conns:
        conn.close()
    for p in workers:
        if p.is_alive():
            p.terminate()
    for p in workers:
        p.join(1)
        if p.is_alive():
            p.kill()
            p.join(1)
        if p.is_alive():
            raise RuntimeError("worker did not stop")
        p.close()


def run(rows=FLAGS, fault="none", target=2, timeout=10):
    """Two to eight local workers. Timeout is seconds per collection phase."""
    truth = labels(rows)
    if fault not in FAULTS:
        raise ValueError("未知故障类型")
    if fault!="none" and (type(target) is not int or target not in range(len(rows))):
        raise ValueError("故障目标编号超出成员范围")
    if type(timeout) not in (int,float) or not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("每阶段等待上限应为大于零且至多六十秒的数")
    if fault=="swapped" and truth[target][0]==truth[target][1]:
        raise ValueError("两列相同无法检验交换，请换一个机位")
    ctx = mp.get_context("spawn")
    workers, conns = [], []
    try:
        for rank,bits in enumerate(rows):
            parent,child=ctx.Pipe(duplex=True)
            conns.append(parent)
            p=ctx.Process(target=worker,name=f"camera-{rank}",
                          args=(child,rank,bits,fault if rank==target else "none"))
            try:
                p.start()
                workers.append(p)
            finally:
                child.close()
        local=collect(conns,1,truth,time.monotonic()+timeout)
        total=tuple(sum(col) for col in zip(*local))
        flat="".join(rows)
        expected=(flat.count("1"),flat.count("0"))
        if total!=expected:
            raise Rejected("reduce",None,1)
        for rank,c in enumerate(conns):
            try:
                c.send((rank,2,"total",total))
            except (EOFError,OSError):
                raise Rejected("missing",rank,2) from None
        replies=collect(conns,2,[expected]*len(rows),time.monotonic()+timeout)
        deadline=time.monotonic()+timeout
        codes=[]
        for rank,p in enumerate(workers):
            p.join(max(0,deadline-time.monotonic()))
            if p.exitcode is None:
                raise Rejected("timeout",rank,3)
            if p.exitcode!=0:
                raise Rejected("exit",rank,3)
            codes.append(p.exitcode)
            if conns[rank].poll(0):
                try:
                    conns[rank].recv()
                except EOFError:
                    pass
                else:
                    raise Rejected("extra",rank,3)
        if len({p.pid for p in workers}) != len(rows):
            raise Rejected("workers",None,3)
        return {"accepted":True,"workers":len(workers),"counts":local,
                "result":total,"acks":replies,"exit_codes":codes}
    finally:
        shutdown(conns,workers)


def main(argv=None):
    parser=argparse.ArgumentParser(description="本机镜头清单归约与逐员签收")
    parser.add_argument("--rows",nargs="+",default=FLAGS,metavar="BITS")
    parser.add_argument("--fault",choices=FAULTS,default="none")
    parser.add_argument("--target",type=int,default=2)
    parser.add_argument("--timeout",type=float,default=10)
    args=parser.parse_args(argv)
    try:
        value=run(args.rows,args.fault,args.target,args.timeout)
    except ValueError as e:
        parser.error(str(e))
    except Rejected as e:
        print(json.dumps(dict(accepted=False,reason=e.reason,rank=e.rank,phase=e.phase)))
        return 1
    print(json.dumps(value))
    return 0


if __name__=="__main__":
    sys.exit(main())
