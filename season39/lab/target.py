"""在隔离、授权的单卡容器内运行。依赖固定版本 TensorRT-LLM 镜像。"""
import argparse
import concurrent.futures
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.metadata
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

from parcel import tasks, api, request, stream, ms, SYSTEM
from snapshot import check, SNAP

PORT=18339
MODEL=Path('/model')
LIMIT=512
OUT=16
CASES=list(tasks())

def env():
    import torch
    info=dict(torch=str(torch.__version__), cuda_build=torch.version.cuda,
              cuda_available=torch.cuda.is_available(),
              packages={k:importlib.metadata.version(k) for k in ('tensorrt-llm','transformers')})
    if not info['cuda_available'] or torch.cuda.device_count()!=1:
        raise RuntimeError("要求单张可见 CUDA 卡")
    info['name']=torch.cuda.get_device_name()
    info['cc']=list(torch.cuda.get_device_capability())
    info['memory_bytes']=torch.cuda.get_device_properties(0).total_memory
    info['gpu_test']=(torch.tensor([2],device='cuda')*3).item()
    info['driver']=subprocess.check_output(['nvidia-smi','--query-gpu=driver_version','--format=csv,noheader'],
                                           text=True).strip().splitlines()
    print(json.dumps(info),flush=True)
    if ('H100' not in info['name'] or info['cc']!=[9,0] or info['gpu_test']!=6
            or info['packages']['tensorrt-llm'].split('+')[0]!='1.2.0'):
        raise RuntimeError('不符合本课的目标条件')
    return info

def tokenizer():
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(str(MODEL),local_files_only=True,trust_remote_code=False)
    for t in CASES:
        messages=[dict(role='system',content=SYSTEM),dict(role='user',content=t['user'])]
        if tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)!=t['prompt']:
            raise ValueError('模板变动')
        t['input']=tok.encode(t['prompt'], add_special_tokens=False)
        if len(t['input'])+OUT>LIMIT:
            raise ValueError("超出单条长度")
    return tok

def reference():
    import torch
    from transformers import AutoModelForCausalLM, GenerationConfig
    model=AutoModelForCausalLM.from_pretrained(str(MODEL),torch_dtype=torch.bfloat16,
             local_files_only=True,trust_remote_code=False,use_safetensors=True).to('cuda').eval()
    print('HF 模型已创建',flush=True)
    cfg=GenerationConfig(do_sample=False,max_new_tokens=OUT,repetition_penalty=1.,
                         pad_token_id=151643,eos_token_id=[151645,151643])
    def run(ids):
        x=torch.tensor([ids],device='cuda')
        with torch.inference_mode():
            output=model.generate(input_ids=x,attention_mask=torch.ones_like(x),generation_config=cfg)
        return output[0,len(ids):].tolist()
    return run

def candidate(kv8=False):
    from tensorrt_llm import LLM, SamplingParams
    from tensorrt_llm.llmapi import KvCacheConfig
    kv=KvCacheConfig(dtype='fp8' if kv8 else 'auto',free_gpu_memory_fraction=0.25)
    model=LLM(kv_cache_config=kv,model=str(MODEL),backend='pytorch',max_batch_size=4,max_seq_len=LIMIT,max_num_tokens=1024)
    print('TRT-LLM 模型已创建',flush=True)
    cfg=SamplingParams(temperature=0.,top_p=1.,top_k=1,repetition_penalty=1.,max_tokens=OUT,
                       stop_token_ids=[151645,151643])
    def run(ids):
        out=model.generate([ids],sampling_params=cfg,use_tqdm=False)
        if isinstance(out,list):
            out=out[0]
        return list(out.outputs[0].token_ids)
    return run

def offline(which):
    tok=tokenizer()
    generate=reference() if which=='hf' else candidate(which=='trt-kv8')
    rows=[]
    for t in CASES:
        ids=generate(t['input'])
        rows.append(dict(id=t['id'],input=t['input'],output=ids,expected=t['expected'],
                         text=tok.decode(ids,skip_special_tokens=True)))
    return rows

def serve_reference():
    # 仅接受固定的本地八题。单进程串行，用于比较完整服务，不归因于某个内核。
    tok=tokenizer()
    generate=reference()
    table={t['prompt']:t['input'] for t in CASES}
    class Handler(BaseHTTPRequestHandler):
        def send_json(self,obj):
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.end_headers()
            self.wfile.write(json.dumps(obj).encode())
        def do_GET(self):
            if self.path=='/health':
                self.send_json({'status':'ok'})
            elif self.path=='/v1/models':
                self.send_json(dict(data=[dict(id="reference")]))
            else:
                self.send_error(404)
        def do_POST(self):
            n=int(self.headers.get("Content-Length","0"))
            if self.path!='/v1/completions' or not 0<n<=8192:
                return self.send_error(400)
            req=json.loads(self.rfile.read(n))
            if req.get('prompt') not in table or req.get('stream'):
                return self.send_error(400)
            ids=table[req['prompt']]
            new=generate(ids)
            reason='stop' if new and new[-1] in (151645,151643) else 'length'
            self.send_json(dict(choices=[dict(text=tok.decode(new,skip_special_tokens=True),
                                              finish_reason=reason)],
                                usage=dict(prompt_tokens=len(ids),completion_tokens=len(new))))
    with HTTPServer(('127.0.0.1',PORT),Handler) as server:
        server.serve_forever()

