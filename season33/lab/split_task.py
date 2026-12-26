"""第二次实验只请求票种。系统按候选票种做算术，独立验算器负责检查资格。"""
import argparse,time
from pathlib import Path
from sample import start,call
from lab import CASES,question,record,verify,evaluate,aggregate
GUIDE='只选票种。先把成人和学生相加，免票人数不计。合计小于10用S票，达到10及以上用G票。只答大写字母S或G。'
def combine(q,kind):
    if kind not in ('G','S'):return ''
    a,s=q[1:3]
    subtotal=a*30+s*15
    n=a+s
    discount=n*3 if kind=='G' else 0
    return ','.join(map(str,[kind,n,subtotal,discount,subtotal-discount]))
def sample(port,q,seed):
    body=dict(model='ticket',messages=[dict(role='system',content=GUIDE),dict(role='user',content=question(q))],
              temperature=.7,seed=seed,max_tokens=5,top_p=.9,top_k=40,stream=False,cache_prompt=False)
    t=time.perf_counter_ns()
    data=call(port,'/v1/chat/completions',body)
    ms=round((time.perf_counter_ns()-t)/1e6,3)
    r=data['choices'][0];kind=r['message']['content']
    return dict(q=q[0],seed=seed,kind_raw=kind,answer=combine(q,kind.strip()),finish=r['finish_reason'],
                input_n=data['usage']['prompt_tokens'],output_n=data['usage']['completion_tokens'],ms=ms)
def analyze(rows):
    bins={q[0]:[r for r in rows if r['q']==q[0]] for q in CASES}
    assert len(rows)==48 and all([r['seed'] for r in b]==[33,34,35,36] for b in bins.values())
    by_k={str(k):[evaluate(q,bins[q[0]],k) for q in CASES] for k in range(1,5)}
    return dict(details=by_k,overall={k:aggregate(v) for k,v in by_k.items()})
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--server',default='llama-server')
    parser.add_argument('--out',type=Path,required=True)
    opts=parser.parse_args()
    opts.out.mkdir(parents=True,exist_ok=False);rows=[]
    with start(opts) as port:
        for q in CASES:
            for seed in (33,34,35,36):
                rows.append(sample(port,q,seed))
                record(opts.out/'split.json',rows)
            print(q[0],[r['kind_raw'] for r in rows[-4:]],flush=True)
    print(analyze(rows)['overall'])
