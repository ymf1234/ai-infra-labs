"""Train on CPU with a fixed teacher, then export to the standard library runner."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
from statistics import mean, stdev
import time

import torch
from torch import nn
import torch.nn.functional as F
import lab

torch.set_num_threads(1)
torch.use_deterministic_algorithms(True)
SEEDS = [11, 12, 13, 14, 15]
TEMP = 2
ALPHA = .6
STEPS = 50


def batch(rows):
    x = torch.tensor([lab.features(r['text']) for r in rows], dtype=torch.float32)
    y = torch.tensor([r['y'] for r in rows])
    return x, y


def network(seed, width):
    torch.manual_seed(seed)
    return nn.Sequential(nn.Linear(28, width), nn.Tanh(), nn.Linear(width, 4))


def components(z, y, teacher=None):
    ce = F.cross_entropy(z, y)
    if teacher is None:
        return ce, ce, z.new_tensor(0.)
    kl = F.kl_div(F.log_softmax(z/TEMP, dim=1), F.softmax(teacher/TEMP, dim=1),
                  reduction='batchmean')
    return (1-ALPHA)*ce+ALPHA*TEMP**2*kl, ce, kl


def fit(model, inputs, steps, target=None):
    """One optimizer step per full batch. A tensor is cached, a module is online."""
    x, y = inputs
    opt = torch.optim.Adam(model.parameters(), lr=.035)
    log = []
    start = time.perf_counter_ns()
    model.train()
    for i in range(steps):
        with torch.no_grad():
            t = target(x) if isinstance(target, nn.Module) else target
        loss, ce, kl = components(model(x), y, t)
        if i in {0, steps//2, steps-1}:
            log.append(dict(step=i+1, ce=ce.item(), kl=kl.item(), loss=loss.item()))
        opt.zero_grad()
        loss.backward()
        opt.step()
    ms = (time.perf_counter_ns()-start)/1e6
    return model.eval(), log, round(ms, 3)


@torch.no_grad()
def pp(model, x):
    return model(x).softmax(1).tolist()


def package(model):
    return dict(labels=lab.LABELS, features=lab.VOCAB, format='desk-tanh-1',
                layers=[w.detach().tolist() for w in model.parameters()])


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def cache_key(model, rows):
    return dict(teacher=digest(package(model)), data=digest(rows),
                labels=lab.LABELS, features=lab.VOCAB, representation='raw-logits-fp32')


def from_cache(cache, key):
    if cache['key'] != key or digest(cache['scores']) != cache['checksum']:
        raise ValueError('缓存与教师、数据顺序、列名或内容不一致')
    return torch.tensor(cache['scores'], dtype=torch.float32)


def prep():
    rows = lab.dataset()
    train = [r for r in rows if r['split']=='train']
    valid = [r for r in rows if r['split']=='valid']
    x, y = batch(train)
    v, _ = batch(valid)
    teacher, log, _ = fit(network(101, 32), (x, y), 60)
    teacher.requires_grad_(False)
    return rows, train, valid, x, y, v, teacher, log


def replay(base, x, y, indices):
    import copy
    # Reset optimizer moments for all three arms.
    return fit(copy.deepcopy(base), (x[indices], y[indices]), 15)[0]


def compare_exports(root, name, model, rows):
    path = root/f'{name}.json'
    lab.write(path, package(model), small=True)
    loaded = lab.load(path)
    expected = pp(model, batch(rows)[0])
    actual = [lab.predict(loaded, r['text']) for r in rows]
    err = max(abs(a-b) for p, q in zip(expected, actual) for a, b in zip(p, q))
    changed = sum(lab.choice(p) != lab.choice(q) for p, q in zip(expected, actual))
    if changed or err > 1e-5:
        raise ValueError('导出前后不一致')
    return loaded, dict(bytes=path.stat().st_size, count=len(rows),
                        changed=changed, max_abs_prob_error=err)


def run(root):
    root.mkdir(exist_ok=False, parents=True)
    rows, train, valid, x, y, v, teacher, log_t = prep()
    lab.write(root/'data.json', rows)
    z = teacher(x)
    raw = z.tolist()
    cache = dict(key=cache_key(teacher, train), checksum=digest(raw), scores=raw)
    lab.write(root/'cache.json', cache, small=True)
    cached = from_cache(lab.read(root/'cache.json'), cache_key(teacher, train))
    if not torch.equal(z, cached):
        raise ValueError('读回缓存发生变化')
    pt = pp(teacher, v)
    results = {
        661: dict(labels=lab.LABELS, limits=lab.LIMITS, threshold=lab.THRESHOLD),
        662: {k: [sum(r['split']==k and r['y']==j for r in rows) for j in range(4)]
              for k in ['train','valid','test']},
        663: dict(seed=101, params=sum(p.numel() for p in teacher.parameters()),
                  trace=log_t, train=lab.score(train, pp(teacher,x)), valid=lab.score(valid,pt))
    }
    paired = []
    for seed in SEEDS:
        hard, log_h, _ = fit(network(seed,4), (x,y), STEPS)
        soft, log_s, _ = fit(network(seed,4), (x,y), STEPS, cached)
        h, s = pp(hard,v), pp(soft,v)
        paired.append(dict(seed=seed, hard=lab.score(valid,h), distilled=lab.score(valid,s)))
        if seed == SEEDS[0]:
            baseline, student, ph, ps, lh, ls = hard, soft, h, s, log_h, log_s
    results[664] = dict(seed=SEEDS[0], params=sum(p.numel() for p in baseline.parameters()),
                        trace=lh, train=lab.score(train, pp(baseline,x)), valid=paired[0]['hard'])
    detail = [dict(**r, teacher=t, hard=h, distilled=s) for r,t,h,s in zip(valid,pt,ph,ps)]
    lab.write(root/'valid.json', detail)
    wrong = [r for r in detail if lab.choice(r['teacher']) != r['y']]
    lab.write(root/'mistakes.json', wrong)
    results[665] = dict(count=len(wrong), ids=[r['id'] for r in wrong], first=wrong[0])
    example = train[0]
    results[666] = dict(**example, logits=raw[0], p=lab.probs(raw[0]))
    results[667] = {str(t):lab.probs(raw[0],t) for t in [1,2,4,8]}
    init = network(SEEDS[0],4)
    q = init(x).detach()
    first = components(q[:1],y[:1],cached[:1])
    results[668] = dict(id=example['id'], temperature=TEMP, teacher=lab.probs(raw[0],TEMP),
                        student=lab.probs(q[0].tolist(),TEMP), kl=first[2].item())
    results[669] = dict(temperature=TEMP, alpha=ALPHA, steps=STEPS,
                        single=dict(loss=first[0].item(), ce=first[1].item(), kl=first[2].item()),
                        batch_trace=ls)
    results[670] = dict(**paired[0], changed_ids=[r['id'] for r in detail
                         if lab.choice(r['hard'])!=lab.choice(r['distilled'])])
    results[671] = [dict(id=r['id'], truth=r['y'], teacher=lab.choice(r['teacher']),
                         confidence=max(r['teacher']), hard=lab.choice(r['hard']),
                         distilled=lab.choice(r['distilled'])) for r in wrong if max(r['teacher'])>=.9]
    results[672] = [dict(seed=p['seed'], hard=p['hard']['hits'], distilled=p['distilled']['hits'])
                    for p in paired]
    losses = F.cross_entropy(baseline(x),y,reduction='none').detach()
    order = losses.argsort(descending=True, stable=True)
    difficult = order[:40]
    generator = torch.Generator().manual_seed(34)
    random40 = torch.randperm(len(x),generator=generator)[:40]
    mixed = torch.cat([order[:20],order[40:][torch.randperm(360,generator=generator)[:20]]])
    results[673] = dict(before=paired[0]['hard'], steps=15)
    for name, idx in [('hard_only',difficult),('random',random40),('mixed',mixed)]:
        model = replay(baseline,x,y,idx)
        results[673][name] = dict(ids=[train[i]['id'] for i in idx],
                                  labels=torch.bincount(y[idx],minlength=4).tolist(),
                                  valid=lab.score(valid,pp(model,v)))
    times = dict(online=[], cached=[])
    for i in range(5):
        for name in (('cached','online') if i%2==0 else ('online','cached')):
            target = teacher if name=='online' else cached
            repeat, _, ms = fit(network(SEEDS[0],4), (x,y), STEPS,target)
            if package(repeat)!=package(student):
                raise ValueError('缓存与在线训练结果不等')
            times[name].append(ms)
    results[674] = dict(cache_bytes=(root/'cache.json').stat().st_size, steps=STEPS,
                        identical=True, train_ms=times)
    other = fit(network(102,32),(x,y),60)[0]
    new_key = cache_key(other, train)
    try:
        from_cache(cache,new_key)
    except ValueError:
        rejected=True
    else:
        raise AssertionError('过期缓存未拦截')
    z2 = other(x).detach()
    results[675] = dict(old=cache['key']['teacher'], new=new_key['teacher'], rejected=rejected,
                        changed_rows=(z2!=z).any(1).sum().item(),
                        changed_top1=(z2.argmax(1)!=z.argmax(1)).sum().item(),
                        max_delta=(z2-z).abs().max().item())
    a = [p['hard']['correct'] for p in paired]
    b = [p['distilled']['correct'] for p in paired]
    diffs = [j-i for i,j in zip(a,b)]
    results[676] = dict(seeds=SEEDS, hard=a, distilled=b, diffs=diffs,
                        mean_diff=mean(diffs), sample_sd_diff=stdev(diffs))
    # Seed 11 and the 0.80 rule are fixed for this candidate before scoring test.
    student_cpu, exp = compare_exports(root,'student',student,valid)
    teacher_cpu, exp_t = compare_exports(root,'teacher',teacher,valid)
    results[677] = [lab.audit(student_cpu,valid,t) for t in [.5,.8,.95,.99]]
    results[678] = dict(student=exp, teacher=exp_t, order=lab.LABELS)
    test = [r for r in rows if r['split']=='test']
    timings, samples = {}, {}
    for name in ['teacher','student']:
        timings[name], samples[name] = lab.benchmark(root/f'{name}.json',test)
    lab.write(root/'latency_ns.json',samples)
    results[679] = dict(**timings, python=platform.python_version(), torch=str(torch.__version__),
                        machine=platform.machine(), os=platform.system(), threads=torch.get_num_threads())
    def evaluate(model):
        return lab.score(test, [lab.predict(model,r['text']) for r in test])
    decisions = lab.audit(student_cpu,test)
    results[680] = dict(student=evaluate(student_cpu), teacher=evaluate(teacher_cpu),
                        hard=lab.score(test,pp(baseline,batch(test)[0])), routing=decisions,
                        checks=lab.decide(decisions,timings['student']))
    lab.write(root/'results.json',results)
    print(json.dumps(results[680],ensure_ascii=False))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('out',type=Path,help='写入新的目录，已存在时退出')
    run(ap.parse_args().out)
