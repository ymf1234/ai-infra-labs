"""本机模型联测。各推理进程独立，模型与依赖需事先备齐。"""
import errno
import json
import os
import platform
import socket
import subprocess as sp
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import lab
from voice import read_wav, save_wav, blocks

ISO = '(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:*"))'
GGUF = 'qwen2.5-0.5b-instruct-q4_k_m.gguf'


def clock():
    return time.perf_counter()


def ms(start):
    return round((clock()-start)*1000,2)


def worker(kind):
    """标准输入只接收本套固定回放任务。"""
    if kind == 'route':
        import numpy as np
        import onnxruntime as ort
        cfg = lab.load(lab.HERE/'vocab.json')
        table = {c:i for i,c in enumerate(cfg['chars'])}
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        sess = ort.InferenceSession(str(lab.HERE/'route.onnx'),opts,providers=['CPUExecutionProvider'])
        rows = []
        for text in json.load(sys.stdin):
            ids = [table.get(c,1) for c in lab.clean(text)[:12]]
            ids.extend([0]*(12-len(ids)))
            scores = sess.run(['logits'],{'ids':np.array([ids], dtype=np.int64)})[0][0]
            label = cfg['labels'][int(scores.argmax())] if max(ids)>1 else '转人工'
            rows.append(dict(text=text,ids=ids,scores=[round(float(x),4) for x in scores],hint=label,
                             decision=lab.decide(text,label)))
        return dict(runtime=ort.__version__, numpy=np.__version__,rows=rows)
    import sherpa_onnx as so
    import numpy as np
    import voice
    root = Path(os.environ['SPEECH_ROOT'])
    if kind == 'asr':
        model = voice.recognizer(root)
        data = {file:voice.listen(model,read_wav(lab.HERE/file)) for file in ['hours.wav','court70.wav']}
        return dict(runtime=so.__version__,numpy=np.__version__,files=data)
    if kind == 'tts':
        model = voice.synthesizer(root)
        out = []
        for path,text in json.load(sys.stdin):
            t = clock()
            pcm = voice.speak(model,text)
            elapsed = ms(t)
            save_wav(path,pcm)
            if not any(pcm) or read_wav(path)!=pcm:
                raise ValueError('音频回读失败')
            out.append(dict(text=text,ms=elapsed,pcm_bytes=len(pcm),pcm_sha256=lab.sha(pcm)))
        return out
    if kind == 'fault':
        voice.recognizer(root)
        os._exit(35)
    raise ValueError(kind)


def call(kind, arg=None):
    py = os.environ['ROUTE_PY' if kind=='route' else 'VOICE_PY']
    r = sp.run([py,'-B',str(Path(__file__).resolve()),kind],input=json.dumps(arg).encode(),
               timeout=180,capture_output=True)
    if r.returncode:
        if kind=='fault' and r.returncode==35:
            return dict(exit=35)
        raise RuntimeError(kind+' '+r.stderr.decode(errors='replace')[-1200:])
    return json.loads(r.stdout)


@contextmanager
def model(root):
    with socket.socket() as sock:
        sock.bind((lab.HOST,0))
        port = sock.getsockname()[1]
    exe = os.environ['LLAMA_SERVER']
    env = {k:v for k,v in os.environ.items() if not k.startswith('LLAMA_')}
    version = sp.check_output([exe,'--version'],env=env,stderr=sp.STDOUT,timeout=15).decode().strip()
    start = clock()
    cmd = [exe,'--offline','-m',str(root/GGUF),'-a','court','--host',lab.HOST,'--port',str(port),
           '--device','none','-ngl','0','-np','1','-c','1024','-t','2','-tb','2',
           '--no-webui','--no-cache-prompt','--cache-ram','0','--no-kv-offload','--no-op-offload']
    with sp.Popen(cmd,stdout=sp.DEVNULL,stderr=sp.DEVNULL,env=env) as proc:
        try:
            while True:
                if proc.poll() is not None or clock()-start>120:
                    raise RuntimeError('模型服务未能启动')
                try:
                    lab.exchange(port,'/health',timeout=1)
                    break
                except (OSError, RuntimeError):
                    time.sleep(.1)
            info = dict(build=version,start_ms=ms(start),requests=[])
            def generate(question,doc):
                msg = [{'role':'system','content':'只用原文回答。完整抄写下面这条公告，包括标点，不加任何其他字。\n'+doc},
                       {'role':'user','content':question}]
                t = clock()
                res = json.loads(lab.exchange(port,'/v1/chat/completions',dict(
                    model='court',messages=msg,temperature=0,seed=37,max_tokens=40,stream=False)))
                item = res['choices'][0]
                text = item['message']['content']
                end = item['finish_reason']
                elapsed = ms(t)
                try:
                    rss = int(sp.check_output(['ps','-o','rss=','-p',str(proc.pid)],stderr=sp.DEVNULL))
                except (ValueError, OSError, sp.CalledProcessError):
                    rss = None
                info['requests'].append(dict(question=question,doc=doc,raw=text,finish=end,ms=elapsed,
                                             after_RSS_KiB=rss,usage=res['usage']))
                return text,end
            yield generate,info
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def capture(out, isolated):
    if isolated:
        if sys.platform!='darwin':
            raise ValueError('本实验的出站限制仅在 macOS 上执行')
        cmd = ['/usr/bin/sandbox-exec','-p',ISO,sys.executable,'-B',str(Path(__file__).resolve()),'cold',str(out.resolve())]
        sp.run(cmd,check=True,timeout=720)
    else:
        full(out,False)
    return lab.load(out/'run.json')['740']