def command(which):
    if which=='hf':
        return [sys.executable,'-B',str(Path(__file__).resolve()),'reference-service']
    return ['trtllm-serve',str(MODEL),'--tokenizer',str(MODEL),'--host','127.0.0.1','--port',str(PORT),
            '--backend','pytorch','--max_batch_size','4','--max_seq_len',str(LIMIT),
            '--max_num_tokens','1024','--free_gpu_memory_fraction','0.25']

def call(model,t):
    payload=dict(model=model,prompt=t['prompt'],temperature=0.,top_p=1.,max_tokens=OUT,stream=False)
    start=time.monotonic()
    try:
        resp=api(PORT,'/v1/completions',payload,120)
        choice=resp['choices'][0]
        used=resp.get('usage') or {}
        return dict(id=t['id'],expected=t['expected'],text=choice['text'],finish=choice['finish_reason'],
                    prompt_tokens=used.get('prompt_tokens'),expected_tokens=len(t['input']),
                    completion_tokens=used.get('completion_tokens'),total_ms=ms(start))
    except Exception as ex:
        return dict(id=t['id'],expected=t['expected'],error=str(ex)[:300],total_ms=ms(start))

def collect():
    try:
        with request(PORT,'/metrics',timeout=5) as r:
            return json.load(r)
    except Exception as ex:
        return dict(unavailable=str(ex)[:300])

def bench(which,clients,group):
    tokenizer()
    with socket.socket() as s:
        s.bind(('127.0.0.1',PORT))
    start=time.monotonic()
    cmd=command(which)
    proc=subprocess.Popen(cmd,start_new_session=True)
    try:
        while proc.poll() is None and ms(start)<600000:
            try:
                with request(PORT,'/health',timeout=3):
                    break
            except (OSError,RuntimeError):
                time.sleep(.2)
        else:
            raise RuntimeError("服务未就绪，查本次进程日志")
        ready=ms(start)
        model=api(PORT,'/v1/models')['data'][0]['id']
        result=dict(command=cmd,ready_ms=ready,model=model,clients=clients,
                    cold=call(model,CASES[0]),warm=call(model,CASES[0]),rounds=[])
        if 'error' in result['cold'] or 'error' in result['warm']:
            raise RuntimeError(str((result['cold'],result['warm'])))
        if which=='trt':
            result['warm_metrics']=collect()
        workload={'all':CASES,'short':CASES[::2],'long':CASES[1::2],'mixed':CASES[:4]}[group]
        result['group']=group
        for _ in range(3):
            with concurrent.futures.ThreadPoolExecutor(max_workers=clients) as pool:
                start=time.monotonic()
                rows=list(pool.map(lambda t:call(model,t), workload))
                batch=dict(window_ms=ms(start),rows=rows)
            if which=='trt':
                batch['metrics']=collect()
            result['rounds'].append(batch)
        if which=='trt':
            try:
                result['complete']=stream(PORT,model,CASES[0]['prompt'])
                result['cut']=stream(PORT,model,CASES[0]['prompt'],1)
                result['after_cut']=collect()
                result['again']=call(model,CASES[0])
            except Exception as ex:
                result['stream_error']=str(ex)[:300]
        return result
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid,signal.SIGTERM)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['env','hf','trt','trt-kv8','http-hf','http-trt','reference-service'])
    p.add_argument('output',type=Path,nargs='?')
    p.add_argument('--clients',type=int,choices=[1,4],default=1)
    p.add_argument('--group',choices=['all','short','long','mixed'],default='all')
    a=p.parse_args()
    if a.mode=='reference-service':
        check(MODEL)
        serve_reference()
        sys.exit()
    if not a.output or a.output.exists():
        p.error("要求新的输出文件")
    record=dict(environment=env(),mode=a.mode,revision=SNAP['revision'],
                dataset=hashlib.sha256(json.dumps(CASES,sort_keys=True).encode()).hexdigest())
    if a.mode!='env':
        check(MODEL)
        print("七项校验通过",flush=True)
        if a.mode.startswith('http-'):
            record['report']=bench(a.mode[5:],a.clients,a.group)
        else:
            record['rows']=offline(a.mode)
    with a.output.open('x',encoding='utf-8') as out:
        json.dump(record,out,ensure_ascii=False,indent=1,default=str)
