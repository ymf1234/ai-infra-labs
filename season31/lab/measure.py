"""基于 PyTorch 2.2.2 的 CPU 样本。通过 lab.py run 启动。"""
from pathlib import Path
import json,math,os,platform,statistics,subprocess,sys,time
start_import=time.perf_counter_ns()
import torch
import_ms=(time.perf_counter_ns()-start_import)/1e6
from torch.profiler import profile,ProfilerActivity,record_function

def elapsed(t):
    return round((time.perf_counter_ns()-t)/1e6,4)

def configure():
    torch.manual_seed(31)
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.set_grad_enabled(False)

def inputs(batch=16):
    g=torch.Generator().manual_seed(31)
    w=torch.randn(32,4,generator=g)
    x=torch.randn(batch,32,generator=g)
    return x,w

def score(x,w):
    z=x @ w
    return (z*0.125 + 0.25).relu().square()

def copied(x,w):
    with record_function("input_clone"):
        t=x.clone()
    with record_function("compute_scores"):
        return score(t,w)

def timed(fn,x,w,runs=200):
    for _ in range(20):fn(x,w)
    times=[]
    for _ in range(runs):
        t=time.perf_counter_ns()
        fn(x,w)
        times.append(time.perf_counter_ns()-t)
    return {'calls':runs,'median_us':statistics.median(times)/1000,
            'p95_us':sorted(times)[math.ceil(.95*runs)-1]/1000,'ns':times}

def small(r):
    return {k:v for k,v in r.items() if k!='ns'}

def error(ref,y):
    return dict(max_abs=float((ref-y).abs().max()),labels_ok=int((ref.argmax(1)==y.argmax(1)).sum()),
                rows=ref.shape[0],close=bool(torch.allclose(y,ref,rtol=1e-5,atol=1e-6)))

def profile_input(r,x,w,out):
    for _ in range(5):copied(x,w)
    with profile(activities=[ProfilerActivity.CPU],record_shapes=True) as p:
        for _ in range(8):
            a=copied(x,w)
    p.export_chrome_trace(str(out/'trace.json'))
    assert torch.equal(a,score(x,w))
    table=sorted([dict(name=e.key,calls=e.count,self_us=e.self_cpu_time_total,inclusive_us=e.cpu_time_total)
                 for e in p.key_averages() if e.key.startswith('aten::')],key=lambda v:-v['self_us'])
    r[603]={'mode':'copied','runs':8,'operators':table}
    events=json.loads((out/'trace.json').read_text())['traceEvents']
    spans=[ev for ev in events if ev.get('ph')=='X' and ev['name']=='input_clone']
    assert len(spans)==8
    first=spans[0]
    timeline=[dict(name=ev['name'],offset_us=round(ev['ts']-first['ts'],3),duration_us=ev['dur'])
             for ev in events if ev.get('ph')=='X' and ev.get('tid')==first['tid'] and ev['ts']>=first['ts']
             and ev['ts']+ev['dur']<=first['ts']+first['dur']+.01]
    r[604]={'clone_windows':len(spans),'first_window':timeline,'copy_bytes_per_call':x.numel()*x.element_size()}
    with profile(activities=[ProfilerActivity.CPU]) as fixed:
        for _ in range(8):score(x,w)
    count=lambda prof,name:sum(e.count for e in prof.key_averages() if e.key==name)
    raw=timed(lambda a,b:score(a.clone(),b),x,w)
    good=timed(score,x,w)
    r[605]=dict(before=raw,after=good,clone_count=[count(p,'aten::clone'),count(fixed,'aten::clone')],
                biggest_self_us=table[0],output_equal=True)

