"""复现实验。模型和样本输出到 --out 新目录，保留随课原件。"""
import argparse
from collections import Counter
import copy
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

import numpy as np
import onnx
from onnx import helper, TensorProto, numpy_helper
import onnxruntime as ort
import torch
from torch import nn

import route as rt


class CounterNet(nn.Module):
    def __init__(self, size):
        super().__init__()
        self.table = nn.Embedding(size, 8, padding_idx=0)
        self.head = nn.Linear(8, 4)
        self.heaviside = False

    def stages(self, ids):
        emb = self.table(ids)
        if self.heaviside:
            active = torch.heaviside(ids.float(), torch.zeros((), dtype=torch.float32))
        else:
            active = (ids != 0).float()
        mask = active.unsqueeze(-1)
        pooled = (emb * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
        logits = self.head(pooled)
        return emb, pooled, logits

    def forward(self, ids):
        return self.stages(ids)[-1]


def batches(rows, cfg, width=12):
    return torch.tensor([rt.encode(text, cfg, width) for text, _ in rows], dtype=torch.long)


def difference(observed, reference):
    return float(np.max(np.abs(observed - reference)))


def fit(out, data, cfg, report):
    torch.set_num_threads(1)
    torch.manual_seed(29)
    model = CounterNet(len(cfg["chars"]))
    train, test = data["train"], data["test"]
    report["561"] = dict(labels=data["labels"], train=len(train), test=len(test),
                         training_counts=dict(Counter(i for _, i in train)), test_questions=test)
    x = batches(train, cfg)
    y = torch.tensor([label for q, label in train])
    optimizer = torch.optim.Adam(model.parameters(), lr=0.05)
    trace = []
    for step in range(81):
        logits = model(x)
        loss = nn.functional.cross_entropy(logits, y)
        if step in (0, 1, 10, 40, 80):
            trace.append(dict(step=step, loss=float(loss.detach()), correct=int((logits.argmax(1) == y).sum())))
        if step == 80:
            break
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    model.eval()
    report["562"] = dict(torch=torch.__version__, seed=29, width=8, epochs=80, lr=0.05,
                         params=sum(p.numel() for p in model.parameters()), trace=trace)
    rt.save(out / "vocab.json", cfg)
    ids = batches(test, cfg)
    report["563"] = dict(size=len(cfg["chars"]), pad=0, unk=1, width=12,
                         first=ids[0].tolist(), second=ids[1].tolist(), unknown=["打", "烊", "我", "的"])
    with torch.no_grad():
        reference = model(ids)
        rows = [dict(text=q, label=k, ids=ids[i].tolist(), logits=reference[i].tolist(),
                     prediction=int(reference[i].argmax())) for i, (q, k) in enumerate(test)]
        rt.save(out / "golden.json", rows)
        report["564"] = dict(rows=rows, correct=sum(r["prediction"] == r["label"] for r in rows))
        reports = []
        for count in (1, 2, 3, 8):
            changed = torch.cat([model(part) for part in ids.split(count)])
            reports.append(dict(batch=count, chunks=[len(part) for part in ids.split(count)],
                                max_abs=float((changed - reference).abs().max()),
                                same_class=int((changed.argmax(1) == reference.argmax(1)).sum())))
        report["565"] = reports
    return model, ids, reference.numpy()


def export(model, ids, where, dynamic=False):
    axes = {"ids": {0: "batch", 1: "length"}, "logits": {0: "batch"}} if dynamic else None
    torch.onnx.export(model, ids[:2], str(where), input_names=["ids"], output_names=["logits"],
                      dynamic_axes=axes, opset_version=17, do_constant_folding=True)
    graph = onnx.load(str(where))
    onnx.checker.check_model(graph)
    return graph


def export_tests(out, data, cfg, report, model, ids, tmp):
    static = out / "route-static.onnx"
    graph = export(model, ids, static)
    base = rt.session(static)
    report["566"] = dict(onnx=onnx.__version__, opset=graph.opset_import[0].version,
                         file=static.name, size=static.stat().st_size, check=True,
                         **rt.inspect_session(base))
    report["567"] = {"nodes": [dict(op=n.op_type, inputs=list(n.input), outputs=list(n.output))
                                for n in graph.graph.node],
                     "initializers": {item.name: list(item.dims) for item in graph.graph.initializer}}
    correct = rt.score(base, ids[:2].numpy())
    try:
        rt.score(base, ids[:3].numpy())
    except Exception as exc:
        if "dimension" not in str(exc).lower():
            raise
        report["568"] = dict(expected=[2, 12], accepted=list(correct.shape), rejected=[3, 12],
                             error=type(exc).__name__, message=str(exc))
    else:
        raise RuntimeError("静态图竟然接受了错误批量")
    dynamic = out / "route.onnx"
    dyn = export(model, ids, dynamic, dynamic=True)
    sess = rt.session(dynamic)
    samples = []
    with torch.no_grad():
        for n, width in [(1, 5), (3, 12), (4, 18)]:
            test = batches(data["test"][:n], cfg, width)
            y = rt.score(sess, test.numpy())
            samples.append(dict(input=[n, width], output=list(y.shape), predictions=y.argmax(1).tolist(),
                                max_abs=difference(y, model(test).numpy())))
    report["569"] = dict(file=dynamic.name, bytes=dynamic.stat().st_size,
                         cases=samples, **rt.inspect_session(sess))
    model.heaviside = True
    with torch.no_grad():
        before = model(ids)
    try:
        export(model, ids, tmp / "heaviside.onnx")
    except Exception as exc:
        if "heaviside" not in str(exc):
            raise
        report["570"] = dict(original="torch.heaviside", opset=17, error=type(exc).__name__,
                             message=str(exc), rewrite="(ids != 0).float()")
    else:
        raise RuntimeError("当前导出器已支持 heaviside，请核对依赖版本。")
    finally:
        model.heaviside = False
    with torch.no_grad():
        report["570"]["rewrite_max_abs"] = float((before - model(ids)).abs().max())
    return dyn, sess


def intermediates(graph, ids, broken):
    probe = copy.deepcopy(graph)
    if broken:
        init = next(x for x in probe.graph.initializer if x.name == "table.weight")
        matrix = numpy_helper.to_array(init).copy()
        matrix[36, 0] += 0.5
        init.CopyFrom(numpy_helper.from_array(matrix, init.name))
    names = []
    for op, shape in [("Gather", ["batch", "length", 8]), ("Div", ["batch", 8])]:
        name = next(n.output[0] for n in probe.graph.node if n.op_type == op)
        names.append(name)
        probe.graph.output.append(helper.make_tensor_value_info(name, TensorProto.FLOAT, shape))
    onnx.checker.check_model(probe)
    sess = rt.session(probe.SerializeToString(), optimize=False)
    return sess.run(names + ["logits"], {"ids": ids})


def diagnose(data, cfg, model, ids, ref, graph, sess, report):
    report["571"] = dict(ort=ort.__version__, file="route.onnx", **rt.inspect_session(sess))
    x = ids.numpy()
    y = rt.score(sess, x)
    delta = np.abs(ref - y)
    ij = np.unravel_index(np.argmax(delta), delta.shape)
    rows = [dict(text=text, pytorch=ref[i].tolist(), ort=y[i].tolist(), max_abs=float(delta[i].max()),
                 class_pt=int(ref[i].argmax()), class_ort=int(y[i].argmax()))
            for i, (text, _) in enumerate(data["test"])]
    report["572"] = dict(rows=rows, max_abs=float(delta.max()), max_index=list(map(int, ij)),
                         exact_scores=int(np.sum(y == ref)), same_class=int(np.sum(y.argmax(1) == ref.argmax(1))))
    altered = y.copy()
    altered[0, 0] += 0.01
    checks = []
    for name, z, a, r in [("exact", y, 0, 0), ("absolute_only", y, rt.ATOL, 0),
                          ("combined", y, rt.ATOL, rt.RTOL), ("injected", altered, rt.ATOL, rt.RTOL)]:
        mask = np.isclose(z, ref, atol=a, rtol=r)
        checks.append(dict(case=name, atol=a, rtol=r, count=int(mask.sum()), all=bool(mask.all()),
                           classes=int(np.sum(z.argmax(1) == ref.argmax(1))), max_abs=difference(z, ref)))
    report["573"] = dict(checks=checks, injected_index=[0, 0], injected_delta=0.01)
    good = intermediates(graph, x, False)
    bad = intermediates(graph, x, True)
    with torch.no_grad():
        pt = [t.numpy() for t in model.stages(ids)]
    layers = []
    for label, baseline, ok, injected in zip(["Gather", "Div", "Gemm"], pt, good, bad):
        layers.append(dict(name=label, shape=list(ok.shape), good_vs_pt=difference(ok, baseline),
                           broken_vs_good=difference(injected, ok),
                           broken_vs_pt=difference(injected, baseline),
                           changed_rows=np.where(np.any(injected != ok, axis=tuple(range(1, ok.ndim))))[0].tolist()))
    report["574"] = dict(injected="table.weight[36, 0] += 0.5", token=cfg["chars"][36], layers=layers,
                         first_mismatch=next(r["name"] for r in layers if r["broken_vs_good"]))
    drift = copy.deepcopy(cfg)
    chars = drift["chars"]
    i, j = chars.index("水"), chars.index("票")
    chars[i], chars[j] = chars[j], chars[i]
    wrong = batches(data["test"], drift).numpy()
    bad_logits = rt.score(sess, wrong)
    report["575"] = dict(swap={"水": [i, j], "票": [j, i]}, changed_ids=np.where(np.any(x != wrong, axis=1))[0].tolist(),
                         changed_predictions=np.flatnonzero(y.argmax(1) != bad_logits.argmax(1)).tolist(),
                         text=data["test"][-1][0], before=x[-1].tolist(), after=wrong[-1].tolist(),
                         logits_before=y[-1].tolist(), logits_after=bad_logits[-1].tolist(),
                         labels_before=y.argmax(1).tolist(), labels_after=bad_logits.argmax(1).tolist(),
                         restored_equal=bool(np.array_equal(y, rt.score(sess, x))))


def timings(sess, x, target):
    feed = {"ids": x}
    for _ in range(20):
        y = sess.run(["logits"], feed)[0]
    np.testing.assert_allclose(y, target, atol=rt.ATOL, rtol=rt.RTOL)
    values = []
    for _ in range(200):
        start = time.perf_counter_ns()
        y = sess.run(["logits"], feed)[0]
        values.append(time.perf_counter_ns() - start)
    med = statistics.median(values) / 1000
    return dict(batch=len(x), median_us=round(med, 4), p95_us=sorted(values)[189] / 1000,
                per_item_us=round(med / len(x), 4), max_abs=difference(y, target), ns=values)


def profile(out, ids, reference, graph, report, tmp):
    x = ids.numpy()
    path = out / "route.onnx"
    modes = []
    for flag in (False, True):
        target = tmp / ("opt.onnx" if flag else "no-opt.onnx")
        sess = rt.session(path, optimize=flag, dump=target)
        nodes = [n.op_type for n in onnx.load(str(target)).graph.node]
        modes.append(dict(optimization="ALL" if flag else "DISABLE_ALL", count=len(nodes), nodes=nodes,
                          **timings(sess, x, reference)))
    report["576"] = dict(source_nodes=len(graph.graph.node), threads=1, warmup=20, runs=200, modes=modes)
    session = rt.session(path, profile=tmp / "profile")
    for _ in range(3):
        rt.score(session, x)
    records = json.loads(rt.read(session.end_profiling()))
    kernels = []
    for item in records:
        args = item.get("args", {})
        if item.get("cat") == "Node" and item.get("name", "").endswith("_kernel_time"):
            kernels.append(dict(op=args["op_name"], provider=args.get("provider", "unknown"),
                                us=item.get("dur"), node=args.get("node_index")))
    if not kernels or any(e["provider"] != "CPUExecutionProvider" for e in kernels):
        raise RuntimeError("缺少可核验的 CPU 节点执行记录")
    report["577"] = dict(runs=3, events=len(records), kernels=kernels,
                         providers=dict(Counter(e["provider"] for e in kernels)),
                         counts=dict(Counter(e["op"] for e in kernels)))
    trials = []
    for threads in (1, 2, 4):
        sess = rt.session(path, threads=threads)
        for batch in (1, 8, 32):
            rows = np.arange(batch) % len(x)
            trials.append(dict(threads=threads, **timings(sess, x[rows], reference[rows])))
    report["578"] = dict(mode="ORT_SEQUENTIAL", inter_op=1, warmup=20, runs=200, trials=trials)


def package(out, report, runtime, tmp):
    import shutil
    files = ["route.py", "requirements.txt", "vocab.json", "golden.json", "route.onnx"]
    for name in ("route.py", "requirements.txt"):
        shutil.copyfile(rt.ROOT / name, out / name)
    manifest = {f: rt.sha(out / f) for f in files}
    rt.save(out / "manifest.json", {"sha256": manifest})
    clean = tmp / "runtime"
    clean.mkdir()
    for name in files + ["manifest.json"]:
        shutil.copyfile(out / name, clean / name)
    def invoke():
        return subprocess.run([runtime, "-I", "-B", "route.py", "check"], cwd=clean,
                              text=True, capture_output=True, timeout=120)
    good = invoke()
    if good.returncode:
        raise RuntimeError(good.stderr[-700:])
    report["579"] = json.loads(good.stdout)
    name = clean / "vocab.json"
    cfg = json.loads(rt.read(name))
    cfg["chars"][52], cfg["chars"][58] = cfg["chars"][58], cfg["chars"][52]
    rt.save(name, cfg)
    blocked = invoke()
    if not blocked.returncode or "vocab.json" not in blocked.stderr:
        raise RuntimeError("没有识别到错配词表")
    shutil.copyfile(out / "vocab.json", name)
    repaired = invoke()
    if repaired.returncode or json.loads(repaired.stdout) != report["579"]:
        raise RuntimeError("恢复后未通过验收")
    clean_ok = not report["579"]["torch_available"] and not report["579"]["onnx_available"]
    report["580"] = dict(files=sorted(p.name for p in clean.iterdir()), hashed=len(manifest),
                          clean_runtime=clean_ok, mismatch_blocked=True, repaired=True,
                          question="工作日几点开门？", first_route=rt.predict(out, ["工作日几点开门？"])[0]["route"],
                          unknown_route=rt.predict(out, ["🪁"])[0]["route"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("run29"))
    parser.add_argument("--runtime", type=Path, help="干净推理环境的 Python，可省略，省略时记录当前环境真实状态")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    runtime = str(args.runtime.absolute()) if args.runtime else sys.executable
    data = rt.load("data.json")
    cfg = rt.config(data)
    report = {}
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        tmp = Path(scratch)
        model, ids, reference = fit(out, data, cfg, report)
        graph, sess = export_tests(out, data, cfg, report, model, ids, tmp)
        diagnose(data, cfg, model, ids, reference, graph, sess, report)
        profile(out, ids, reference, graph, report, tmp)
        package(out, report, runtime, tmp)
    if set(report) != set(map(str, range(561, 581))):
        raise RuntimeError("课程记录不完整")
    rt.save(out / "results.json", dict(sorted(report.items())))
    print("20 课实验已保存。", report["580"])


if __name__ == "__main__":
    main()
