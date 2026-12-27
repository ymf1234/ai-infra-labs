"""每格独立的标准库演算。与相应课号的五个笔记本单元对应。"""

# 741 · 认准报告里的设备
def step_741_1():
    gpu="V100-SXM2-32GB"
    driver="455.23.05"
    cuda="11.1"
    print(gpu,driver,cuda)


# 741 · 查验另一份原始报告
def step_741_2():
    samples=["V100-SXM2-32GB",
             "RTX A6000"]
    print(len(set(samples)))
    print(samples[0]==samples[1])


# 741 · 分开上限和读数
def step_741_3():
    limit,draw=250,180
    print(limit-draw)
    print(round(draw/limit,2))


# 741 · 保住缺失的字段
def step_741_4():
    fields=["250","N/A","180"]
    for v in fields:
        w=None if v=="N/A" else int(v)
        print(w)


# 741 · 比较采样前后条件
def step_741_5():
    a=dict(card="A",driver="D1",cap=250)
    b=dict(card="A",driver="D1",cap=220)
    print([k for k in a if a[k]!=b[k]])


# 742 · 从一组能手算的输入开始
def step_742_1():
    x=[-2,-1,0,1]
    w=[2]*4
    b=[1]*4
    y=[a*c+d for a,c,d in zip(x,w,b)]
    print(y)


# 742 · 检查形状和精度
def step_742_2():
    for rows,cols,size in [(1,8,4),
                        (2,4,4),(1,8,2)]:
        print(rows,cols,rows*cols*size)


# 742 · 发现布局差异
def step_742_3():
    a=list(range(8))
    b=a[::2]
    print(b)
    print([i*4 for i in range(0,8,2)])


# 742 · 给输入留一个摘要
def step_742_4():
    import hashlib,struct
    for x in [(1,2,3),(1,3,2)]:
        buf=struct.pack("<3f",*x)
        print(hashlib.sha256(buf).hexdigest()[:8])


# 742 · 固定一次请求的边界
def step_742_5():
    a=("fp32",1,"host","out")
    b=("fp32",1,"host","device")
    keys=["类型","批量","起点","终点"]
    for k,l,r in zip(keys,a,b):
        if l!=r: print(k,l,r)


# 743 · 预先约定热身轮数
def step_743_1():
    ms=[40,19,11,8,9,8,8,10]
    warm=3
    print(ms[:warm])
    print(ms[warm:])


# 743 · 用相邻窗口检查漂移
def step_743_2():
    from statistics import median
    x=[12,11,10,9,8,8]
    a,b=median(x[:3]),median(x[3:])
    print(a,b,abs(b-a)/a>0.1)


# 743 · 保留长尾样本
def step_743_3():
    from statistics import median,mean
    from math import ceil
    x=[8,9,8,8,42]
    p=sorted(x)[ceil(.95*len(x))-1]
    print(median(x),mean(x),p)


# 743 · 交错安排两种版本
def step_743_4():
    order=["AB","BA"]*2
    for i,pair in enumerate(order,1):
        print(i,pair)
    print(sum(p[0]=="A" for p in order))


# 743 · 逐对记录慢下来的轮次
def step_743_5():
    a=[10,12,11,13]
    b=[9,10,14,10]
    d=[x-y for x,y in zip(a,b)]
    print(d)
    print(sum(v>0 for v in d))


# 744 · 从异步提交画起
def step_744_1():
    begin,returned=0,2
    gpu_start,gpu_end=4,9
    ready=10
    print(returned-begin,gpu_end-gpu_start)
    print(ready-begin)


# 744 · 防止上一次工作混入
def step_744_2():
    previous_end=7
    work=4
    for start in [0,7]:
        finish=max(start,previous_end)+work
        print(finish-start)


# 744 · 用事件量同一条流
def step_744_3():
    events_ms=[1.00,1.25,1.70,2.00]
    parts=[round(b-a,2) for a,b in
           zip(events_ms,events_ms[1:])]
    print(parts,round(sum(parts),2))


# 744 · 核对公开测量单位
def step_744_4():
    steps,kernels=1000,20
    wall_us,gpu_us=9.6,2.9
    calls=steps*kernels
    print(calls,wall_us*calls/1000)
    print(round(wall_us-gpu_us,1))


# 744 · 避开重叠求和的陷阱
def step_744_5():
    cpu_wait=(2,10)
    gpu=(4,9)
    a,b=cpu_wait
    c,d=gpu
    overlap=max(0,min(b,d)-max(a,c))
    print(b-a+d-c,overlap,b-a+d-c-overlap)


