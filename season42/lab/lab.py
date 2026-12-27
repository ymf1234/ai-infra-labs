"""Offline review, replay and consistency checks for AI Infra 821–840."""
import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
WEIGHTS = '429a6ca0a8b9e2ae6f38b49d3be3d63e1a7b2655a3c3787b8617b0954e978d4b'
LAYOUT = {'dp': (2,1,1), 'tp': (1,2,1), 'pp': (1,1,2), 'both': (2,2,1),
          'triple': (2,2,2), 'mean_fault': (2,1,1), 'qkv_fault': (1,2,1)}
LIMIT = 2e-6
PAPER = 'https://arxiv.org/html/2410.06511v1'


def read(filename):
    return json.loads(Path(filename).read_text(encoding="utf-8"))


def check(ok, key):
    if not ok:
        raise ValueError(key)


def strong(t1, t2, factor):
    check(all(isfinite(i) and i>0 for i in (t1,t2,factor)), 'duration or factor')
    return dict(speed=t1/t2, efficiency=t1/t2/factor)


def weak(rate1, rate2, n1=8, n2=128):
    check(min(rate1,rate2,n1,n2)>0, 'rate or devices')
    return dict(per_card=[rate1,rate2], throughput=[rate1*n1,rate2*n2],
                speed=(rate2*n2)/(rate1*n1), efficiency=rate2/rate1)


def group_plan(values, keep):
    check(len(values)==len(keep) and sum(values)==37024 and all(a%2==0 for a in values), 'groups')
    raw = [n*4 for n in values]
    fwd = sum(raw)//2
    held = sum(v for v,k in zip(raw,keep) if k)
    extra = (sum(raw)-held)//2
    return dict(num_groups=len(values), group_elements=values, max_full_bytes=max(raw),
                held_full_bytes=held, forward_rx=fwd, extra_rx=extra, total_rx=fwd+extra)


def schedule(rows):
    check(len(rows)==2 and len(rows[0])==len(rows[1]), 'rows')
    seen = set()
    peaks, idle = [], []
    for stage, row in enumerate(rows):
        pending = set()
        peak = 0
        for tick, op in enumerate(row):
            if op == '.':
                continue
            f, m = op
            check((stage,f,m) not in seen and f in 'FB' and m in '0123', 'invalid work')
            dep = {(0,'F'):None,(1,'F'):(0,'F',m),(1,'B'):(1,'F',m),(0,'B'):(1,'B',m)}[stage,f]
            if dep is not None:
                prev, typ, idx = dep
                check(typ+idx in rows[prev][:tick], 'dependency')
            if f=='F':
                pending.add(m)
            else:
                check(m in pending, 'wrong microbatch')
                pending.remove(m)
            peak=max(peak,len(pending))
            seen.add((stage,f,m))
        check(not pending, 'pending')
        peaks.append(peak)
        idle.append(row.count('.'))
    check(len(seen)==16, 'missing jobs')
    return dict(stages=rows, max_live=peaks, idle_slots=idle, idle_share=idle[0]/len(rows[0]))


