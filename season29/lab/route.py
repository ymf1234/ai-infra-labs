#!/usr/bin/env python3
"""球馆咨询分流器。show 命令只依赖 Python 标准库。"""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLEAN = r"[\s?？!！,，.。]+"
ATOL, RTOL = 1e-6, 1e-5


def read(path):
    return Path(path).read_text(encoding="utf8")


def load(name):
    return json.loads(read(ROOT / name))


def save(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean(text):
    return re.sub(CLEAN, "", text)


def config(data):
    chars = sorted(set("".join(clean(q) for q, _ in data["train"])))
    return {"version": 1, "labels": data["labels"], "chars": ["<pad>", "<unk>"] + chars,
            "clean": CLEAN, "width": 12, "pad": 0, "unk": 1}


def encode(text, cfg, width=None):
    n = cfg["width"] if width is None else width
    if n < 1:
        raise ValueError("长度必须为正数。")
    table = {c: i for i, c in enumerate(cfg["chars"])}
    ids = [table.get(c, cfg["unk"]) for c in clean(text)[:n]]
    return ids + [cfg["pad"]] * (n - len(ids))


def session(model, threads=1, optimize=True, dump=None, profile=None):
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = threads
    opts.inter_op_num_threads = 1
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opts.graph_optimization_level = (ort.GraphOptimizationLevel.ORT_ENABLE_ALL if optimize
                                     else ort.GraphOptimizationLevel.ORT_DISABLE_ALL)
    if dump:
        opts.optimized_model_filepath = str(dump)
    if profile:
        opts.enable_profiling = True
        opts.profile_file_prefix = str(profile)
    return ort.InferenceSession(model if isinstance(model, bytes) else str(model), opts, providers=["CPUExecutionProvider"])


def score(sess, ids):
    import numpy as np
    return sess.run(["logits"], {"ids": np.asarray(ids, dtype=np.int64)})[0]


def inspect_session(sess):
    def fields(v):
        return dict(name=v.name, dtype=v.type, shape=v.shape)
    return {"providers": sess.get_providers(), "input": fields(sess.get_inputs()[0]),
            "output": fields(sess.get_outputs()[0])}


def check_files(folder):
    manifest = json.loads(read(folder / "manifest.json"))
    required = {"route.onnx", "vocab.json", "golden.json", "route.py", "requirements.txt"}
    if set(manifest["sha256"]) != required:
        raise ValueError("文件清单缺项或混入了其他文件。")
    for name, digest in manifest["sha256"].items():
        if sha(folder / name) != digest:
            raise ValueError(f"交付文件和清单不一致：{name}")
    if sha(Path(__file__)) != manifest["sha256"]["route.py"]:
        raise ValueError("当前运行的预处理代码与交付包版本不一致。")
    cfg = json.loads(read(folder / "vocab.json"))
    if cfg["version"] != 1 or cfg["clean"] != CLEAN:
        raise ValueError("清洗规则不一致")
    return cfg


def validate(folder):
    import importlib.util
    import platform
    import numpy as np
    import onnxruntime as ort
    cfg = check_files(folder)
    rows = json.loads(read(folder / "golden.json"))
    observed = [encode(row["text"], cfg) for row in rows]
    if observed != [row["ids"] for row in rows]:
        raise ValueError("原句预处理和参考编号不符")
    if len(rows) != 8:
        raise ValueError("需要八条留出样本")
    expected = np.asarray([r["logits"] for r in rows], dtype=np.float32)
    sess = session(folder / "route.onnx")
    y = score(sess, observed)
    if y.dtype != np.float32 or y.shape != (8, 4) or expected.shape != y.shape:
        raise ValueError("分数形状或类型不符")
    if not np.isfinite(y).all() or not np.isfinite(expected).all():
        raise ValueError("出现非有限分数")
    if not np.allclose(y, expected, rtol=RTOL, atol=ATOL):
        raise ValueError("分数超出容差")
    labels = np.asarray([r["prediction"] for r in rows])
    if not np.array_equal(expected.argmax(1), labels) or not np.array_equal(y.argmax(1), labels):
        raise ValueError("类别没有完整复现")
    return dict(python=platform.python_version(), numpy=np.__version__, ort=ort.__version__,
                torch_available=importlib.util.find_spec("torch") is not None,
                onnx_available=importlib.util.find_spec("onnx") is not None, **inspect_session(sess),
                ids_match=len(rows), scores_match=y.size, max_abs=float(np.abs(y - expected).max()),
                predictions_match=len(rows), labeled_correct=int(np.sum(labels == [r["label"] for r in rows])))


def predict(folder, queries):
    cfg = check_files(folder)
    sess = session(folder / "route.onnx")
    rows = []
    for query in queries:
        ids = encode(query, cfg)
        if max(ids) <= 1:
            rows.append({"text": query, "route": "转人工", "reason": "没有已知字"})
            continue
        y = score(sess, [ids])[0]
        rows.append({"text": query, "ids": ids, "logits": y.tolist(), "index": int(y.argmax()),
                     "route": cfg["labels"][int(y.argmax())]})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="cmd", required=True)
    show = actions.add_parser("show", help="查看某一课的实验记录")
    show.add_argument("number", type=int, choices=range(561, 581))
    show.add_argument("--input", type=Path, default=ROOT / "results.json")
    for name in ("encode", "predict", "check"):
        task = actions.add_parser(name)
        task.add_argument("--dir", type=Path, default=ROOT)
        if name != "check":
            task.add_argument("queries", nargs="+")
    args = parser.parse_args()
    if args.cmd == "show":
        result = json.loads(read(args.input))[str(args.number)]
    elif args.cmd == "encode":
        cfg = check_files(args.dir)
        result = [dict(text=q, clean=clean(q), ids=encode(q, cfg)) for q in args.queries]
    elif args.cmd == "check":
        result = validate(args.dir)
    else:
        result = predict(args.dir, args.queries)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
