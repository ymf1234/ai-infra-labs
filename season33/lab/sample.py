"""只调用自己启动的本机 llama-server。脚本不下载模型，默认先核对权重。"""
import argparse, concurrent.futures, contextlib, hashlib, http.client, json, os, platform, socket, subprocess, tempfile, time
from pathlib import Path
from lab import CASES, EXAMPLE, instructions, question, record

EXPECTED="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
HOST="127.0.0.1"
def call(port, path, data=None):
    client=http.client.HTTPConnection(HOST, port, timeout=140)
    try:
        raw=json.dumps(data,ensure_ascii=False).encode() if data is not None else None
        client.request("POST" if raw else "GET",path,body=raw,headers={"Content-Type":"application/json"})
        with client.getresponse() as resp:
            data=resp.read()
            if resp.status!=200:raise RuntimeError(f'HTTP {resp.status} {data[:240]!r}')
            return json.loads(data)
    finally:client.close()

@contextlib.contextmanager
def start(opts):
    with opts.model.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=EXPECTED:raise ValueError('所选权重与课程版本不符')
    with socket.socket() as sock:
        sock.bind((HOST,0)); port=sock.getsockname()[1]
    flags=['--offline','-m',str(opts.model.resolve()),'-a','ticket','--host',HOST,'--port',str(port),
           '--device','none','-ngl','0','-np','4','-c','4096','-t','2','-tb','2','--no-webui',
           '--no-cache-prompt','--cache-ram','0','--no-kv-offload','--no-op-offload','--perf']
    env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_')}
    with tempfile.TemporaryFile() as log:
        child=subprocess.Popen([opts.server,*flags],env=env,stderr=log,stdout=log)
        try:
            for _ in range(600):
                if child.poll() is not None:raise RuntimeError('服务启动失败，请检查参数与版本')
                try:
                    if call(port,'/health')['status']=='ok':break
                except (OSError,RuntimeError,http.client.HTTPException):time.sleep(.12)
            else:raise TimeoutError('启动超时')
            yield port
        finally:
            if child.poll() is None:
                child.terminate()
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:child.kill();child.wait()

def ask(port,q,seed,temp):
    messages=[{'role':'system','content':instructions},
              {'role':'user','content':question(EXAMPLE)},
              {'role':'assistant','content':'S,3,75,0,75'},
              {'role':'user','content':question(q)}]
    payload=dict(model='ticket',messages=messages,temperature=temp,max_tokens=40,seed=seed,
                 cache_prompt=False,stream=False,top_k=40,top_p=.9)
    begin=time.perf_counter_ns()
    obj=call(port,'/v1/chat/completions',payload)
    ms=round((time.perf_counter_ns()-begin)/1e6,3)
    choice=obj['choices'][0]
    return dict(q=q[0],seed=seed,temp=temp,finish=choice['finish_reason'],answer=choice['message']['content'],
        input_n=obj['usage']['prompt_tokens'],output_n=obj['usage']['completion_tokens'],ms=ms)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--model',type=Path,required=True)
    ap.add_argument('--server',default='llama-server')
    ap.add_argument('--out',type=Path,required=True)
    opts=ap.parse_args()
    opts.out.mkdir(parents=True,exist_ok=False)
    raw=dict(model='Qwen2.5-0.5B-Instruct-GGUF Q4_K_M',sha256=EXPECTED,system=platform.system(),
             arch=platform.machine(),threads=2,parallel_slots=4,version=subprocess.check_output([opts.server,'--version'],text=True,stderr=subprocess.STDOUT).splitlines()[0],rows=[],temperatures={},batch=[])
    def save():record(opts.out/'raw.json',raw)
    seeds=(33,34,35,36)
    with start(opts) as port:
        # 模型热身用的示例不计入评测
        ask(port,EXAMPLE,33,.7)
        for q in CASES:
            for seed in seeds:
                row=ask(port,q,seed,.7)
                raw['rows'].append(row)
                print(row,flush=True)
                save()
        for temp in (0.,1.1):
            raw['temperatures'][str(temp)]=[ask(port,CASES[3],i,temp) for i in seeds]
            save()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            before=time.perf_counter_ns()
            raw['batch']=list(pool.map(lambda i:ask(port,CASES[3],i,.7),seeds))
            raw['batch_ms']=round((time.perf_counter_ns()-before)/1e6,3)
            save()
    print('保存原始回答和计时。运行 lab.py replay 即可独立复算。')
if __name__=='__main__':main()