def checked_rows(raw, full=True):
    step=raw['step']
    check(step['weights']==step['gradients']==148096 and step['valid']==60, 'step')
    check(step['optimizer_entries_before_step']==step['state_tensors_after_step']==0,'SGD state')
    check(isfinite(step['loss']), 'loss')
    check(len(raw['serial_ns'])==10 and all(t>0 for t in raw['serial_ns']), 'serial')
    check(raw['median_serial_ns']==median(raw['serial_ns']), 'serial median')
    for key,variant in raw['variants'].items():
        if 'unsupported' in variant:
            check(key.startswith('bf16'), 'missing fp32')
            continue
        check(isfinite(variant['loss']) and isfinite(variant['grad_delta']), key)
        check(variant['block_calls']==(4 if key.endswith('1') else 2), 'calls')
        if key.startswith('fp32'):
            check(variant['grad_delta']<=LIMIT, 'recompute')
    check(set(raw['variants'])=={'fp32_0','fp32_1','bf16_autocast_0','bf16_autocast_1'}, 'variants')
    for key, (d,t,p) in LAYOUT.items():
        if not full and key in ('both','triple') and key not in raw:
            continue
        case=raw[key]
        check([case[k] for k in ('dp','tp','pp')]==[d,t,p], key+' dims')
        check(case['fault']=={'mean_fault':'mean','qkv_fault':'qkv'}.get(key,'none'),key+' fault')
        ranks=case['ranks']
        check(len(ranks)==d*t*p, key+' size')
        for i,r in enumerate(ranks):
            stage = i//(d*t)
            row = (i//t)%d
            check(r['rank']==i and r['coords']==[stage,row,i%t],key+' coords')
            check(r['local_valid']==([29,31][row] if d==2 else 60),key+' valid')
            check(r['stage_send_bytes']==(8192//d if p==2 else 0),key+' send')
            check(r['shard_count']==([7,8][stage] if p==2 else 15),key+' count')
            sizes=[10240+64+8192//t,10240+96+8192//t]
            check(r['shard_elements']==(sizes[stage] if p==2 else sum(sizes))//d,key+' shards')
            check(len(r['times_ns'])==(10 if key=='dp' else 0)
                  and all(isfinite(x) and x>0 for x in r['times_ns']),key+' time')
        for field in ('grad_error','update_error'):
            vals=[r[field] for r in ranks]
            check(all(isfinite(x) and x>=0 for x in vals), key+' finite')
            check(case[field]==max(vals) and (max(vals)<=LIMIT)==(case['fault']=='none'),key+' '+field)
    slow=[max(pair) for pair in zip(*(r['times_ns'] for r in raw['dp']['ranks']))]
    check(median(slow)==raw['dp']['median_slowest_ns'],'dp median')
    return slow


def records(raw):
    slow=checked_rows(raw)
    def errors(key):
        return {k:raw[key][k] for k in ('grad_error','update_error')}
    def ranks(key, *fields):
        return [[r['rank']]+[r[f] for f in fields] for r in raw[key]['ranks']]
    def compare(key):
        return dict(columns=['rank','coords_pp_dp_tp','local_valid','shard_elements','stage_send_bytes'],
                    members=ranks(key,'coords','local_valid','shard_elements','stage_send_bytes'),
                    **errors(key))
    groups=[20512,8256,8256]
    v1=raw['median_serial_ns']
    v2=raw['dp']['median_slowest_ns']
    return {str(n):x for n,x in {
        821:dict(scope='CPU 单线程，无动量 SGD，合成输入 8×8，前 3 步预热另计',torch=raw['version'],
                 weight_sha256=WEIGHTS,step=raw['step'],serial_ns=raw['serial_ns'],median_ns=v1),
        822:dict(scope='本机 Gloo 四进程，坐标依次是阶段、数据、张量',dp=[[0,2],[1,3]],tp=[[0,1],[2,3]],
                 columns=['rank','coords','valid'],members=ranks('both','coords','local_valid')),
        823:dict(scope='CPU 手写逐参数分片，CUDA 原生 FSDP2 待测',embedding_local=[160,32],
                 columns=['rank','tensor_count','elements'],members=ranks('dp','shard_count','shard_elements')),
        824:dict(scope='按 CPU 循环逐参数计数，求和后分摊，非抓包',per_rank_per_step=dict(
                 all_gather=15,reduce_to_owner=30), example_grad_shards=[[2,4],[6,8]]),
        825:dict(scope='CPU 单步绝对误差，先求有效标签总数再归一化',valid=[29,31],limit=LIMIT,
                 dp=errors('dp'),fault_local_mean=errors('mean_fault')),
        826:dict(scope='两路纸面预算，FP32 全部重新分片，无填充',plans=[group_plan(g,[False]*len(g))
                 for g in [[37024],groups,[10240,8256,8256,10240,32]]]),
        827:dict(scope='示范时间线，计算 7、通信 5，无带宽竞争',
                 start_wait=[[n,max(0,n+5-7)] for n in [0,3,6,7]],prefetch_gpu_trace=None),
        828:dict(scope='每人逻辑接收字节估算，非显卡峰值，不含梯度',release=group_plan(groups,[False]*3),
                 default=group_plan(groups,[True,False,False]),keep=group_plan(groups,[True]*3),gpu_peak=None),
        829:dict(scope='本机 CPU 自动混合精度，后缀 1 表示开重算，差值参照普通 FP32',
                 variants=raw['variants']),
        830:dict(scope='假设读数，显卡峰值待测',columns=['阶段','当前值','段内峰值'],
                 exercise=[['前向',71,78],['反向',58,93],['更新',61,67]],cuda=None),
        831:dict(scope='CPU 两路张量分工，投影行按 Q、K、V 排列',correct_rows=[16,16,16],
                 fault_rows=[32,16,0],tp=errors('tp'),fault=errors('qkv_fault')),
        832:dict(scope='按 CPU 实现计算，省去的冗余接收量按假设布局对照，非抓包',
                 tp_per_rank_forward_sums=4,tp_per_rank_backward_sums=4,avoided_rx_per_rank=16384),
        833:dict(scope='CPU 两阶段两微批，单向每条 4096 字节，分阶段记录',**compare('pp')),
        834:dict(scope='CPU 两阶段梯度与整批单进程参考比较',columns=['rank','grad_error','update_error'],
                 per_rank=ranks('pp','grad_error','update_error'),example_correct=1392,example_fault=960),
        835:dict(scope='两阶段排程推演，末项另引论文表四，两者不可混用',
                 flush=schedule([s.split() for s in ('F0 F1 F2 F3 . . B3 B2 B1 B0','. F0 F1 F2 F3 B3 B2 B1 B0 .')]),
                 alternating=schedule([s.split() for s in ('F0 F1 . B0 F2 B1 F3 B2 . B3','. F0 B0 F1 B1 F2 B2 F3 B3 .')]),
                 paper_table4=dict(source=PAPER,devices=512,per_gpu_tokens_s=[100,130],memory_gib=[78.0,80.3])),
        836:dict(scope='CPU 实际坐标，跨主机规划没有实测',rank5_partners=dict(tp=4,dp=7,pp=1),
                 columns=['rank','coords_pp_dp_tp'],members=ranks('triple','coords')),
        837:dict(scope='CPU 四进程，矩阵分工，其余在张量组复制',tp_matrices=16384,replicated=20640,
                 **compare('both')),
        838:dict(scope='CPU 八进程，消息量按已发送张量大小记录',samples=8,micro_valid=[[13,16],[16,15]],
                 **compare('triple')),
        839:dict(cpu=dict(scope='固定全局 60 个有效标签，单进程对手写两进程，短时采样',
                 serial_ns=v1,dp_slowest_ns=slow,median_dp_ns=v2,labels_s=[60e9/v1,60e9/v2],
                 **strong(v1,v2,2)),paper=dict(source=PAPER,tables=[1,2],scope='公开弱扩展，每卡本地批量 2',
                 gpus=[8,128],batch=[16,256],base=weak(6258,5645),compile=weak(6674,7168),
                 compile_float8=weak(9409,9319))),
        840:dict(scope='CPU 五种分工及两种故障，目标 GPU 待测',limit=LIMIT,layouts={k:errors(k) for k in LAYOUT},
                 cuda_fixed_batch=None,decision='保留 CPU 核对通过的配置，目标机吞吐待测')
    }.items()}


def main():
    parser=argparse.ArgumentParser()
    cmd=parser.add_subparsers(dest='command',required=True)
    cmd.add_parser('show').add_argument('number',type=int,choices=range(821,841))
    cmd.add_parser('verify')
    cmd.add_parser('replay').add_argument('file',type=Path)
    args=parser.parse_args()
    if args.command=='show':
        print(json.dumps(read(ROOT/'results.json')[str(args.number)],indent=2,ensure_ascii=False))
        return
    check(sha256((ROOT/'weights.f32').read_bytes()).hexdigest()==WEIGHTS,'weights')
    if args.command=='replay':
        report=read(args.file)
        checked_rows(report,full=False)
        print('CPU cases checked:',[k for k in LAYOUT if k in report])
    else:
        check(records(read(ROOT/'cpu.json'))==read(ROOT/'results.json'),'results')
        print('OK: 20 records, 5 layouts, 2 injected faults, 2 schedules, timing and paper arithmetic')


if __name__=='__main__':
    main()