# 745 · 先约定标签的含义
def step_745_1():
    rows=[("h2d","上传"),("compute","计算"),
          ("d2h","回传")]
    for key,name in rows: print(key,name)


# 745 · 给一次推理加外层范围
def step_745_2():
    stack=[]
    for op in ["request","h2d","-","compute",
               "-","d2h","-","-"]:
        if op=="-": stack.pop()
        else: stack.append(op)
        print(len(stack),end=".")
    print()


# 745 · 识别顺序错误
def step_745_3():
    stack=["request","compute"]
    closing="request"
    print(stack[-1])
    print(stack[-1]==closing)


# 745 · 检查异常退出
def step_745_4():
    stack=["request"]
    try:
        stack.append("compute")
        raise ValueError("bad")
    except ValueError: pass
    finally: stack.pop()
    print(stack)


# 745 · 对照主机和设备轨道
def step_745_5():
    host=(1,3)
    kernel=(4,8)
    print(host[1]-host[0])
    print(kernel[1]-kernel[0])
    print(kernel[0]>=host[1])


# 746 · 先分清文件和内容
def step_746_1():
    name="nvtx_gemm.nsys-rep"
    size=209142
    print(name.endswith(".nsys-rep"))
    print(round(size/1024,2))


# 746 · 把采集命令拆成三段
def step_746_2():
    tool=["nsys","profile"]
    flags=["--trace=cuda,nvtx","--sample=none"]
    app=["python3","target.py","trace","base"]
    print(" ".join(tool+flags))
    print(" ".join(app))


# 746 · 圈定一条完整请求
def step_746_3():
    spans=[("warm",0,50),("request",50,170),
           ("check",170,210)]
    for name,a,b in spans:
        if name=="request": print(a,b,b-a)


# 746 · 把设备活动按顺序抄出
def step_746_4():
    rows=[("up",10,26),("up",26,42),
          ("mul",47,55),("add",67,75),
          ("down",80,96)]
    for k,a,b in rows: print(k,b-a)


# 746 · 检查被截断的记录
def step_746_5():
    events=[("up",42),("mul",55),
            ("add",75),("down",96)]
    for end in [90,120]:
        done=[k for k,t in events if t<=end]
        print(end,"down" in done)


# 747 · 沿单流顺序找空档
def step_747_1():
    rows=[(10,26),(26,42),(47,55),
          (67,75),(80,96)]
    edges=[0]+[b for a,b in rows]
    starts=[a for a,b in rows]+[120]
    print([a-b for a,b in zip(starts,edges)])


# 747 · 加上另一条流
def step_747_2():
    gap=(55,67)
    other=(58,65)
    a,b=gap
    c,d=other
    cover=max(0,min(b,d)-max(a,c))
    print(cover,b-a-cover)


# 747 · 合并重叠和嵌套
def step_747_3():
    rows=[(10,26),(15,20),(22,42),(47,55)]
    right=busy=0
    for a,b in sorted(rows):
        busy+=max(0,b-max(a,right))
        right=max(right,b)
    print(busy)


# 747 · 裁掉窗口以外的部分
def step_747_4():
    rows=[(-8,10),(104,134),(130,141)]
    for a,b in rows:
        start=max(a,0)
        end=min(b,120)
        print(max(0,end-start))


# 747 · 给覆盖率写清范围
def step_747_5():
    length=120
    work=16+16+8+8+16
    for extra in [0,7]:
        free=length-work-extra
        print(free,round(100*free/length,1))


# 748 · 数清搬运的方向
def step_748_1():
    sizes=[("up",131072),("up",131072),
           ("down",131072)]
    for key in ["up","down"]:
        print(key,sum(v for k,v in sizes
                      if k==key))


# 748 · 统一字节和秒
def step_748_2():
    size=131072
    us=16
    seconds=us/1_000_000
    print(round(size/seconds/1e9,3))
    print(round(size/seconds/2**30,3))


# 748 · 对照真实方向差异
def step_748_3():
    size=32_000_000
    for rate in [12.4,13.2]:
        print(round(size/rate/1e6,3))


# 748 · 找到真正的等待者
def step_748_4():
    ready=42
    start=47
    previous=39
    print(max(ready,previous))
    print(start-max(ready,previous))


# 748 · 画出重叠的上限
def step_748_5():
    copy,compute=16,24
    serial=copy+compute
    ideal=max(copy,compute)
    print(serial,ideal,serial-ideal)


