"""复算本地记录、逐位对齐原始输出，或分析目标机的成对报告。"""
import argparse
from itertools import zip_longest
import json
import math
from pathlib import Path
import statistics
from parcel import tasks, DATA
from snapshot import ROOT, SNAP

def read(path):
    return Path(path).read_text(encoding="utf-8")

def load(name):
    return json.loads(read(ROOT/name))

def stop(ids):
    return ids[-1] if ids and ids[-1] in (151643,151645) else None

def diff(a,b):
    for i,(x,y) in enumerate(zip_longest(a,b),1):
        if x!=y:
            return dict(position=i,a=x,b=y)
    return None

def align(a,b):
    if (a['id'],a['input'])!=(b['id'],b['input']):
        raise ValueError('题号或完整输入编号不同，停止比较')
    x,y=a['output'],b['output']
    return dict(id=a['id'],raw=diff(x,y),stop=[stop(x),stop(y)],
                without_terminal=diff(x[:-1] if stop(x) else x,y[:-1] if stop(y) else y),
                text=[a['text'],b['text']])

def admit(n,limit=512,reserve=16):
    return 0<n and reserve>0 and n+reserve<=limit

def grade(r):
    if r.get('error'):
        return 'error'
    if 'prompt_tokens' in r and r.get('prompt_tokens')!=r['expected_tokens']:
        return 'input_unverified'
    if r.get('truncated') or r.get('stop','eos')!='eos' or r.get('finish','stop')!='stop':
        return 'incomplete'
    if r['text']==r['expected']:
        return 'exact'
    if r['text'] in dict(DATA).values():
        return 'wrong_order'
    return 'other_mismatch'

def p95(values):
    return sorted(values)[math.ceil(.95*len(values))-1] if values else None

def summary(rows,window,deadline=1500):
    if not rows or not 0<window<math.inf or not 0<deadline<math.inf:
        raise ValueError('请检查时间窗口和期限')
    if len(set(r['id'] for r in rows))!=len(rows):
        raise ValueError('同一轮出现重复题号')
    answers={t['id']:t['expected'] for t in tasks()}
    for r in rows:
        if answers.get(r['id'])!=r['expected'] or r['id'] not in answers or not 0<=r['total_ms']<math.inf:
            raise ValueError('题单或用时无效')
    good=[r for r in rows if grade(r)=='exact']
    timely=[r['id'] for r in good if r['total_ms']<=deadline]
    groups={}
    for key in ('S','L'):
        ts=[r['total_ms'] for r in rows if r['id'].startswith(key) and not r.get('error')]
        if ts:
            groups[key]=dict(responses=len(ts),median_ms=round(statistics.median(ts),4),p95_ms=p95(ts))
    return dict(window_ms=window,deadline_ms=deadline,requests=len(rows),
                attempts_per_s=round(len(rows)*1000/window,3),
                exact=len(good),timely=timely,timely_per_s=round(len(timely)*1000/window,3),
                wrong_order=[r['id'] for r in rows if r.get('text') in dict(DATA).values()
                             and r['text']!=r['expected']],
                failures={r['id']:grade(r) for r in rows if grade(r)!='exact'},response_stats=groups)

def blocks(data):
    if not isinstance(data,list):
        return None
    values=[r['kvCacheStats']['usedNumBlocks'] for r in data if isinstance(r,dict)
            and isinstance(r.get('kvCacheStats'),dict) and type(r['kvCacheStats'].get('usedNumBlocks')) is int]
    return max(values,default=None)

