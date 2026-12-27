"""Season 44: source records, pure CPU replay, editable posters."""
import argparse
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import mean
import struct
from tiny import WEIGHTS, ROOT, network, sample, trajectory, mix, alpha, grid, moon, overlap
from service import Queue, EVENT, SIZES, poster


def digest(name):
    return hashlib.sha256((ROOT/name).read_bytes()).hexdigest()


def dimensions(name):
    with (ROOT/name).open("rb") as f:
        h = f.read(24)
    if h[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(name)
    return list(struct.unpack(">II",h[16:24]))


def contrast(rgb, base=(0,27,52)):
    def light(color):
        channels = [v/255 for v in color]
        linear = [v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
        return sum(a*b for a,b in zip(linear,[.2126,.7152,.0722]))
    lo, hi = sorted([light(rgb),light(base)])
    return round((hi+.05)/(lo+.05),2)


def compare():
    # A centred disk is a reference, not the only valid response to the prompt.
    result = []
    for eta in (0,1):
        for steps in (2,4,8,16):
            scores = [overlap(sample(seed=i,steps=steps,eta=eta),moon()) for i in range(44,52)]
            result.append(dict(eta=eta,steps=steps,calls=2*steps,IoU=scores,mean=round(mean(scores),4)))
    return result


def burst():
    q = Queue()
    blocked=0
    for key in "ABCD":
        try:
            q.submit(key)
        except OverflowError:
            blocked+=1
    q.tick()
    q.tick()
    cancel = q.cancel("A")["state"]
    q.tick()
    released = q.active is None
    q.submit("D",time="20:00")
    while q.tick():
        pass
    return q, blocked, cancel, released


def records():
    rng = Random(44)
    clean = moon()
    eps = [rng.gauss(0,1) for _ in clean]
    z = sample()
    q, blocked, pending, free = burst()
    metadata = network(WEIGHTS)
    files = ["event.json","prompt.txt","lake.png","weights.json","layout.html.in",
             "wide.html","portrait.html","wide.png","portrait.png","tiny.py","train.py","service.py"]
    changed = sample(label="弯道")
    # Simulate a binary local replacement on the 64-element arrays only.
    inside = [2<=i%8<=5 and 2<=i//8<=5 for i in range(64)]
    merged = [b if m else a for a,b,m in zip(z,changed,inside)]
    order = ["wide","portrait","wide","wide","portrait","wide","wide"]
    return {
        "861":dict(activity=EVENT,background=dimensions("lake.png"),mark=grid(z),
                   note="底图由内置图像生成工具创作。小标记由本地网络采样。"),
        "862":dict(noise_seed=44,clean=grid(clean),same_noise=[
            dict(t=t,keep=round(alpha(t),4),flips=sum((a>0)!=(b>0) for a,b in zip(clean,mix(clean,eps,t))))
            for t in (0,8,16,24,32)]),
        "863":dict(torch=metadata["torch"],device=metadata["device"],fixed_examples=512,
                   mse_from_training_log=metadata["test_mse"],updates=4000,batch=128),
        "864":dict(example="空间缩小八倍，示范形状，未运行 VAE",rgb=512*512*3,
                   latent=64*64*4,ratio=48, actual_mark_grid=[8,8]),
        "865":dict(seed=44,eta=0,guide=1.5,trajectory=[
            dict(t=t,bright=sum(x>0 for x in v),grid=grid(v)) for t,v in trajectory()]),
        "866":dict(moon=grid(z),track=grid(changed),changed_signs=sum((x>0)!=(y>0) for x,y in zip(z,changed))),
        "867":dict(seed=44,reference=grid(clean),cases=[
            dict(guide=g,IoU=overlap(v,clean),bright=sum(x>0 for x in v))
            for g in (0,1,1.5,3,5) for v in [sample(guide=g)]]),
        "868":dict(same_seed=z==sample(),new_seed=z==sample(seed=45),
                   fixed_noise_different_label=z==changed,seed_45=grid(sample(seed=45))),
        "869":dict(note="二维框与手工深度排序练习，未运行 ControlNet",
                   estimated_moon_box=[974,256,1239,520],reserved_text_box=[60,60,800,430],
                   depth_near_to_far=["跑道","山","月"]),
        "870":dict(note="只演示二值遮罩的数组合成",mask_size=sum(inside),merged=grid(merged),
                   outside_changes=sum(x!=y and not m for x,y,m in zip(z,merged,inside)),
                   inside_changes=sum(x!=y and m for x,y,m in zip(z,merged,inside))),
        "871":dict(reference="固定居中圆盘，正值为亮，先将每次交并比保留四位小数再平均",seeds=[44,51],cases=compare()),
        "872":dict(note="假定单个半精度张量，非峰值实测",
                   bytes_by_side={str(n):4*2*(n//8)**2 for n in (512,768,1024)}),
        "873":dict(example="按版式分组，假设每批最多三张；实际服务逐步串行",
                   order=order,groups={s:order.count(s) for s in SIZES},
                   batches=sum((order.count(s)+2)//3 for s in SIZES)),
        "874":dict(limit=3,initial_orders=4,initial_rejections=blocked,retry_after_release="D",
                   final_states={k:v["state"] for k,v in q.jobs.items()}),
        "875":dict(state_at_request=pending,after_tick=q.jobs["A"],cpu_slot_free=free,
                   gpu_measurement=None),
        "876":dict(before=EVENT,after=dict(EVENT,time="20:00"),
                   old_removed="19:30" not in q.render("D","wide"),
                   title_kept=EVENT["title"] in q.render("D","wide")),
        "877":dict(actual_png_sizes={s:dimensions(s+".png") for s in SIZES},
                   portrait_art_height=1080*1024//1536,top_space=720),
        "878":dict(note="竖版纯色文字区的理论色值，仅作初筛",
                   title_contrast=contrast((255,245,216)),time_contrast=contrast((255,173,67)),
                   title_exact=all("<h1>"+EVENT["title"]+"</h1>" in q.render("B",s) for s in SIZES)),
        "879":dict(base="内置 imagegen，原图生成参数以 prompt.txt 为限，未提供随机种子",
                   mark=dict(label="圆月",seed=44,steps=8,eta=0,guide=1.5),sha256={n:digest(n) for n in files}),
        "880":dict(ready=[k for k,j in q.jobs.items() if j["state"]=="ready"],
                   cancelled=[k for k,j in q.jobs.items() if j["state"]=="cancelled"],
                   replay_matches={s:q.render("B",s)==(ROOT/(s+".html")).read_text(encoding="utf8") for s in SIZES},
                   after_change={s:"20:00" in q.render("D",s) for s in SIZES})
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("show").add_argument("lesson",choices=list(map(str,range(861,881))))
    cmd.add_parser("check")
    cmd.add_parser("replay")
    p = cmd.add_parser("sample")
    p.add_argument("--seed",type=int,default=44)
    p.add_argument("--label",choices=["圆月","弯道"],default="圆月")
    p.add_argument("--guide",type=float,default=1.5)
    p.add_argument("--steps",type=int,default=8)
    p.add_argument("--eta",type=float,default=0.)
    p.add_argument("--path",type=Path,default=WEIGHTS)
    p = cmd.add_parser("poster")
    p.add_argument("out",type=Path)
    p.add_argument("--time",default=EVENT["time"])
    p.add_argument("--seed",type=int,default=44)
    args = vars(parser.parse_args())
    action = args.pop("action")
    if action == "sample":
        for t,z in trajectory(**args):
            print("t =",t,*grid(z),sep="\n")
    elif action == "poster":
        q = Queue()
        out = args.pop("out")
        q.submit("preview", **args)
        while q.tick():
            pass
        out.mkdir(parents=True,exist_ok=False)
        for s in SIZES:
            (out/f"{s}.html").write_text(q.render("preview",s,True),encoding="utf8")
        print(out)
    elif action == "replay":
        print(json.dumps(records(),indent=2,ensure_ascii=False))
    else:
        known = json.loads((ROOT/"results.json").read_text(encoding="utf8"))
        if action == "show":
            print(json.dumps(known[args["lesson"]],ensure_ascii=False,indent=2))
        else:
            new = records()
            diff = [n for n in sorted(set(known).union(new)) if known.get(n)!=new.get(n)]
            if diff:
                raise SystemExit(f"Differences in lessons {diff}")
            print("20 records match. Training log and screenshots were read, not regenerated.")


if __name__ == "__main__":
    main()