# 749 · 从单次看向累计
def step_749_1():
    rows={"big":[46],"small":[3]*20}
    for name,x in rows.items():
        print(name,len(x),max(x),sum(x))


# 749 · 查同步放在哪里
def step_749_2():
    steps,calls=1000,20
    sync_each=steps*calls
    sync_step=steps
    print(sync_each,sync_step)
    print(sync_each-sync_step)


# 749 · 把收益分成两次比较
def step_749_3():
    each,step,graph=9.6,3.8,3.4
    for a,b in [(each,step),(step,graph)]:
        print(round(a-b,1),round(a/b,2))


# 749 · 摊开一次性构建成本
def step_749_4():
    setup_us=400
    for steps in [1,10,1000]:
        print(steps,setup_us/(20*steps))


# 749 · 区分提交和融合
def step_749_5():
    nodes=20
    print("逐个",nodes,nodes)
    print("整图",1,nodes)
    print("假设融合",1,1)


# 750 · 写一条可追溯的记录
def step_750_1():
    report=dict(case="T1",source="教学",
                window_us=120,device="示例卡")
    need=["case","source","window_us","run"]
    print([k for k in need if k not in report])


# 750 · 把时间账逐项对齐
def step_750_2():
    parts={"传输":48,"计算":16,"空白":56}
    for name,t in parts.items():
        print(name,round(t/120*100,1))
    print(sum(parts.values())==120)


# 750 · 为同一现象保留反例
def step_750_3():
    events=[("x",1),("x",1)]
    other=[("x",1),("x",2)]
    for rows in [events,other]:
        print(rows[0]==rows[1])


# 750 · 估计值得投入多少
def step_750_4():
    total=120
    for saved in [0,8,16]:
        after=total-saved
        print(after,round(total/after,3))


# 750 · 写出可以推翻的建议
def step_750_5():
    criteria={"结果一致":True,
              "上传少一次":True,
              "未跟踪复测更快":False}
    print([k for k,v in criteria.items() if not v])
    print(all(criteria.values()))


# 751 · 统一微秒和毫秒
def step_751_1():
    average_ms=5.22
    gemm_us=220
    gemm_ms=gemm_us/1000
    print(gemm_ms)
    print(round(average_ms/gemm_ms,1))


# 751 · 给收益设一个条件
def step_751_2():
    a,b=5.22,0.22
    old=a+b
    for saved in [b/2,a/10]:
        print(round(saved,3),
              round(old/(old-saved),3))


# 751 · 排除并行掩盖
def step_751_3():
    def finish(left,right):
        return max(left,right)
    print(finish(8,12))
    print(finish(4,12))
    print(finish(8,9))


# 751 · 限定要采集的调用
def step_751_4():
    calls=[("warm","mul"),("compute","mul"),
           ("compute","add"),("check","add")]
    keep=[k for phase,k in calls
          if phase=="compute"]
    print(keep,keep[:1])


# 751 · 识别分析器的额外工作
def step_751_5():
    needed=["访存","指令","停顿"]
    passes=[["访存","指令"],["停顿"]]
    print(len(passes))
    print(sorted(sum(passes,[]))==sorted(needed))


# 752 · 先约定运算次数
def step_752_1():
    n=1024
    mul=n
    add=n
    print(mul+add)
    print(2*n)


# 752 · 算一遍理想数据量
def step_752_2():
    n=1024
    reads,writes=3*n,n
    size=(reads+writes)*4
    print(size,2*n/size)


# 752 · 画出两条限制线
def step_752_3():
    peak,bw=8000,400
    for intensity in [0.125,4,20,32]:
        mem=bw*intensity
        print(intensity,mem,min(peak,mem))


# 752 · 移动屋顶线的交点
def step_752_4():
    peak=8000
    for bw in [400,800]:
        ridge=peak/bw
        print(ridge,min(peak,bw*12))


# 752 · 检查离上限还有多远
def step_752_5():
    work,traffic=2e9,1e9
    ms=5
    actual=work/(ms/1000)/1e9
    roof=min(8000,400*work/traffic)
    print(actual,roof,actual/roof)


# 753 · 从输入形状算逻辑字节
def step_753_1():
    items=1024**3
    size=items*4
    print(size)
    print(size/2**30,size/1e9)


# 753 · 复算作者的有效速率
def step_753_2():
    data=4*2**30
    ms=5.22
    rate=data/(ms/1000)/1e9
    print(round(rate,1))
    print(round(4/(ms/1000),1))


