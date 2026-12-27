"""只读分析 target.py trace 的单进程、单设备跟踪。所有导出时间按纳秒处理。"""
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import sys

DEMO=[("up",10,26),("up",26,42),("mul",47,55),("add",67,75),("down",80,96)]


def coverage(duration, spans):
    if duration <= 0:
        raise ValueError("窗口为空")
    gaps=[]
    edge=0
    for a,b in sorted(spans):
        if a>b:
            raise ValueError("活动结束早于开始")
        a,b=max(0,a),min(duration,b)
        if b<=a:
            continue
        if a>edge:
            gaps.append((edge,a))
        edge=max(edge,b)
    if edge<duration:
        gaps.append((edge,duration))
    empty=sum(y-x for x,y in gaps)
    return dict(window=duration,covered=duration-empty,uncovered=empty,gaps=gaps)


def inspect(db):
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    windows=list(db.execute("""
        SELECT e.start,e.end,coalesce(e.text,s.value),e.globalTid
        FROM NVTX_EVENTS e LEFT JOIN StringIds s ON e.textId=s.id
        WHERE e.eventType=59 AND coalesce(e.text,s.value)
        IN ('request','h2d','compute','d2h') ORDER BY e.start"""))
    if [s[2] for s in windows]!=["request","h2d","compute","d2h"]:
        raise ValueError("需要唯一的 request 及顺序完整的三个子范围")
    begin,end,_,tid=windows[0]
    last=begin
    if not end:
        raise ValueError("外层范围未闭合")
    for a,b,_,thread in windows[1:]:
        if b is None or not (thread==tid and last<=a<=b<=end):
            raise ValueError("子范围未闭合或线程不符")
        last=b
    has_count="copyCount" in {r[1] for r in db.execute(
        "PRAGMA table_info(CUPTI_ACTIVITY_KIND_MEMCPY)")}
    query="""
    SELECT k.start,k.end,k.deviceId,k.globalPid,k.contextId,k.streamId,
           k.correlationId,'kernel',s.value,0,1
    FROM CUPTI_ACTIVITY_KIND_KERNEL k LEFT JOIN StringIds s ON k.shortName=s.id
    WHERE k.start < ? AND k.end > ?
    UNION ALL
    SELECT m.start,m.end,m.deviceId,m.globalPid,m.contextId,m.streamId,
           m.correlationId,'copy',e.name,m.bytes,%s
    FROM CUPTI_ACTIVITY_KIND_MEMCPY m LEFT JOIN ENUM_CUDA_MEMCPY_OPER e ON m.copyKind=e.id
    WHERE m.start < ? AND m.end > ? ORDER BY 1
    """ % ("coalesce(m.copyCount,1)" if has_count else "1")
    rows=list(db.execute(query,(end,begin,end,begin)))
    if len({r[2:5] for r in rows})!=1:
        raise ValueError("设备活动为空或有多个设备、进程、上下文，请检查原始报告")
    records=[]
    for a,b,dev,pid,ctx,stream,cid,kind,name,size,count in rows:
        if a<begin or b>end or b<a or name is None:
            raise ValueError("事件名缺失或事件跨出同步窗口")
        records.append(dict(start_ns=a-begin,end_ns=b-begin,stream=stream,
                            correlation=cid,kind=kind,name=name,bytes=size,count=count))
    if not any(r["kind"]=="kernel" for r in records):
        raise ValueError("未找到内核")
    for direction in ("HTOD","DTOH"):
        if not any(r["kind"]=="copy" and direction in r["name"].upper()
                   for r in records):
            raise ValueError("未检测到 "+direction+"，请确认枚举和采集范围")
    return {"scope":"单进程选区内可见 kernel 和 memcpy，不代表整卡利用率",
            "activity":records,
            "coverage_ns":coverage(end-begin,[(r["start_ns"],r["end_ns"]) for r in records])}


def main():
    if len(sys.argv)==1:
        print(json.dumps({"source":"课堂演练 T1，微秒","events":DEMO,
                 "coverage":coverage(120,[(s,e) for _,s,e in DEMO])},ensure_ascii=False))
        return
    uri=Path(sys.argv[1]).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as db:
        print(json.dumps(inspect(db),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
