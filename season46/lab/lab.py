"""Season 46. Host checks and device protocol are intentionally separate."""
import argparse, json, sys, unittest
from assistant46 import ROOT, CASES, EVENT, WORDS, WEIGHTS, ask, assess, quantize, encode, score
from measure46 import analyze, energy, windows

def read(name):
    return json.loads((ROOT/name).read_text(encoding="utf-8"))

def records():
    p=read("public.json")
    r=p["peak_RSS_GiB"]
    host="本机 CPU，手设线性分类器与虚构题单"
    sim="教学算例，非设备观测"
    pub="PyTorch 公开 S24+ 历史实测汇总，非本季助手"
    wait="待授权目标机实测"
    d={}
    def add(n,kind,**kw):
        d[str(n)]={"scope":kind,**kw}
    add(901,host,lookup=ask("哪里集合"),live_change=ask("现在延期了吗"),write=ask("取消报名"))
    add(902,pub,cpu=p["speed_conditions"],selected_ratio=6/8,source=p["public_source"])
    add(903,pub,reported_RSS_GiB=r,reported_file_GiB=p["rounded_file_GiB"],
        peak_reduction_pct_approx=round((1-r["SpinQuant"]/r["BF16"])*100,2),
        exercise_MiB=1536-180-240-128-220)
    add(904,host,weights=len(WEIGHTS)*len(WORDS),baseline=assess(),
        direct_lookup_equal=all(ask(q)==dict(CASES[:12]).get(q) for q,_ in CASES))
    add(905,pub,reference=p,our_device={"query_ms":None,"pss_kb":None,"thermal":None,"energy_j":None})
    add(906,host,features=encode("哪里集合"),scores=score(encode("哪里集合"),WEIGHTS),
        host_pytorch="2.2.2，原模型与 JIT 追踪图各通过 16 题，另见 export46.py --host-only",
        mobile_export=read("host-export.json"))
    add(907,host+"，取整再还原，非整数内核",fp=assess(),q4=assess(quantize(4)),q8=assess(quantize(8)))
    add(908,"本机版本排错",failure="PyTorch 2.2.2 + Python 3.12 的 torch.export 报 Python 3.12+ not yet supported for torch.compile",
        boundary=[x for x in [.49,.5,.51] if (x>=.5)!=(x>.5)])
    add(909,wait,requested="XNNPACK CPU",device_trace=None,observed_backend=None)
    add(910,wait,local_expected=[ask(q) for q in ["哪里集合","现在延期了吗"]],offline_first_launch=None)
    add(911,sim,segments_ms=[12,6,16,11],predraw_ms=974-940,visible_ms=985-940)
    add(912,sim,model_KV=False,hypothetical_KV_bytes_per_token=2*12*4*64*2,session_tokens=[512//i for i in (1,2,4)])
    add(913,sim,frames_ms=[9,11,24,12,22],over=sum(t>1000/60 for t in [9,11,24,12,22]),wait_ms=[0,8,16])
    rows=[dict(case=0,at_ms=t,predraw_ms=v) for t,v in zip([0,1100,2200,540000,541100,542200],[18,20,22,24,26,28])]
    add(914,sim,windows=windows(rows),device_frequency=None,thermal_status=None)
    add(915,sim,active_j=18,idle_j=7.2,useful=3,extra_per_useful_j=energy(18,7.2,3),measured_j=None)
    add(916,host,from_card=EVENT["title"],place=ask("在哪集合"),ambiguous=ask("几点开跑，哪里集合"),unsupported=ask("哪天封路"))
    add(917,sim,keep=["model_sha256","selected_index"],cancelled_epoch=7,active_epoch=8,stale_visible=7==8)
    add(918,sim,budget_MiB=640,tiers={"full":760,"short":600,"card":80},system_pressure="暂停新请求")
    add(919,sim,good_A=8,good_B=10,joules_per_useful=[energy(20,4,8),energy(22,4,10)],matched_phone_runs=None)
    add(920,wait,local_cases=assess(),java="Android 35 与 ExecuTorch 1.0.0 接口完成 javac 编译检查",
        host_replay="Linux x86_64，XNNPACK 与便携版均完成导出及独立回放，各通过 16 题",
        pending=["APK 构建安装","断网首问","十分钟连续查询","运行归属","能耗与跨机复测"])
    return d

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="cmd",required=True)
    sub.add_parser("show").add_argument("lesson",choices=list(map(str,range(901,921))))
    sub.add_parser("check")
    sub.add_parser("replay")
    s=sub.add_parser("ask")
    s.add_argument("question")
    s.add_argument("--bits",type=int,choices=[4,8])
    s=sub.add_parser("analyze")
    s.add_argument("log")
    s.add_argument("--limit",type=float,default=100)
    args=parser.parse_args()
    if args.cmd=="show":obj=read("results.json")[args.lesson]
    elif args.cmd=="replay":obj=records()
    elif args.cmd=="ask":
        result=ask(args.question,quantize(args.bits) if args.bits else WEIGHTS)
        obj={"公告":EVENT["title"],"结果":result if result else "待现场确认"}
    elif args.cmd=="analyze":obj=analyze(args.log,args.limit)
    else:
        suite=unittest.defaultTestLoader.discover(str(ROOT),pattern="test46.py")
        if not suite.countTestCases() or not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            sys.exit(1)
        return
    print(json.dumps(obj,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
