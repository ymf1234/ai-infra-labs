"""读取固定快照的七项清单，以及权重格式的公开元数据。"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import struct

ROOT=Path(__file__).resolve().parent
SNAP=json.loads((ROOT/'snapshot.json').read_text(encoding='utf-8'))
PROBE_SHA='37e99a7b58939291dbb34e51287397bb7a2187653fd6833fe40b56b6ca47edf7'

def check_file(path, spec):
    if path.stat().st_size != spec['size']:
        raise ValueError(f"{path.name} 字节数不匹配")
    with path.open('rb') as f:
        if 'sha256' in spec:
            actual=hashlib.file_digest(f,'sha256').hexdigest()
            expected=spec['sha256']
        else:
            # 小文件与 Hugging Face API 中 Git blob 标识比对。大文件另查 LFS SHA256。
            h=hashlib.sha1(f"blob {spec['size']}\0".encode())
            h.update(f.read())
            actual=h.hexdigest()
            expected=spec['git_blob']
    if expected!=actual:
        raise ValueError(f"{path.name} 内容不一致")
    return actual

def probe(path):
    with path.open('rb') as f:
        data=f.read(65536)
    if hashlib.sha256(data).hexdigest()!=PROBE_SHA:
        raise ValueError("文件开头和固定快照样本不一致")
    head=8+struct.unpack('<Q',data[:8])[0]
    tensors=json.loads(data[8:head])
    tensors.pop('__metadata__')
    end=0
    for t in sorted(tensors.values(), key=lambda v:v['data_offsets']):
        a,b=t['data_offsets']
        if t['dtype']!='BF16' or end!=a or b-a!=2*math.prod(t['shape']):
            raise ValueError('目录尺寸、类型或顺序不符')
        end=b
    if end+head!=SNAP['files']['model.safetensors']['size']:
        raise ValueError("数据区终点不符")
    return dict(probe_bytes=len(data),probe_sha256=PROBE_SHA,header=head,body=end,
                count=len(tensors), dtype="BF16", shared_head="lm_head.weight" not in tensors,
                q=tensors['model.layers.0.self_attn.q_proj.weight'],
                k=tensors['model.layers.0.self_attn.k_proj.weight'],
                embed=tensors['model.embed_tokens.weight'])

def check(folder):
    if {p.name for p in folder.iterdir()}!=set(SNAP['files']):
        raise ValueError('运行目录应只包含快照清单内的七个文件')
    result={k:check_file(folder/k,s) for k,s in SNAP['files'].items()}
    return dict(verified=result, tensors=probe(folder/'model.safetensors'))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['check','probe','urls'])
    p.add_argument('path',type=Path,nargs='?')
    a=p.parse_args()
    if a.mode=='urls':
        for name in SNAP['files']:
            print(f"https://huggingface.co/{SNAP['repo']}/resolve/{SNAP['revision']}/{name}")
    elif not a.path:
        p.error("请提供目录或样本路径")
    else:
        print(json.dumps((check if a.mode=='check' else probe)(a.path),indent=2))
