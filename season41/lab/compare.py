"""Compare a fresh experiment with the shipped run and check a factual error."""
from pathlib import Path
import argparse
import platform

from data41 import read, save
from inference import digest, generate, load, forward
from checks import verify

ROOT = Path(__file__).resolve().parent


def report(folder):
    verify(ROOT)
    verify(folder)
    files = ["corpus.json","index.json","batches.json","config.json","tokenizer.json",
             "checksums.json","weights.f32"]+[p.name for p in sorted(ROOT.glob("*.u16"))]
    equal = {name:digest(ROOT/name)==digest(folder/name) for name in files}
    a,b = (read(d/"traces.json") for d in (ROOT,folder))
    times = {k:v.pop("seconds") for k,v in b.items()}
    for run in a.values():
        del run["seconds"]
    left,right = (read(d/"results.json") for d in (ROOT,folder))
    for data in (left,right):
        del data["818"]["seconds"]
    tok,cfg,w = load(folder)
    probe = generate(tok,cfg,w,"青港")
    logits = forward(probe["input"],cfg,w)
    top = sorted(enumerate(logits),key=lambda item:-item[1])[:2]
    prompt = "青港10点开船，请走"
    ref = next(row["text"] for row in read(folder/"corpus.json") if row["id"]=="cnA10")
    generated = generate(tok,cfg,w,prompt)
    return dict(same_files=equal, same_trace_except_time=(a==b),
                same_results_except_time=(left==right), rerun_seconds=times,
                comparison_python=platform.python_version(), prompt=probe, first_top2=top,
                gate_example=dict(prefix=prompt,reference=ref,actual=generated["text"],
                                  exact_match=ref==generated["text"]))


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("report",type=Path)
    opts = p.parse_args()
    if opts.report.exists():
        p.error("choose an unused report path")
    save(opts.report,report(opts.folder))
    print(opts.report.name)