# 753 · 不要误用带宽测试
def step_753_3():
    copy=739.2
    read=4*2**30/.00522/1e9
    print(round(read/copy,3))
    print(read>copy)


# 753 · 对照公开报告的扇区数
def step_753_4():
    dram=134226156
    miss=134225588
    print(dram-miss)
    print(round(dram/miss,6))


# 753 · 画出跨步访问的代价
def step_753_5():
    for stride in [4,8,32]:
        addresses=[i*stride for i in range(8)]
        sectors={a//32 for a in addresses}
        moved=32*len(sectors)
        print(stride,moved,32/moved)


# 754 · 用四个周期理解就绪
def step_754_1():
    ready=[[0],[],[1,2],[]]
    print([len(r) for r in ready])
    print(sum(not r for r in ready))


# 754 · 读调度器给出的平均数
def step_754_2():
    active,eligible=3.99,0.09
    cycles=14.0
    print(round(eligible/active,3))
    print(round(1/cycles,3))


# 754 · 把等待还原到原分母
def step_754_3():
    wait,total=51.5,55.9
    print(round(100*wait/total,1))
    print(round(total-wait,1))


# 754 · 沿数据依赖向前查
def step_754_4():
    ops=[("load","r1","x"),
         ("load","r2","w"),
         ("mul","r3","r1")]
    need=ops[-1][2]
    print([src for op,r,src in ops[:2]
           if r==need])


# 754 · 核对另一种等待
def step_754_5():
    args=[32768,16384]
    print(args[0]==args[1])
    print(round(100*23.5/39.3,1))


# 755 · 先读清楚占用率
def step_755_1():
    theory,actual=100.0,33.2
    blocks,units=64,84
    print(round(theory-actual,1))
    print(units-blocks)


# 755 · 按每个线程计算资源
def step_755_2():
    pool=65536
    threads=256
    for regs in [64,48,32]:
        per=threads*regs
        print(per,pool//per)


# 755 · 取所有约束的最小值
def step_755_3():
    for by_reg in [4,5,8]:
        by_shared=4
        by_warp=6
        print(min(by_reg,by_shared,by_warp))


# 755 · 回到真实的多重限制
def step_755_4():
    limits=["registers","shared","warps"]
    print(len(limits))
    print([k for k in limits
           if k!="registers"])


# 755 · 检查节省与代价
def step_755_5():
    before=(64,0,80)
    after=(40,12,89)
    for r,spill,us in [before,after]:
        print(r,spill,us)
    print(after[2]<before[2])


# 756 · 从最后一次读取往前找
def step_756_1():
    ops=[("copy","x","a"),("copy","x","b"),
         ("mul","b","u"),("add","u","y")]
    reads=[src for op,src,dst in ops]
    for op,src,dst in ops[:2]:
        print(dst,dst in reads)


# 756 · 先核对数学结果
def step_756_2():
    x=[-2,-1,0,1]
    a,b=x.copy(),x.copy()
    base=[2*v+1 for v in b]
    reuse=[2*v+1 for v in x.copy()]
    print(base,reuse==base)


# 756 · 构造一次过期复用
def step_756_3():
    x=[1,2,3]
    first=x.copy()
    x[1]=9
    second=x.copy()
    print([i for i in range(len(x))
           if first[i]!=second[i]])


# 756 · 计算可验证的字节差
def step_756_4():
    n=32768
    s=n*4
    for copies in [2,1]:
        print(copies*s,(copies+1)*s)
    print(s)


# 756 · 分开检查条数与延迟
def step_756_5():
    a=[120,122,119,121]
    b=[114,119,123,117]
    d=[x-y for x,y in zip(a,b)]
    print(d,sum(v>0 for v in d))


# 757 · 复算一份融合对照
def step_757_1():
    first,second=2.28,1.23
    fused=1.18
    old=first+second
    print(round(old,2),round(old/fused,2))
    print(round(100*(1-fused/old),1))


# 757 · 找出消失的中间数组
def step_757_2():
    n=8
    x=[-1,2,-3,4]*2
    temp=[abs(v) for v in x]
    print(sum(temp),sum(abs(v) for v in x))
    print(3*n,n)


# 757 · 换到自己的校准层
def step_757_3():
    x=[-2,-1,0,1]
    w=[2]*4
    b=[1]*4
    t=[v*r for v,r in zip(x,w)]
    a=[u+d for u,d in zip(t,b)]
    c=[d+v*r for v,r,d in zip(x,w,b)]
    print(a,c,a==c)


# 757 · 把字节预算重新做一遍
def step_757_4():
    n=32768
    split=n*4*6
    fused=n*4*4
    print(split,fused,split-fused)
    print(round(split/fused,2))


# 757 · 确认工具里真的少了启动
def step_757_5():
    rows=[("reuse",["mul","add"]),
          ("candidate",["mul_add"])]
    for run,names in rows:
        print(run,len(names))
    print(len(rows[0][1])-len(rows[1][1]))


# 758 · 先看长度再逐项核对
def step_758_1():
    ref=[1,2,3]
    for got in [[2,1,3],[1,2]]:
        pairs=list(zip(ref,got))
        print(len(ref)==len(got),
              all(a==b for a,b in pairs))


# 758 · 理解舍入位置
def step_758_2():
    import struct
    def f(x):
        raw=struct.pack("f",x)
        return struct.unpack("f",raw)[0]
    a,b,c=4097.,4097.,-16785408.
    print(f(f(a*b)+c),f(a*b+c))


# 758 · 定义逐项误差界限
def step_758_3():
    atol,rtol=1e-6,1e-5
    for ref,got in [(0,1e-7),(100,100.0005),
                    (1,1.001)]:
        bound=atol+rtol*abs(ref)
        print(abs(got-ref)<=bound)


# 758 · 拦下非有限值
def step_758_4():
    from math import isfinite
    out=[1.,float("nan"),float("inf"),2.]
    bad=[i for i,x in enumerate(out)
         if not isfinite(x)]
    print(bad)
    print(abs(out[1]-1)>0.01)


# 758 · 把稳定性单列出来
def step_758_5():
    ref=[1.,2.]
    runs=[[1.,2.],[1.,2.000001],[1.,2.]]
    print([r==runs[0] for r in runs])
    print([max(abs(a-b) for a,b in zip(ref,r))
           <=1e-5 for r in runs])


# 759 · 挑选能暴露边界的长度
def step_759_1():
    sizes=[32768,32771,1048576]
    for n in sizes:
        print(n,n%256,n*4)


# 759 · 手算最后一个块
def step_759_2():
    n,k=32771,256
    floor=n//k
    ceil=(n+k-1)//k
    print(floor,ceil)
    print(n-floor*k,ceil*k-n)


# 759 · 让尾部错误必定可见
def step_759_3():
    n,k=11,4
    x=list(range(1,n+1))
    out=[None]*n
    for i in range(n//k*k): out[i]=2*x[i]+1
    print([i for i,v in enumerate(out)
           if v is None])


# 759 · 按长度分开看输赢
def step_759_4():
    rows=[("短",18,21),("常用",64,58),
          ("长",420,360)]
    for name,a,b in rows:
        print(name,a-b,round(a/b,2))


# 759 · 让流量结构参与决策
def step_759_5():
    gain=[-3,6,60]
    for counts in [[90,9,1],[10,50,40]]:
        total=sum(g*c for g,c in zip(gain,counts))
        print(total,total/sum(counts))


# 760 · 先拒绝一组无效对照
def step_760_1():
    p=("RTX A6000","pinned",32768)
    t=("RTX A6000","tiled",16384)
    keys=["显卡","程序","参数"]
    print([k for k,a,b in zip(keys,p,t)
           if a!=b])


# 760 · 复原一对同负载测量
def step_760_2():
    calls=1000*20
    before,after=9.6,3.8
    print([round(v*calls/1000,1)
           for v in [before,after]])
    print(round(before/after,2))
    print(round(100*(1-after/before),1))


# 760 · 隔离自己要测的两项改动
def step_760_3():
    paths={"base":(2,"分开"),
           "reuse":(1,"分开"),
           "fused":(1,"乘加")}
    for a,b in [("base","reuse"),
                ("reuse","fused")]:
        print(a,b,paths[a],paths[b])


# 760 · 安排目标机采集
def step_760_4():
    sizes=3
    comparisons=2
    pairs=20
    measured=sizes*comparisons*pairs*2
    print(measured)
    print(measured//sizes)


# 760 · 签下有边界的建议
def step_760_5():
    checks={"公开复算":True,"本地校验":True,
            "目标机计时":False,"设备轨道":False}
    missing=[k for k,v in checks.items() if not v]
    print(missing)
    print(all(checks.values()))