def compile_cpu(r,x,w):
    torch._inductor.metrics.reset()
    plain=score(x,w)
    began=time.perf_counter_ns()
    compiled=torch.compile(score,backend="inductor",fullgraph=True,dynamic=False)
    wrap=elapsed(began)
    t=time.perf_counter_ns()
    y=compiled(x,w)
    first=elapsed(t)
    r[606]=dict(backend='inductor',wrap_ms=wrap,first_ms=first,shape=list(y.shape),**error(plain,y))
    assert r[606]['close']
    kernels=torch._inductor.metrics.generated_kernel_count
    cmp=timed(compiled,x,w)
    orig=timed(score,x,w)
    saving=orig['median_us']-cmp['median_us']
    extra=(wrap+first)*1000-orig['median_us']
    r[607]=dict(eager=orig,compiled=cmp,first_extra_us=round(extra,4),saved_us=round(saving,4),
                amortize_after_first=max(0,math.ceil(extra/saving)) if saving>0 else None)
    kernels_dir=Path(os.environ['TORCHINDUCTOR_CACHE_DIR'])
    generated=[]
    for p in kernels_dir.rglob("*.py"):
        text=p.read_text()
        for line in text.splitlines():
            if 'cpp_fused_' in line and 'async_compile' in line:
                generated.append(line.split('=')[0].strip())
    explanation=torch._dynamo.explain(score)(x,w)
    ops=[str(node.target) if isinstance(node.target,str) else getattr(node.target,'__name__','operator')
          for node in explanation.graphs[0].graph.nodes if node.op in ['call_function','call_method']]
    r[608]=dict(captured_ops=ops,graphs=explanation.graph_count,generated_cpp_kernels=kernels,fused_names=sorted(set(generated)))
    u=x.T.contiguous().T
    assert torch.equal(u,x) and not u.is_contiguous()
    r[609]=dict(shape=list(x.shape),strides=[list(x.stride()),list(u.stride())],
                contiguous=small(timed(score,x,w)),strided=small(timed(score,u,w)),
                convert_inside=small(timed(lambda a,b:score(a.contiguous(),b),u,w)),**error(plain,score(u,w)))
    r[610]=[]
    for n in (1,16,128,1024):
        row,weights=inputs(n)
        actual=compiled(row,weights)
        a=timed(score,row,weights);b=timed(compiled,row,weights)
        r[610].append(dict(batch=n,eager=small(a),compiled=small(b),
                       **error(score(row,weights),actual)))
    r[619]=dict(batch=16,atol=1e-6,rtol=1e-5,eager=small(orig),compiled=small(cmp),**error(plain,y))

def branch(x):
    y=x+1
    if y.sum()>0:
        return y.relu()
    return -y

def select(x):
    y=x+1
    return torch.where(y.sum()>0,y.relu(),-y)

def extract(x):
    return x + x.sum().item()

def retain(x):
    return x + x.sum()

def summary(fn,x):
    torch._dynamo.reset()
    info=torch._dynamo.explain(fn)(x)
    return dict(graphs=info.graph_count,breaks=info.graph_break_count,
                reasons=[dict(cause=str(v.reason).splitlines()[0][:85],
                    locations=[dict(function=f.name,line=f.lineno) for f in v.user_stack
                               if Path(f.filename).name=='measure.py']) for v in info.break_reasons])

def inspection(r,x,w):
    cases=[torch.full_like(x,v) for v in (-2.,-1.,1.)]
    r[611]=dict(branch=summary(branch,x),where=summary(select,x),equal=[torch.equal(branch(v),select(v)) for v in cases])
    r[612]=dict(trace=r[611]['branch']['reasons'],strict='no exception')
    try:torch.compile(branch,backend='eager',fullgraph=True)(x)
    except Exception as exc:
        r[612]['strict']=type(exc).__name__
    assert r[612]['strict']!='no exception'
    r[613]=dict(extract=summary(extract,x),retain=summary(retain,x),equal=torch.allclose(extract(x),retain(x)))
    def count(mode,shapes):
        torch._dynamo.reset()
        observed=[]
        def record(gm,args):
            observed.append(len(list(gm.graph.nodes)))
            return gm.forward
        fn=torch.compile(score,backend=record,dynamic=mode,fullgraph=True)
        cumulative=[]
        for n in shapes:
            a,b=inputs(n)
            assert torch.allclose(fn(a,b),score(a,b))
            cumulative.append(len(observed))
        return dict(shapes=shapes,cumulative=cumulative,captures=len(observed))
    dims=[2,4,2,6,8,3,4,5]
    r[614]=count(False,dims)
    padded=[4 if v<=4 else 8 for v in dims]
    matches=[]
    for n,m in zip(dims,padded):
        a,b=inputs(n);added=torch.nn.functional.pad(a,(0,0,0,m-n))
        matches.append(torch.allclose(score(a,b),score(added,b)[:n],rtol=1e-5,atol=1e-6))
    r[615]=dict(dynamic=count(True,dims),bucket=count(False,padded),rows=sum(dims),padded_rows=sum(padded),
                unpadded_match=matches)
    selected=[]
    shapes=[16,1,16,7,16,256]
    torch._dynamo.reset()
    warm=torch.compile(score,backend='inductor',dynamic=False,fullgraph=True)
    warm(x,w)
    for n in shapes:
        a,b=inputs(n)
        mode='inductor' if n==16 else 'eager'
        out=(warm if n==16 else score)(a,b)
        selected.append(dict(batch=n,path=mode,**error(score(a,b),out)))
    r[618]=selected