def target_compare(left,right,deadline):
    for key in ('revision','dataset','environment'):
        if left[key]!=right[key]:
            raise ValueError(f'条件不同 {key}')
    modes=left['mode'],right['mode']
    if modes in [('hf','trt'),('trt','trt-kv8'),('hf','hf'),('trt','trt')]:
        pairs=list(zip(left['rows'],right['rows'],strict=True))
        if [a['id'] for a,b in pairs]!=[t['id'] for t in tasks()]:
            raise ValueError('离线题号不完整')
        return [align(a,b) for a,b in pairs]
    if modes not in [('http-hf','http-trt'),('http-hf','http-hf'),('http-trt','http-trt')]:
        raise ValueError("需要同类报告")
    x,y=left['report'],right['report']
    if (x['clients'],x['group'])!=(y['clients'],y['group']):
        raise ValueError('并发或题组不同')
    ids=[t['id'] for t in tasks()]
    expected={'all':ids,'short':ids[::2],'long':ids[1::2],'mixed':ids[:4]}[x['group']]
    if len(x['rounds'])!=3 or len(y['rounds'])!=3:
        raise ValueError('需要完整的三轮报告')
    results=[]
    for a,b in zip(x['rounds'],y['rounds'],strict=True):
        pair=[]
        for one in (a,b):
            if [r['id'] for r in one['rows']]!=expected:
                raise ValueError('题号或顺序不同')
            pair.append(dict(summary=summary(one['rows'],one['window_ms'],deadline),
                             observed_max_blocks=blocks(one.get('metrics'))))
        results.append(pair)
    return dict(scope="同环境固定题单服务对照，逐轮检查错误和输入长度，另核实硬件身份、流与恢复日志",
                reports=results)

