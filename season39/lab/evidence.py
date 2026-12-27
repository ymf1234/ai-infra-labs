"""复核英伟达发布的表格和上游分词器。只读，不联网或执行外部代码。"""
import hashlib
import json
from pathlib import Path
import sys
from snapshot import SNAP, check_file, ROOT
from parcel import tasks

SOURCE="https://raw.githubusercontent.com/NVIDIA/TensorRT-LLM/v1.2.0/docs/source/developer-guide/perf-overview.md"
SOURCE_SHA="5b8e8f3014266791ca8facc17019d4eedc21879254ce9781db32428053e1919a"

def official(file):
    if hashlib.sha256(file.read_bytes()).hexdigest()!=SOURCE_SHA:
        raise ValueError("文档内容已变化，请核对版本，禁止混用不同表")
    source=file.read_text(encoding="utf-8")
    section=source.split('# GPT-OSS 20B\n',1)[1].split('unit:',1)[0]
    rows=[list(map(str.strip,s.strip('|').split('|'))) for s in section.splitlines() if s.startswith('|')]
    col=rows[0].index('H100<br/>TP1 (FP8)')
    tps={r[0]:int(r[col].replace(',','')) for r in rows[2:] if r[col] and r[0] in ('1024/1024','8192/1024')}
    sizes={}
    for line in source.split('| Input Length | Output Length | Number of Requests |')[1].split('\n\n')[0].splitlines():
        if line.startswith('| ') and line[2].isdigit():
            i,o,r=map(int,line.strip('|').split('|'))
            if f"{i}/{o}" in tps:
                sizes[f"{i}/{o}"]=r
    if 'H100 SXM 80GB' not in source or len(tps)!=2 or sizes.keys()!=tps.keys():
        raise ValueError("缺少可比较的条件")
    return dict(source=SOURCE,sha256=SOURCE_SHA,scope="NVIDIA 公开离线表，非本站实测",
                model="GPT-OSS 20B",gpu="H100 SXM 80GB",precision_label="FP8",tp=1,
                backend="pytorch",output_tokens_per_second_per_gpu=tps,request_counts=sizes,
                observed_iteration_batch=None,measurement_build=None)

def decoder(folder):
    for k,spec in SNAP['files'].items():
        if k!='model.safetensors':
            check_file(folder/k,spec)
    info=json.loads((folder/'tokenizer.json').read_text(encoding='utf-8'))
    # GPT 风格字节编码的逆表。只做反解，不能证明正向切分唯一。
    visible=[*range(33,127),*range(161,173),*range(174,256)]
    hidden=[i for i in range(256) if i not in visible]
    byte={chr(x):x for x in visible}
    byte.update({chr(256+j):x for j,x in enumerate(hidden)})
    lookup={i:bytes(byte[c] for c in s) for s,i in info['model']['vocab'].items()}
    lookup.update({t['id']:t['content'].encode() for t in info['added_tokens']})
    return lambda ids:b''.join(lookup[i] for i in ids).decode('utf-8')

def check_prompts(folder):
    decode=decoder(folder)
    sample=json.loads((ROOT/'cpu-sample.json').read_text(encoding='utf-8'))
    count=0
    for q in ['q8_0','q4_k_m']:
        for row,t in zip(sample[q]['rows'],tasks(),strict=True):
            ids=row['output']
            if (row['id']!=t['id'] or decode(row['input'])!=t['prompt'] or ids[-1]!=151645
                    or decode(ids[:-1])!=row['text']):
                raise ValueError(row['id'])
            count+=1
    return dict(checked_small_files=6,decoded_pairs=count,original_weight_verified=False)

if __name__=='__main__':
    result={'official':official,'decode':check_prompts}[sys.argv[1]](Path(sys.argv[2]))
    print(json.dumps(result,ensure_ascii=False,indent=2))