def snapshot():
    return {p.name:(p.stat().st_mtime_ns,p.stat().st_size) for p in Path(os.environ['TORCHINDUCTOR_CACHE_DIR']).rglob("*.so")}

def worker():
    configure()
    x,w=inputs()
    expected=score(x,w)
    before=snapshot();t=time.perf_counter_ns()
    result=torch.compile(score,backend='inductor',fullgraph=True,dynamic=False)(x,w)
    total=elapsed(t);after=snapshot()
    print(json.dumps(dict(warmup_ms=total,binaries_before=len(before),binaries_after=len(after),
            reused=sum(before.get(k)==v for k,v in after.items()),**error(expected,result))))

def main(out):
    configure()
    r={}
    t=time.perf_counter_ns();x,w=inputs();init=elapsed(t)
    t=time.perf_counter_ns();plain=score(x,w);first=elapsed(t)
    r[601]=dict(torch=torch.__version__,python=platform.python_version(),os=platform.system(),cpu=platform.machine(),
                seed=31,threads=torch.get_num_threads(),inter_op=torch.get_num_interop_threads(),grad=torch.is_grad_enabled(),
                shape=list(x.shape),dtype=str(x.dtype),weights=list(w.shape),logits=list(plain.shape),labels=plain.argmax(1).tolist())
    r[602]=dict(torch_import_ms=round(import_ms,3),construct_ms=init,first_eager_ms=first,steady=timed(score,x,w))
    def checkpoint():
        path=out/'results.json'
        path.write_text(json.dumps({str(i):r[i] for i in sorted(r)},ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
        print('完成课号',sorted(r),flush=True)
    profile_input(r,x,w,out);checkpoint()
    import torch._inductor.metrics as metrics
    compile_cpu(r,x,w);checkpoint()
    inspection(r,x,w);checkpoint()
    def launch(name):
        env=dict(os.environ,TORCHINDUCTOR_CACHE_DIR=str(out/name))
        t=time.perf_counter_ns()
        result=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'worker'],
                              env=env,text=True,capture_output=True,timeout=240)
        if result.returncode:raise RuntimeError(result.stderr[-1200:])
        report=json.loads(result.stdout.splitlines()[-1])
        return dict(wall_ms=elapsed(t),**report)
    # Separate CPU workers, sequential so that their warmup intervals do not overlap.
    cold1=launch('cache-a');cold2=launch('cache-b');reuse=launch('cache-a')
    r[616]=dict(workers=[cold1,cold2],sum_ms=round(cold1['warmup_ms']+cold2['warmup_ms'],4))
    r[617]=dict(first=cold1,next=reuse,
                difference_ms=round(cold1['warmup_ms']-reuse['warmup_ms'],4))
    limit=r[619]['eager']['p95_us']
    checks={'scores':r[619]['close'],'labels':r[619]['labels_ok']==16,
            'median':r[607]['saved_us']>0,'tail':r[619]['compiled']['p95_us']<=limit,
            'budget':r[607]['amortize_after_first'] is not None and r[607]['amortize_after_first']<=10000}
    r[620]=dict(expected_after_first=10000,batch=16,reference_p95_us=limit,checks=checks,
                teaching_decision='inductor' if all(checks.values()) else 'eager')
    assert sorted(r)==list(range(601,621))
    checkpoint()

if __name__=='__main__':
    if sys.argv[1]=='worker':worker()
    else:main(Path(sys.argv[1]))