def records():
    sample,restore=load('cpu-sample.json'),load('recovery.json')
    a,b=sample['q8_0'],sample['q4_k_m']
    table,header=load('official.json'),load('header.json')
    speeds=table['output_tokens_per_second_per_gpu']
    aligned=[align(x,y) for x,y in zip(a['rows'],b['rows'],strict=True)]
    group=[summary(r['rows'],r['window_ms']) for r in [a,b]]
    def cold(r):
        return dict(ready_ms=r['ready_ms'],first_ms=r['cold']['total_ms'],
                    second_ms=r['warm']['total_ms'],
                    delta_ms=round(r['cold']['total_ms']-r['warm']['total_ms'],3))
    sizes=[len(r['input']) for r in a['rows']]
    first=a['cold']
    answer={
    761:dict(author=dict(arch=sample['arch'],torch="2.2.2",cuda_available=False,nvidia_smi=False),
             planned_gpu="H100 SXM 80GB",cc=[9,0],trtllm="1.2.0",target_receipt=None),
    762:dict(model=SNAP['repo'],architecture='Qwen2ForCausalLM',hidden=896,heads=14,kv_heads=2,
             q_shape=header['q']['shape'],k_shape=header['k']['shape'],source="固定配置与头部，尚未上卡"),
    763:dict(target="PyTorch 后端，直接加载",offline="target.py hf / trt",online="target.py http-hf / http-trt",
             throughput="trtllm-bench 离线吞吐，见 official.json",actual_cpu=sample['version']),
    764:dict(repo=SNAP['repo'],revision=SNAP['revision'],metadata_verified=6,
             header_bytes=header['header'],probe_bytes=header['probe_bytes'],decoded_cpu_pairs=16,
             full_bf16_verified=False,files="snapshot.json"),
    765:dict(reference_gpu=None,scope="本地 CPU Q8_0 独立练习",input_tail=first['input'][-5:],
             actual=first['text'],expected=first['expected'],exact=group[0]['exact'],rows=len(a['rows'])),
    766:dict(scope="原始权重头部元数据，非运行时占用",file_bytes=SNAP['files']['model.safetensors']['size'],
             tensors=header['count'],payload=header['body'],elements=header['body']//2,k=header['k'],
             embedding=header['embed'],loaded_on_gpu=False),
    767:dict(published=dict(do_sample=True,temperature=.7,top_p=.8,top_k=20,repetition_penalty=1.1,
                            eos_token_id=[151645,151643]),planned_offline="贪心，重复惩罚 1，最多新增 16"),
    768:dict(planned=dict(max_seq_len=512,max_batch_size=4,max_num_tokens=1024),
             cpu_lengths=sizes,boundary={str(n):admit(n) for n in [495,496,497]}),
    769:dict(target_address="127.0.0.1:18339",target_status="未实测",
             cpu_example=dict(text=a['complete']['text'],done=a['complete']['done'],
                              reason=a['complete']['reason'],exact=a['complete']['text']==first['expected'])),
    770:dict(scope="CPU Q8_0 对 Q4_K_M",pairs=aligned),
    771:dict(scope="本地 CPU，进程就绪和生成请求分别计时，每个文件一次启动",q8=cold(a),q4=cold(b)),
    772:dict(published=table,long_as_percent_of_short=round(100*speeds['8192/1024']/speeds['1024/1024'],2)),
    773:dict(estimated_bytes_per_position=24*2*64*2*2,
             cpu_allocated={str(x['context']):x['cpu_kv'] for x in restore},
             nvidia_document_example=dict(iter=154,maxNumBlocks=101256,freeNumBlocks=101253,
                                          usedNumBlocks=3,tokensPerBlock=32),target_gpu_peak=None),
    774:dict(scope="1.2.0 量化文档节选条件，真机待验",intersection=["FP8 per tensor","FP8 KV cache"],
             planned="target.py trt-kv8",cpu_formats="GGUF Q8_0 与 Q4_K_M，不等同于 FP8"),
    775:dict(scope="故障推演，未制造 OOM",request_497=admit(497),whole=sum([400,211,211,211]),
             split=[sum([400,211]),sum([211,211])],memory_fraction_example=3200*.25),
    776:dict(scope="本机 CPU GGUF",order=[t['id'] for t in tasks()],lengths=sizes,
             total=sum(sizes),long_pct=round(sum(sizes[1::2])*100/sum(sizes),2)),
    777:dict(scope="本地 CPU，同一程序各一次，单槽串行",q8=group[0],q4=group[1]),
    778:dict(scope="本地 CPU Q8_0，收到首段后主动断开；服务端日志记录取消及释放",complete=a['complete'],
             cut=a['cut'],idle=a['idle_after_cut'],again=a['again']['text']),
    779:dict(scope="本机重新启动 Q8_0，非生产路由切换",
             recoveries=[dict(context=r['context'],ready_ms=r['ready_ms'],
                              checks=[dict(id=t['id'],text=t['text'],expected=t['expected'],
                                           matches_old=t['output']==next(x['output'] for x in a['rows'] if x['id']==t['id']))
                                      for t in r['rows']]) for r in restore]),
    780:dict(scope="本机量化比较，未在目标机运行 TRT-LLM",q8_timely_s=group[0]['timely_per_s'],
             q4_timely_s=group[1]['timely_per_s'],q4_wrong_order=group[1]['wrong_order'],
             q4_exact_drop=group[0]['exact']-group[1]['exact'],
             decision="不切换。号码由经授权的订单系统查表交付。待同卡对照和恢复验证。")}
    return {str(n):item for n,item in answer.items()}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['show','check','recalculate','compare','score','errors'])
    p.add_argument('args',nargs='*')
    p.add_argument('--deadline',type=float,default=1500)
    a=p.parse_args()
    if a.mode=='show':
        if len(a.args)!=1 or a.args[0] not in load('results.json'):
            p.error("请输入课号 761–780")
        result=load('results.json')[a.args[0]]
    elif a.mode=='check':
        if records()!=load('results.json'):
            raise ValueError("逐课记录和复算值有差异")
        result='20 课记录相符'
    elif a.mode=='recalculate':
        result=records()
    elif a.mode=='score':
        cpu=json.loads(read(a.args[0])) if a.args else load('cpu-sample.json')
        result={q:summary(cpu[q]['rows'],cpu[q]['window_ms'],a.deadline) for q in ['q8_0','q4_k_m']}
    elif a.mode=='compare':
        if len(a.args)!=2:
            p.error("请提供两份目标机报告")
        result=target_compare(*(json.loads(read(path)) for path in a.args),a.deadline)
    else:
        result=dict(rejected_length=not admit(497),missing_tail=diff([1],[1,2]),
                    wrong_order=grade(dict(text="0319",expected="8005")),missing_gpu_metrics=blocks([]))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
