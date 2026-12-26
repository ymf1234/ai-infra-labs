#!/usr/bin/env python3
"""球馆手册的双进程 KV 实验。Python 3.10+，仅标准库。"""
import argparse
import collections
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import queue
import statistics
import struct
import tempfile
import time

ROOT = Path(__file__).resolve().parent
PAGES = ["本馆失物在东门。", "上午八点开放入场", "周末十点停止入场", "儿童须有家长陪同",
         "二楼茶水免费供应", "请把球具放回原处", "场内禁止携带食物", "离开前请检查物品"]
MANUAL = "".join(PAGES)
assert all(len(s) == 8 for s in PAGES)
QUESTIONS = ["去哪？", "失物去哪领？", "哪个门？"]
LABELS = ["东", "西", "待查"]
BLOCK = 8
ROW = struct.Struct("<16d")
HEADER = struct.Struct("<I")
VERSION = "fixture-v1"
CTX = "court-demo"
clock = time.perf_counter_ns

def attention(q, rows, layer):
    start = layer * 8
    logits = [sum(a * b for a, b in zip(q, r[start:start+4])) / 2 for r in rows]
    top = max(logits)
    weights = [math.exp(a - top) for a in logits]
    mass = sum(weights)
    return tuple(sum(w * r[start+4+j] for w, r in zip(weights, rows)) / mass for j in range(4))

def extend(rows, text, version=VERSION, offset=0):
    """追加字符对应的两层单头 KV。这个固定权重微型因果注意力只做方向线索复制。"""
    if version not in (VERSION, "fixture-v2"):
        raise ValueError("未知模型版本")
    gain = 24.0 if version == VERSION else 19.0
    if not text:
        raise ValueError("请提供至少一个新词元")
    for token in text:
        pos = offset + len(rows)
        east, west = float(token == "东"), float(token == "西")
        marker = east + west
        phase = (ord(token) % 13) / 13
        k = (marker, phase, math.sin(pos), math.cos(pos))
        scale = 1.0 if version == VERSION else 0.75
        v = (east*scale, west*scale, 0.2, phase)
        q = (gain if token == "？" else 0.5, 0.2, math.sin(pos), math.cos(pos))
        low = k + v
        z = attention(q, rows + [low], 0)
        upper = (marker, z[3], k[2], k[3], east + z[0], west + z[1], 0.2, z[3])
        rows.append(low + upper)
        out = attention(q, rows, 1)[:3]
    return out

def prefill(text=MANUAL, version=VERSION, offset=0):
    rows = []
    extend(rows, text, version, offset)
    return rows

def predict(rows, suffix="失物去哪领？", version=VERSION, offset=0):
    y = extend(list(rows), suffix, version, offset)
    return {"scores": list(y), "route": LABELS[max(range(3), key=y.__getitem__)]}

def diff(left, right):
    if len(left["scores"]) != 3 or len(right["scores"]) != 3:
        raise ValueError("需要两行三列分数")
    return max(abs(a-b) for a,b in zip(left["scores"],right["scores"]))

def matched(old, new):
    return next((i for i, p in enumerate(zip(old,new)) if p[0]!=p[1]), min(len(old),len(new)))

def payload(rows):
    return b"".join(ROW.pack(*r) for r in rows)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def identity(text, index, version=VERSION, tenant=CTX):
    end=(index+1)*BLOCK
    if index<0 or end>len(text):
        raise ValueError("范围越界")
    return dict(tenant=tenant, model=version, start=index*BLOCK, end=end, layout="2x2x1x4-f64le",
                tokenizer="unicode-codepoint-v1", prefix=digest(text[:end].encode()))

def frame(text, rows, i, version=VERSION, tenant=CTX):
    meta=identity(text,i,version,tenant)
    body=payload(rows[meta["start"]:meta["end"]])
    if len(body)!=ROW.size*BLOCK:
        raise ValueError("块内容不完整")
    header=json.dumps(dict(meta=meta,sha256=digest(body)),sort_keys=True,separators=(",",":")).encode()
    return HEADER.pack(len(header)) + header + body

