"""在已安装的 llama.cpp 上独立采样。只读核验过的两份官方 GGUF。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import time
from parcel import tasks, ms, api, stream

FILES = {"q8_0": "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e",
         "q4_k_m": "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"}

def one(port, task):
    ids = api(port, '/tokenize', dict(content=task['prompt'], add_special=False, parse_special=True))['tokens']
    start=time.monotonic()
    r=api(port,'/completion',dict(prompt=ids,temperature=0,top_p=1,repeat_penalty=1,seed=39,
                                  n_predict=16,cache_prompt=False,return_tokens=True))
    return dict(id=task['id'], expected=task['expected'], input=ids, text=r['content'], output=r['tokens'],
                stop=r['stop_type'], truncated=r['truncated'], total_ms=ms(start))

def capture(exe, folder, quant):
    model=folder/f'qwen2.5-0.5b-instruct-{quant}.gguf'
    with model.open('rb') as f:
        h=hashlib.file_digest(f, 'sha256').hexdigest()
    if h!=FILES[quant]:
        raise ValueError(f'{model.name} 摘要有误')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    cmd=[exe,'--offline','-m',str(model),'-a','parcel','--host','127.0.0.1','--port',str(port),
         '--device','none','-ngl','0','-np','1','-c','2048','-t','2','-tb','2',
         '--no-webui','--no-cache-prompt','--cache-ram','0','--no-kv-offload','--no-op-offload','--slots']
    env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_')}
    start=time.monotonic()
    proc=subprocess.Popen(cmd,env=env,stdout=subprocess.DEVNULL)
    try:
        while ms(start)<120000 and proc.poll() is None:
            try:
                if api(port,'/health',None,2).get('status')=='ok':
                    break
            except (OSError, RuntimeError):
                pass
            time.sleep(.05)
        else:
            raise RuntimeError("模型未就绪，请检查本次服务日志")
        ready=ms(start)
        sample=next(tasks())
        cold=one(port,sample)
        warm=one(port,sample)
        begin=time.monotonic()
        rows=[one(port,t) for t in tasks()]
        window=ms(begin)
        complete=stream(port,'parcel',sample['prompt'])
        cut=stream(port,'parcel',sample['prompt'],1)
        idle=False
        for _ in range(100):
            slots=api(port,'/slots')
            if slots and all(s.get('is_processing') is False for s in slots):
                idle=True
                break
            time.sleep(.02)
        again=one(port,sample)
        return dict(sha256=h, ready_ms=ready, cold=cold, warm=warm, rows=rows, window_ms=window,
                    complete=complete, cut=cut, idle_after_cut=idle, again=again)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('models',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--exe', default='llama-server')
    a=p.parse_args()
    if a.output.exists():
        raise SystemExit("请更换输出文件名")
    ver=subprocess.run([a.exe,'--version'],capture_output=True,text=True,check=True)
    result=dict(scope="CPU llama.cpp, two GGUFs, no TensorRT-LLM",arch=platform.machine(),
                version=next(line.strip() for line in (ver.stdout+ver.stderr).splitlines() if 'version:' in line))
    for key in FILES:
        result[key]=capture(a.exe,a.models,key)
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,indent=1)
