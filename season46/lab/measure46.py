"""Analyze one file per device and installation. Never infer energy from battery percentage."""
import json, math, re
from collections import defaultdict
from statistics import median
from assistant46 import CASES

def finite(x):
    return type(x) in (int,float) and math.isfinite(x) and x>=0

def energy(active_j,idle_j,good):
    if not finite(active_j) or not finite(idle_j) or active_j<idle_j or type(good)!=int or good<=0:
        return None
    return round((active_j-idle_j)/good,6)

def windows(rows):
    first,last=defaultdict(list),defaultdict(list)
    for r in rows:
        t=r["at_ms"]
        if 0<=t<60000:
            first[r["case"]].append(r["predraw_ms"])
        elif 540000<=t<600000:
            last[r["case"]].append(r["predraw_ms"])
    result={}
    for i in sorted(first.keys()|last.keys()):
        a,b=first.get(i,[]),last.get(i,[])
        start=median(a) if a else None
        end=median(b) if b else None
        delta=round((end-start)/start*100,3) if start and end is not None else None
        result[str(i)]=dict(first_n=len(a),last_n=len(b),first_ms=start,last_ms=end,change_pct=delta)
    return result

def summarize(rows,limit=100):
    if not rows or not finite(limit):
        raise ValueError("empty or bad threshold")
    first=rows[0]
    if not all(k in first for k in ("group","model","sdk","sha256","n")):
        raise ValueError("missing run ID")
    repeat=first["n"]!=-1
    key=("group","model","sdk","sha256")
    if not re.fullmatch("[a-f0-9]{64}",first["sha256"]) or type(first["group"])!=int or not first["model"]:
        raise ValueError("missing identity")
    prev=-1
    for n,r in enumerate(rows):
        if any(first[k]!=r[k] for k in key):
            raise ValueError("mixed groups")
        if not all(type(r[k])==int for k in ("case","n","pss_kb","thermal","sdk")):
            raise ValueError("integer fields")
        if not 0<=r["case"]<len(CASES) or not 0<=r["thermal"]<=6 or r["pss_kb"]<0:
            raise ValueError("range")
        if repeat and (r["n"]!=n or r["case"]!=n%len(CASES)):
            raise ValueError("gap or wrong order")
        if not repeat and (len(rows)!=1 or r["n"]!=-1 or r["at_ms"]!=0):
            raise ValueError("bad single query")
        if not all(finite(r[k]) for k in ("at_ms","predraw_ms","forward_ms")):
            raise ValueError("time")
        if not prev<r["at_ms"]<600000 or r["forward_ms"]>r["predraw_ms"]:
            raise ValueError("clock")
        if type(r["ok"])!=bool or type(r["answered"])!=bool:
            raise ValueError("boolean")
        if r["ok"] and r["answered"]!=(CASES[r["case"]][1] is not None):
            raise ValueError("wrong answer flag")
        prev=r["at_ms"]
    ms=sorted(r["predraw_ms"] for r in rows)
    pss=[r["pss_kb"] for r in rows if r["pss_kb"]]
    battery=[r["battery_raw"] for r in rows if type(r.get("battery_raw"))==int]
    return dict(**{k:first[k] for k in key},mode="series" if repeat else "manual",rows=len(rows),
                cases=len(set(r["case"] for r in rows)),last_submit_ms=prev,
                errors=sum(not r["ok"] for r in rows),
                correct_refusals=sum(r["ok"] and not r["answered"] for r in rows),
                deadline_ms=limit,
                battery_raw_range=[min(battery),max(battery)] if battery else None,
                useful=sum(r["ok"] and r["answered"] and r["predraw_ms"]<=limit for r in rows),
                predraw_p95_ms=ms[math.ceil(.95*len(ms))-1],
                peak_sampled_pss_kb=max(pss) if pss else None,
                max_thermal_code=max(r["thermal"] for r in rows),
                energy_j=None,windows=windows(rows) if repeat else {},
                verdict="须核对现场记录、终止原因与独立仪表，不能自动签收")

def analyze(path,limit):
    groups=defaultdict(list)
    with open(path,encoding="utf-8") as f:
        for line in f:
            row=json.loads(line)
            groups[row["group"]].append(row)
    if not groups:raise ValueError("empty file")
    return [summarize(rs,limit) for rs in groups.values()]
