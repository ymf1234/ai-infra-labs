"""Run the six fixed lesson-120 checks on the CPU using a pinned instruction model."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

REPO = "Qwen/Qwen2.5-0.5B-Instruct"
REV = "7ae557604adf67be50417f59c2c2f167def9a775"
CASES = [("订场", "场地"), ("空场查询", "场地"), ("退款申请", "退费"),
         ("退费用", "退费"), ("球拍丢了", "失物"), ("找水杯", "失物")]
SYSTEM = ("你是球馆客服分流员。按用户意图分类。只输出一个标签，选项为场地、退费、失物。"
          "预订场地、查询空场属于场地。申请退款、退回费用属于退费。"
          "丢了球拍、寻找水杯属于失物。不要解释。")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--local", type=Path, help="已下载的同一版本模型目录")
    p.add_argument("--out", type=Path, help="保存本轮 JSON 结果")
    p.add_argument("--threads", type=int, default=3)
    args = p.parse_args()
    torch.set_num_threads(args.threads)
    source = args.local or REPO
    opts = dict(local_files_only=True) if args.local else dict(revision=REV)
    tokenizer = AutoTokenizer.from_pretrained(source, trust_remote_code=False, **opts)
    model = AutoModelForCausalLM.from_pretrained(
        source, use_safetensors=True, trust_remote_code=False, torch_dtype=torch.float32, **opts
    ).to("cpu").eval()
    rows = []
    for query, expected in CASES:
        inputs = tokenizer.apply_chat_template(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": query}],
            add_generation_prompt=True, return_tensors="pt", return_dict=True)
        t = perf_counter()
        with torch.inference_mode():
            seq = model.generate(**inputs, max_new_tokens=6, do_sample=False,
                                 temperature=None, top_p=None, top_k=None)
        ms = round(1000 * (perf_counter() - t), 1)
        new = seq[0, inputs["input_ids"].shape[1]:]
        raw = tokenizer.decode(new, skip_special_tokens=True)
        rows.append(dict(query=query, expected=expected, raw=raw, correct=raw.strip() == expected,
                         generated_tokens=len(new), generation_ms=ms))
        print(query, repr(raw), ms, flush=True)
    report = dict(model=REPO, revision=REV, local_input=bool(args.local),
                  torch=str(torch.__version__), transformers=transformers.__version__,
                  device="cpu", dtype="float32", threads=args.threads, max_new_tokens=6,
                  correct=sum(r["correct"] for r in rows), total=len(rows), cases=rows)
    print(report["correct"], "/", len(rows))
    if args.out:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
