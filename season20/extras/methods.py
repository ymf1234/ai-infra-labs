"""Small CPU references for lessons 390–394. Exact arithmetic, tiny matrices only."""
from fractions import Fraction as Q
from itertools import product


def dot(a,b):
    return sum((x*y for x,y in zip(a,b,strict=True)), Q())


def solve(a,b):
    """Solve the constrained normal equations by exact elimination; O(n^3) per step."""
    n = len(a)
    augmented = [list(map(Q,row))+[Q(v)] for row,v in zip(a,b,strict=True)]
    if not all(len(row)==n+1 for row in augmented):
        raise ValueError("要求方阵")
    for k in range(n):
        p = next((i for i in range(k,n) if augmented[i][k]), None)
        if p is None:
            raise ValueError("剩余列线性相关，请加入正阻尼或补充独立样本")
        augmented[k],augmented[p] = augmented[p],augmented[k]
        d = augmented[k][k]
        augmented[k] = [x/d for x in augmented[k]]
        for j in range(n):
            if j!=k:
                m = augmented[j][k]
                augmented[j] = [x-m*y for x,y in zip(augmented[j],augmented[k])]
    return [r[-1] for r in augmented]


def gram(x,damp=0):
    if not x or not x[0] or not all(len(r)==len(x[0]) for r in x) or damp < 0:
        raise ValueError("要求非空矩阵和非负阻尼")
    cols = list(zip(*x))
    return [[dot(a,b)+(Q(damp) if i==j else Q()) for j,b in enumerate(cols)]
            for i,a in enumerate(cols)]


def quantize(x,step=1):
    if step<=0:
        raise ValueError("要求正步长")
    return Q(step)*max(-7,min(7,round(Q(x)/Q(step))))


def compensate(w,x,order=None,step=1,damp=0):
    """One output row. After fixing a column, resolve all remaining continuous weights.

    This small oracle uses the original normal equations in each iteration, not
    the blocked inverse factorization of the optimized GPTQ implementation.
    """
    h = gram(x,damp)
    if len(h)!=len(w):
        raise ValueError("输入维度不符")
    if order is None:
        order = sorted(range(len(w)),key=lambda k:-h[k][k])
    if sorted(order)!=list(range(len(w))):
        raise ValueError("顺序必须是列索引的一次排列")
    base = [Q(t) for t in w]
    trial = base[:]
    trail = []
    for k,i in enumerate(order):
        before = trial[i]
        trial[i] = quantize(before,step)
        fixed,free = order[:k+1],order[k+1:]
        # Optimal correction on free coordinates solves H_FF delta = H_FK (w_K-q_K).
        rhs = [sum(h[j][a]*(base[a]-trial[a]) for a in fixed) for j in free]
        shift = solve([[h[j][a] for a in free] for j in free],rhs)
        for j,u in zip(free,shift):
            trial[j] = base[j]+u
        trail.append((i,before,tuple(trial)))
    return tuple(trial),trail


def loss(w,candidate,x):
    return sum((dot(w,row)-dot(candidate,row))**2 for row in x)


def exhaustive(w,x,step=1):
    if not 1<=len(w)<=3 or step<=0:
        raise ValueError("仅对一至三列的正步长网格穷举")
    return min((loss(w,q,x),q) for q in product([i*Q(step) for i in range(-7,8)],repeat=len(w)))


def scaled(w,r,t=None):
    """AWQ teaching variant from lesson 394. Two positive weights, one scale ratio."""
    if len(w)!=2 or min(w)<=0 or r<=0 or (t is not None and t<=0):
        raise ValueError("只处理两个正权重、正倍率和正上限")
    changed = [Q(w[0])*r,Q(w[1])]
    if t is not None:
        changed = [min(z,Q(t)) for z in changed]
    a,b = [quantize(z,max(changed)/7) for z in changed]
    return a/r,b


def search(w,cal,ratios,caps):
    def mse(q):
        return loss(w,q,cal)/len(cal)
    r = min(ratios,key=lambda value:mse(scaled(w,value)))
    t = min(caps,key=lambda value:mse(scaled(w,r,value)))
    return r,t,mse(scaled(w,r,t))


def main():
    x = [(2,1),(2,0)]
    w = [Q(3,8)]*2
    for order in ([0,1],[1,0]):
        q,path = compensate(w,x,order)
        print("列序", order, "写回", list(map(str,q)), "损失", loss(w,q,x))
        for i,before,result in path:
            print("  固定列",i,"连续目标",before,"当前状态",list(map(str,result)))
    print("两列离散最小损失",exhaustive(w,x)[0])
    w = (1,14)
    cal = [(16,1),(16,-1)]
    r,t,mse = search(w,cal,[1,3,15],[15,Q(29,2),14])
    q = scaled(w,r,t)
    print("倍率",r,"裁剪上限",t,"校准均方误差",mse)
    print("独立留出绝对误差",abs(dot(w,(1,20))-dot(q,(1,20))))


if __name__=="__main__":
    main()
