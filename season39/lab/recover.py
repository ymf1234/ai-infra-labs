"""用独立进程重启原文件，复测取错单的 S3 与格式问题 S1。"""
import argparse
from pathlib import Path
import json
import os
import hashlib
import socket
import subprocess
import tempfile
import time
from cpu import one, FILES
from parcel import tasks, api, ms

def recover(exe, folder, size):
    model=folder/'qwen2.5-0.5b-instruct-q8_0.gguf'
    with model.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=FILES['q8_0']:
            raise ValueError('旧版权重不匹配')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_')}
    cmd=[exe,'--offline','-m',str(model),'-a','parcel','--host','127.0.0.1','--port',str(port),
         '--device','none','-ngl','0','-np','1','-c',str(size),'-t','2','-tb','2','-lv','4',
         '--no-webui','--no-cache-prompt','--cache-ram','0','--no-kv-offload','--no-op-offload','--slots']
    with tempfile.TemporaryFile() as log:
        start=time.monotonic()
        proc=subprocess.Popen(cmd,env=env,stdout=log,stderr=log)
        try:
            while ms(start)<120000 and proc.poll() is None:
                try:
                    if api(port,'/health',None,2).get('status')=='ok':
                        break
                except (OSError, RuntimeError):
                    pass
                time.sleep(.05)
            else:
                raise RuntimeError('不能启动旧版')
            ready=ms(start)
            rows=[one(port,t) for t in tasks() if t['id'] in ('S1','S3')]
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        log.seek(0)
        alloc=[ln.split('buffer size')[-1].strip() for ln in log.read().decode(errors='replace').splitlines()
               if 'KV buffer size' in ln]
    return dict(context=size, ready_ms=ready, cpu_kv=alloc, rows=rows)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('models',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--exe',default='llama-server')
    a=p.parse_args()
    if a.output.exists():
        raise SystemExit("请更换输出文件名")
    data=[recover(a.exe,a.models,size) for size in (2048,1024)]
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,indent=1)