def restore(raw, text, i, version=VERSION, tenant=CTX):
    if len(raw)<HEADER.size:
        raise ValueError("缺少长度")
    length=HEADER.unpack_from(raw,0)[0]
    split=HEADER.size+length
    if length>2048 or len(raw)!=split+BLOCK*ROW.size:
        raise ValueError("块长度不符")
    obj=json.loads(raw[HEADER.size:split])
    if not isinstance(obj,dict) or obj.get("meta")!=identity(text,i,version,tenant):
        raise ValueError("块身份不符")
    body=raw[split:]
    if digest(body)!=obj.get("sha256"):
        raise ValueError("块内容校验失败")
    rows=list(ROW.iter_unpack(body))
    if not all(math.isfinite(x) for row in rows for x in row):
        raise ValueError("出现非有限数")
    return rows

def moments(values):
    ns=sorted(values)
    return dict(count=len(ns), median_us=round(statistics.median(ns)/1000,3),
                p95_us=round(ns[math.ceil(len(ns)*.95)-1]/1000,3),ns=values)

def measure(fn, n=15, inner=1):
    fn()
    samples=[]
    for _ in range(n):
        start=clock()
        for _ in range(inner):fn()
        samples.append((clock()-start)/inner)
    return moments(samples)

def manual_tests(rows):
    report={}
    rounds=[]
    text=MANUAL
    live=list(rows)
    for question in QUESTIONS:
        answer=predict(live,question)
        rounds.append(dict(question=question,before=len(text),new=len(question),sent=len(text+question),answer=answer["route"]))
        addition=question+answer["route"]
        extend(live,addition)
        text+=addition
    report["621"]=dict(pages=PAGES,characters=len(MANUAL),tokenizer="每个 Unicode 码点一枚",rounds=rounds)
    report["622"]=dict(layers=2,kv_heads=1,head_dim=4,element_bytes=8,bytes_per_token=ROW.size,
                       bytes_per_block=BLOCK*ROW.size,bytes_full=len(payload(rows)))
    full=predict([],MANUAL+QUESTIONS[1])
    reused=predict(rows,QUESTIONS[1])
    report["623"]=dict(full=full,cached=reused,max_abs=diff(full,reused),new_tokens=len(QUESTIONS[1]))
    truncated=predict(prefill(MANUAL[-16:],offset=48),offset=48)
    report["624"]=dict(first_evidence=MANUAL.index('东'),kept=[48,64],full=full,tail=truncated,
                       scope="从手册尾部16字重新建上下文，保留绝对位置，无前文状态")
    report["625"]=[]
    for edit in (5,20,63,64):
        other=(MANUAL[:edit]+"西"+MANUAL[edit+1:]) if edit<64 else MANUAL+"新"
        common=matched(MANUAL,other)
        report["625"].append(dict(edit=edit,matched=common,blocks=common//BLOCK,recompute_start=common//BLOCK*BLOCK))
    return report

def storage_tests(report, rows, path):
    frames=[frame(MANUAL,rows,i) for i in range(8)]
    report["626"]=dict(block0=identity(MANUAL,0),block1=identity(MANUAL,1),
                       header_bytes=len(frames[0])-1024,frame_bytes=len(frames[0]))
    files=[path/f"{i}.bin" for i in range(8)]
    for f,b in zip(files,frames):f.write_bytes(b)
    def sync_write():
        with files[0].open('wb') as fp:
            fp.write(frames[0]);fp.flush();os.fsync(fp.fileno())
    report["627"]=dict(write=measure(sync_write,11),read=measure(files[0].read_bytes,11),
                       scope="单块，写入含打开、关闭、flush 和 fsync，读取未清系统缓存")
    # Actually load blocks in RAM or from the temporary directory for the prefix lengths below.
    trace=[]
    hot=collections.OrderedDict()
    for length in (8,16,24,16,32):
        for i in range(length//BLOCK):
            source="ram" if i in hot else "file"
            block=hot.pop(i) if i in hot else restore(files[i].read_bytes(),MANUAL,i)
            hot[i]=block
            victim=hot.popitem(last=False)[0] if len(hot)>2 else None
            trace.append(dict(request=length,block=i,source=source,evicted=victim,after=list(hot)))
    def replay(capacity):
        lru=collections.OrderedDict()
        hits=0
        for event in trace:
            block=event["block"]
            if block in lru:
                hits+=1
                lru.pop(block)
            lru[block]=True
            if len(lru)>capacity:lru.popitem(last=False)
        return hits
    report["628"]=dict(trace=trace,capacity=2,ram=sum(r["source"]=="ram" for r in trace),
                       replay_hits={str(i):replay(i) for i in (1,2,3,4)})
    report["629"]=dict(scope="教学排队模型，单通道先来先服务，无抢占",jobs=[
        dict(prefetch_ms=p,urgent_at=2,urgent_ms=3,finish_ms=max(2,p)+3) for p in (0,1,5,12)])
    bad=bytearray(frames[2]);bad[-3]^=1
    files[2].write_bytes(bad)
    restored=[]
    for i,f in enumerate(files):
        try:restored.extend(restore(f.read_bytes(), MANUAL,i))
        except ValueError as e:
            error=str(e)
            break
    else:raise RuntimeError("未拦截损坏块")
    keep=len(restored)
    extend(restored,MANUAL[keep:])
    report["630"]=dict(index=i,error=error,reused=keep,rebuilt=len(restored)-keep,
                       max_abs=diff(predict(restored),predict(rows)))
    report["631"]=dict(control=dict(version=VERSION,tenant=CTX,count=len(frames),next_position=64,suffix=QUESTIONS[1]),
                       kv_bytes=len(payload(rows)),framed_bytes=sum(map(len,frames)),first_meta=identity(MANUAL,0))
    return frames

def writer(pipe, report, omit):
    try:
        rows=prefill()
        start=clock()
        sent=[]
        for i in range(8):
            if i==omit:continue
            raw=frame(MANUAL,rows,i)
            pipe.send_bytes(bytes([i])+raw)
            sent.append(len(raw)+1)
        report.put(("writer",dict(pid=os.getpid(),sizes=sent,send_ns=clock()-start)))
    finally:pipe.close()

def reader(pipe, report):
    chunks={}
    wait_at=clock()
    try:
        while len(chunks)<8:
            if not pipe.poll(15):
                raise TimeoutError("等待输入超时")
            try:message=pipe.recv_bytes()
            except EOFError:break
            i=message[0]
            if i in chunks:raise ValueError("重复块")
            chunks[i]=restore(message[1:],MANUAL,i)
        limit=clock()
        missing=sorted(set(range(8))-chunks.keys())
        used=missing[0] if missing else 8
        rows=[row for i in range(used) for row in chunks[i]]
        if used<8:extend(rows,MANUAL[used*BLOCK:])
        answer=predict(rows)
        report.put(("reader",dict(pid=os.getpid(),received=sorted(chunks),missing=missing,reused=used*BLOCK,
                            wait_us=(limit-wait_at)/1000,answer=answer,rebuilt=64-used*BLOCK)))
    finally:pipe.close()

def transfer(omit=None):
    ctx=mp.get_context("spawn")
    recv,send=ctx.Pipe(duplex=False)
    info=ctx.Queue()
    workers=[ctx.Process(target=reader,args=(recv,info)),ctx.Process(target=writer,args=(send,info,omit))]
    try:
        for proc in workers:proc.start()
        recv.close();send.close()
        data=dict(info.get(timeout=30) for _ in workers)
        for proc in workers:
            proc.join(15)
            if proc.exitcode!=0:raise RuntimeError("子进程异常")
        a=data['writer'];b=data['reader']
        data['different_processes']=a.pop('pid')!=b.pop('pid')
        data['payload_with_envelopes']=sum(a['sizes'])
        return data
    finally:
        for p in workers:
            if p.is_alive():p.terminate();p.join()
        recv.close();send.close();info.close();info.join_thread()

def slow_reader(channel, ack, delay):
    ack.set()
    for i in range(6):
        block=channel.get(timeout=15)
        if block[0]!=i:raise ValueError("接收顺序不符")
        time.sleep(delay)

def pressure(frames,delay):
    ctx=mp.get_context("spawn")
    q,ack=ctx.Queue(maxsize=1),ctx.Event()
    consumer=ctx.Process(target=slow_reader,args=(q,ack,delay))
    consumer.start()
    try:
        if not ack.wait(15):raise TimeoutError("接收进程未就绪")
        waits=[]
        for i in range(6):
            start=clock();q.put((i,frames[i]),timeout=15);waits.append(clock()-start)
        consumer.join(15)
        if consumer.exitcode!=0:raise RuntimeError("接收进程异常")
        return dict(delay_ms=delay*1000,capacity=1,put_wait_ns=waits,total_put_ms=round(sum(waits)/1e6,3))
    finally:
        if consumer.is_alive():consumer.terminate();consumer.join()
        q.close();q.join_thread()

def wire_ms(mib,gibps,setup_ms):
    if gibps<=0 or mib<0 or setup_ms<0:raise ValueError("参数越界")
    return setup_ms + mib*1000/(1024*gibps)

def choose(frames, old, new, version=VERSION, tenant=CTX, allow=True):
    reused=[]
    if allow:
        for i,b in enumerate(frames[:matched(old,new)//BLOCK]):
            try:reused.extend(restore(b,new,i,version,tenant))
            except ValueError:break
    kept=len(reused)
    if new[kept:]:extend(reused,new[kept:],version)
    ref=predict([],new+QUESTIONS[1],version)
    got=predict(reused,version=version)
    return dict(reused=kept,rebuilt=len(new)-kept,route=got["route"],max_abs=diff(got,ref))

def timing_tests(report,rows,frames):
    raw=payload(rows)
    def copy():return memoryview(raw).tobytes()
    def checked():return [restore(f,MANUAL,i) for i,f in enumerate(frames)]
    report["636"]=dict(copy=measure(copy,31,100),checked_restore=measure(checked,21),recalculate=measure(prefill,15),
                       bytes=len(raw),scope="一次复制8 KiB，独立校验八个块，与完整手册重算分别计时")
    stamps=[]
    cache=[]
    start=clock()
    result=extend(cache,MANUAL+QUESTIONS[1])
    stamps.append(clock()-start)
    indices=[]
    for _ in range(4):
        idx=max(range(3),key=result.__getitem__)
        indices.append(idx)
        result=extend(cache,['东','西','待'][idx])
        stamps.append(clock()-start)
    report['637']=dict(times_ns=stamps,first_ms=round(stamps[0]/1e6,5),
        mean_gap_ms=round((stamps[-1]-stamps[0])/4e6,5),feedback=indices,
        scope="首段为进程内首组分数就绪，后面四段包含一次贪心选择和一次增量前向，无界面和网络")
    report['638']=dict(scope="远端搬运教学估算，不是实测",mib=8,setup_ms=.5,recompute_ms=6,
            cases=[dict(gibps=g,ms=wire_ms(8,g,.5)) for g in (1,2,4)],break_even_gibps=8000/(5.5*1024))
    new_rows=prefill(MANUAL, "fixture-v2")
    changed_frames=sum(frame(MANUAL,new_rows,i,"fixture-v2")[-1024:]!=frames[i][-1024:] for i in range(8))
    report['639']=dict(changed_payloads=changed_frames,
        v1=predict(rows),v2=predict(new_rows,version="fixture-v2"),
        mixed_version_gap=diff(predict(rows,version="fixture-v2"),predict(new_rows,version="fixture-v2")),
        changed=choose(frames,MANUAL,MANUAL,"fixture-v2"),
        restored=choose(frames,MANUAL,MANUAL),other_tenant=choose(frames,MANUAL,MANUAL,tenant="other"))
    report['640']={
        "same":choose(frames,MANUAL,MANUAL),
        "append":choose(frames,MANUAL,MANUAL+"今日加场"),
        "early":choose(frames,MANUAL,MANUAL.replace("东","西")),
        "late":choose(frames,MANUAL,MANUAL[:52]+"红"+MANUAL[53:]),
        "slow_link":choose(frames,MANUAL,MANUAL,allow=wire_ms(8,1,.5)<6),
        "version":choose(frames,MANUAL,MANUAL,"fixture-v2"),
        "scope":"使用合法整块前缀。slow_link 用第 638 课 8 MiB 的假设决定走重算，其他项为本机重放。"
    }

def run():
    rows=prefill()
    report=manual_tests(rows)
    with tempfile.TemporaryDirectory(prefix="kv32-") as tmp:
        frames=storage_tests(report,rows,Path(tmp))
    report["632"]=transfer()
    new=report["632"]["reader"]["answer"]
    ref=predict([],MANUAL+QUESTIONS[1])
    report["633"]=dict(full=ref,transferred=new,max_abs=diff(new,ref),decision=ref["route"]==new["route"])
    report['634']=transfer(3)
    report['634']['max_abs']=diff(ref,report['634']['reader']['answer'])
    report['634']['reason']="写端已关闭，已知不再补发，立即重建缺口之后的状态。poll 另设 15 秒故障上限。"
    report['635']=[pressure(frames,p) for p in (0,.02)]
    timing_tests(report,rows,frames)
    validate(report)
    return report

def validate(d):
    assert set(d)==set(map(str,range(621,641)))
    assert d['622']['bytes_full']==8192 and d['623']['max_abs']==0
    assert d['624']['full']['route']=='东' and d['624']['tail']['route']=='待查'
    assert d['628']['ram']==d['628']['replay_hits']['2']
    assert d['630']['reused']==16 and d['630']['max_abs']==0
    assert d['632']['different_processes'] and d['632']['reader']['reused']==64
    assert d['633']['max_abs']==0 and d['634']['max_abs']==0
    assert d['634']['reader']['reused']==24 and d['634']['reader']['rebuilt']==40
    assert d['639']['mixed_version_gap']>0 and d['639']['changed_payloads']>=1
    assert d['639']['changed']['reused']==0 and d['639']['other_tenant']['reused']==0
    assert d['640']['early']['route']=='西' and d['640']['late']['reused']==48
    assert all(row['max_abs']==0 for row in d['640'].values() if isinstance(row,dict))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='action',required=True)
    show=commands.add_parser('show')
    show.add_argument('lesson',type=int,choices=range(621,641))
    show.add_argument('--input',type=Path,default=ROOT/'results.json')
    test=commands.add_parser('run')
    test.add_argument('--output',type=Path,default=Path('my-results.json'))
    commands.add_parser('check')
    args=parser.parse_args()
    if args.action=='show':
        print(json.dumps(json.loads(args.input.read_text(encoding='utf8'))[str(args.lesson)],ensure_ascii=False,indent=2))
    elif args.action=='check':
        validate(json.loads((ROOT/'results.json').read_text(encoding='utf8')))
        print("20 课记录校验通过。")
    else:
        if args.output.exists():raise SystemExit("已有结果文件，请指定新的 --output。")
        report=run()
        with args.output.open('x',encoding='utf8') as out:json.dump(report,out,ensure_ascii=False,indent=2)
        print("已完成两进程交接、尾部重算与恢复检查。",args.output)

if __name__=='__main__':main()