def full(out, isolated):
    out.mkdir(parents=True,exist_ok=False)
    report = dict(os=platform.system(),arch=platform.machine(),python=platform.python_version(),isolated=isolated)
    if isolated:
        with socket.socket() as sock:
            sock.settimeout(1)
            report['example_ip_errno'] = sock.connect_ex(('192.0.2.1',80))
            if report['example_ip_errno'] not in (errno.EACCES,errno.EPERM):
                raise RuntimeError('未验证指定出站限制')
    start = clock()
    result = lab.exercises()
    gguf = Path(os.environ['GGUF_ROOT'])
    speech = Path(os.environ['SPEECH_ROOT'])
    lab.verify(gguf,'gguf')
    lab.verify(speech,'speech')
    pack = lab.load(lab.HERE/'v7.json')
    result['726'] = asr = call('asr')
    q1,q2 = [asr['files'][k]['final'] for k in ('hours.wav','court70.wav')]
    if lab.decide(q1)!='周末闭馆' or lab.decide(q2)!='七十号场地':
        raise ValueError('识别偏离本次回放题目，保留原始记录并检查依赖')
    def classify(text):
        return call('route',[text])['rows'][0]['hint']
    result['724'] = call('route',[q1,'失物招领在哪里','余位','周末几点关门顺便订个场','十七号场地在哪里'])
    with model(gguf) as (generate,info):
        with lab.service(pack,classify,generate) as port:
            first = lab.ask(port,q1)
            second = lab.ask(port,q2)
            result['727'] = dict(**info,answers=[first,second])
            tts = call('tts',[[str(out/f'{i}.wav'),r['text']] for i,r in enumerate([first,second],1)])
            turns = lab.Turns()
            old = turns.begin('A')
            one,two = (read_wav(out/f'{i}.wav') for i in (1,2))
            prefix = turns.accept(old,first['source'],one[:12800])
            new = turns.begin('A')
            tail = turns.accept(old,first['source'],one[12800:])
            latest = turns.accept(new,second['source'],two)
            save_wav(out/'switch.wav',prefix+tail+latest)
            if len(prefix)!=12800 or not any(prefix) or tail or latest!=two:
                raise RuntimeError('改口回放失败')
            result['729'] = dict(tts=tts,events=turns.log,output_bytes=len(prefix+tail+latest))
            result['730'] = dict(trace='A-1',file='hours.wav',final=q1,hint=result['724']['rows'][0]['hint'],
                                 reply=first,synthesis=tts[0],first_delivery=turns.log[0])
            fault = call('fault')
            result['735'] = dict(voice=fault, text=lab.ask(port,'失物招领在哪里'))
    result['727']['answers'].append(result['735']['text'])
    report['elapsed_ms'] = ms(start)
    result['731'] = report
    checks = {
        'generations':len(info['requests'])==3 and any(r['state']=='模型核对通过' for r in (first,second)),
        'sources':[first.get('source'),second.get('source')]==['N01','C70'],
        'quote':result['721'][1]['quote']==['G',10,225,30,195],
        'no_promise':all(r['state']=='待核实' and not r['writes'] for r in result['733']),
        'interrupt':not turns.log[1]['accepted'] and turns.log[2]['accepted'],
        'expired':result['732'][-1]['state']=='资料失效',
        'model_fallback':all(r.get('source')=='N01' and r['state']=='原文' for r in result['734'].values()),
        'voice_fallback':result['735']['text'].get('source')=='N07',
        'recovery':result['737']['retained']==7 and result['737']['recovered']==8,
        'isolation':[r['accepted'] for r in result['738']]==[True,False,True],
    }
    result['740'] = dict(checks=checks,sandbox=isolated,scope='单机回环、合成录音、模拟业务时钟与故障，未连真实订单系统')
    lab.write(out/'run.json',dict(sorted(result.items())))
    if not all(checks.values()):
        raise ValueError(checks)


if __name__=='__main__':
    if sys.argv[1]=='cold':
        full(Path(sys.argv[2]),True)
    else:
        print(json.dumps(worker(sys.argv[1])))
