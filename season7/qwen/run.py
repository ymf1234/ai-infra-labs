"""用固定版本的 Qwen 在 CPU 上比较完整前缀重算和逐词 KV 缓存。"""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer, DynamicCache

REPO = "Qwen/Qwen2.5-0.5B-Instruct"
REV = "7ae557604adf67be50417f59c2c2f167def9a775"
DIGESTS = {
    "config.json": "18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45",
    "generation_config.json": "e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6",
    "model.safetensors": "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe",
    "tokenizer.json": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "tokenizer_config.json": "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583",
}
MESSAGES = [
    {"role": "system", "content": "你是球馆播报员，只输出播报词。"},
    {"role": "user", "content": "请用一句话通知大家，球馆今天下午三点开放，请带好球拍和水杯。"},
]
STEPS = 8


def load(local):
    if local:
        for name, expected in DIGESTS.items():
            with (local / name).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                    raise ValueError(f"{name} 与本次复测文件不一致，请核对修订。")
    opts = dict(local_files_only=True) if local else dict(revision=REV)
    source = local or REPO
    tokenizer = AutoTokenizer.from_pretrained(source, trust_remote_code=False, **opts)
    model = AutoModelForCausalLM.from_pretrained(
        source, use_safetensors=True, trust_remote_code=False, torch_dtype=torch.float32,
        attn_implementation="eager", **opts
    ).to("cpu").eval()
    return tokenizer, model


def forward(model, prefix, cache):
    # prefix 是本条路径从开头至当前的所有 ID。只把尚未处理的后缀交给模型。
    start = 0 if cache is None else cache.get_seq_length()
    ids = prefix[:, start:]
    positions = torch.arange(start, prefix.shape[1])
    mask = torch.ones_like(prefix)
    before = perf_counter_ns()
    out = model(input_ids=ids, attention_mask=mask, cache_position=positions,
                use_cache=cache is not None, past_key_values=cache,
                num_logits_to_keep=1, return_dict=True)
    elapsed = (perf_counter_ns() - before) / 1e6
    assert out.past_key_values is cache
    logits = out.logits[0, -1]
    assert torch.isfinite(logits).all()
    return logits, ids.shape[1], elapsed


def inspect_cache(model, cache, length):
    cfg = model.config
    dim = cfg.hidden_size // cfg.num_attention_heads
    shape = [1, cfg.num_key_value_heads, length, dim]
    assert len(cache) == cfg.num_hidden_layers
    total = 0
    for k, v in cache:
        for block in (k, v):
            assert list(block.shape) == shape and block.dtype == torch.float32
            total += block.numel() * block.element_size()
    per_token = 2 * cfg.num_hidden_layers * cfg.num_key_value_heads * dim * 4
    assert total == per_token * length
    return total, shape


@torch.inference_mode()
def compare(tokenizer, model):
    prompt = tokenizer.apply_chat_template(
        MESSAGES, add_generation_prompt=True, return_tensors="pt")
    n = prompt.shape[1]
    # 各自预热一次完整提示和一次追加。正式实验重新创建缓存。
    for warm in (None, DynamicCache()):
        scores, _, _ = forward(model, prompt, warm)
        extra = scores.argmax().reshape(1, 1)
        forward(model, torch.cat([prompt, extra], dim=1), warm)
    del warm, scores, extra

    prefixes = {"full": prompt.clone(), "cached": prompt.clone()}
    cache = DynamicCache()
    rows, elapsed = [], {"full": 0.0, "cached": 0.0}
    for i in range(STEPS):
        assert torch.equal(prefixes["full"], prefixes["cached"])
        row = {"step": i+1}
        vectors = {}
        order = ("full", "cached") if i % 2 == 0 else ("cached", "full")
        for mode in order:
            active = cache if mode == "cached" else None
            logits, size, ms = forward(model, prefixes[mode], active)
            token = logits.argmax().reshape(1, 1)
            prefixes[mode] = torch.cat([prefixes[mode], token], dim=1)
            vectors[mode] = logits
            elapsed[mode] += ms
            row[mode] = dict(input_tokens=size, next_id=token.item(), forward_ms=round(ms,3))
        assert row["full"]["input_tokens"] == n+i
        assert row["cached"]["input_tokens"] == (n if i == 0 else 1)
        diff = (vectors["full"] - vectors["cached"]).abs().max().item()
        row["max_abs_logit_diff"] = diff
        row["cache_bytes"], row["key_shape"] = inspect_cache(model,cache,n+i)
        rows.append(row)
        if row["full"]["next_id"] != row["cached"]["next_id"]:
            raise RuntimeError(f"第 {i+1} 步贪心结果不同，停止比较不同前缀。")
        print(i+1, row["full"]["next_id"], row["cached"]["next_id"], diff, flush=True)
        if row["full"]["next_id"] == tokenizer.eos_token_id:
            break

    assert torch.equal(prefixes["full"], prefixes["cached"])
    generated = prefixes["cached"][0,n:].tolist()
    count = len(rows)
    total = {m:sum(r[m]["input_tokens"] for r in rows) for m in elapsed}
    assert total["full"] == n*count + count*(count-1)//2
    assert total["cached"] == n + count-1 == cache.get_seq_length()
    cfg = model.config
    return dict(model=REPO, revision=REV, torch=str(torch.__version__),
                transformers=transformers.__version__, device="cpu", dtype="float32",
                threads=torch.get_num_threads(), attention="eager", cache="DynamicCache",
                layers=cfg.num_hidden_layers, query_heads=cfg.num_attention_heads,
                kv_heads=cfg.num_key_value_heads, head_dim=cfg.hidden_size//cfg.num_attention_heads,
                kv_bytes_per_position=rows[0]["cache_bytes"]//n,
                messages=MESSAGES, prompt_tokens=n, max_new_tokens=STEPS,
                generated_ids=generated, generated_text=tokenizer.decode(generated,skip_special_tokens=True),
                matched_steps=count, input_tokens=total,
                max_abs_logit_diff=max(r["max_abs_logit_diff"] for r in rows),
                forward_ms={k:round(v,3) for k,v in elapsed.items()}, steps=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local",type=Path,help="已准备好的同一修订模型目录")
    parser.add_argument("--out",type=Path,help="本次测量的 JSON 输出文件")
    parser.add_argument("--threads",type=int,choices=(2,3),default=3)
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    report = compare(*load(args.local))
    print(report["generated_text"],report["input_tokens"],report["forward_ms"])
    if args.out:
        args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                            encoding="utf-8")


if __name__ == "__main__":
    main()
