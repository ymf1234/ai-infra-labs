"""Reproduce the desk classifier with the Python standard library."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import time
import tracemalloc

HERE = Path(__file__).resolve().parent
LABELS = ["票务", "交通", "餐饮", "失物"]
WORDS = ("门票 改签 票价 退票 折扣 预约 地铁 出口 停车 车站 公交 路线 "
         "午餐 菜单 饮料 用餐 餐厅 加热 遗失 拾到 招领 钱包 钥匙 寻找").split()
WHEN = "上午 下午 今天 周末".split()
VOCAB = WORDS + WHEN
LIMITS = dict(file_bytes=5120, p95_us=150, min_auto=60,
              max_auto_errors=5, max_lost_auto=0)
THRESHOLD = 0.8


def read(file):
    return json.loads(Path(file).read_text(encoding='utf8'))


def write(file, data, small=False):
    opts = dict(separators=(',', ':')) if small else dict(indent=2)
    Path(file).write_text(json.dumps(data, ensure_ascii=False, allow_nan=False,
                                     **opts) + '\n', encoding='utf8')


def dataset():
    """Two versions per event. Keep each set of four content words unique."""
    rng = random.Random(34)
    seen, rows = set(), []
    for split, factor in [('train', 4), ('valid', 1), ('test', 1)]:
        for y, count in enumerate([20, 14, 12, 4]):
            own = WORDS[6*y:6*y+6]
            rest = [w for w in WORDS if w not in own]
            for _ in range(count * factor):
                while True:
                    k = 3 if rng.random() < .55 else 2
                    tags = rng.sample(own, k) + rng.sample(rest, 4-k)
                    key = tuple(sorted(tags))
                    if key not in seen:
                        seen.add(key)
                        break
                for j, when in enumerate(rng.sample(WHEN, 2)):
                    rng.shuffle(tags)
                    rows.append(dict(id=f'{len(seen):03}{"ab"[j]}', split=split,
                                     text=' '.join([when] + tags), y=y))
    return rows


def features(text):
    tags = set(text.split())
    if len(tags) != 5 or len(text.split()) != 5 or not tags <= set(VOCAB):
        raise ValueError('需要一个时间词和四个不同的已知主题词')
    if len(tags.intersection(WHEN)) != 1:
        raise ValueError('时间词数量不对')
    return [int(word in tags) for word in VOCAB]


def load(file):
    bundle = read(file)
    if (bundle.get('labels') != LABELS or bundle.get('features') != VOCAB
            or bundle.get('format') != 'desk-tanh-1'):
        raise ValueError('类别、词表或模型版本不匹配')
    w1, b1, w2, b2 = bundle['layers']
    for w, b, n, m in [(w1, b1, 28, len(b1)), (w2, b2, len(b1), 4)]:
        if not m or len(w) != m or len(b) != m or any(len(r) != n for r in w):
            raise ValueError('权重尺寸不匹配')
        if not all(math.isfinite(v) for row in w + [b] for v in row):
            raise ValueError('权重含非有限值')
    return bundle['layers']


def probs(z, t=1):
    if t <= 0:
        raise ValueError('温度必须为正')
    peak = max(z)
    w = [math.exp((a-peak)/t) for a in z]
    total = sum(w)
    return [a/total for a in w]


def predict(model, text):
    w1, b1, w2, b2 = model
    active = [i for i, flag in enumerate(features(text)) if flag]
    h = [math.tanh(b+sum(w[i] for i in active)) for w, b in zip(w1, b1)]
    return probs([b+sum(a*x for a, x in zip(w, h)) for w, b in zip(w2, b2)])


def choice(p):
    return p.index(max(p))


def route(model, text, threshold=THRESHOLD):
    try:
        p = predict(model, text)
    except ValueError:
        return '人工', None
    y = choice(p)
    return (LABELS[y] if p[y] >= threshold and y != 3 else '人工'), p


def score(rows, pp):
    if not rows or len(rows) != len(pp):
        raise ValueError('数量不匹配或为空')
    table = [[0]*4 for _ in LABELS]
    for r, p in zip(rows, pp):
        table[r['y']][choice(p)] += 1
    hits = [row[i] for i, row in enumerate(table)]
    return dict(correct=sum(hits), n=len(pp), hits=hits, matrix=table)


def audit(model, rows, threshold=THRESHOLD):
    stats = Counter()
    missed = []
    for row in rows:
        label, p = route(model, row['text'], threshold)
        if label == '人工':
            continue
        stats[label] += 1
        if label != LABELS[row['y']]:
            missed.append(row['id'])
        if row['y'] == 3:
            stats['lost'] += 1
    by_label = [stats[k] for k in LABELS]
    n = sum(by_label)
    return dict(threshold=threshold, auto=n, by_prediction=by_label,
                manual=len(rows)-n, errors=len(missed), error_ids=missed,
                lost_auto=stats['lost'], precision=round(1-len(missed)/n, 5) if n else None)


def decide(stats, run):
    return dict(size=run['file_bytes'] <= LIMITS['file_bytes'],
                latency=run['p95_us'] <= LIMITS['p95_us'],
                coverage=stats['auto'] >= LIMITS['min_auto'],
                errors=stats['errors'] <= LIMITS['max_auto_errors'],
                lost=stats['lost_auto'] <= LIMITS['max_lost_auto'])


def percentile(ns, f):
    return round(sorted(ns)[math.ceil(len(ns)*f)-1]/1000, 3)


def benchmark(file, rows, rounds=10):
    # Measure Python allocations separately, never inside the timed loop.
    tracemalloc.start()
    model = load(file)
    for row in rows:
        route(model, row['text'])
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    samples = []
    for _ in range(rounds):
        for row in rows:
            text = row['text']
            start = time.perf_counter_ns()
            route(model, text)
            samples.append(time.perf_counter_ns()-start)
    return dict(file_bytes=file.stat().st_size, traced_bytes=current,
                peak_bytes=peak, warmup=len(rows), calls=len(samples),
                p50_us=percentile(samples, .5), p95_us=percentile(samples, .95)), samples


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('cmd', choices=['show', 'predict', 'check', 'bench', 'mistakes'])
    cli.add_argument('arg', nargs='?')
    cli.add_argument('--dir', type=Path, default=HERE)
    args = cli.parse_args()
    root = args.dir
    if args.cmd == 'show':
        if args.arg not in map(str, range(661, 681)):
            cli.error('请输入课号 661 到 680')
        data = read(root/'results.json')[args.arg]
    elif args.cmd == 'predict':
        if not args.arg:
            cli.error('请用引号包住五个词')
        label, p = route(load(root/'student.json'), args.arg)
        data = dict(route=label, probabilities=dict(zip(LABELS, p)) if p else None)
    else:
        rows = [r for r in read(root/'data.json') if r['split'] == 'test']
        if args.cmd == 'bench':
            data = {k: benchmark(root/f'{k}.json', rows)[0] for k in ('teacher', 'student')}
        elif args.cmd == 'mistakes':
            model = load(root/'student.json')
            data = []
            for r in rows:
                label, p = route(model, r['text'])
                if choice(p) != r['y']:
                    data.append(dict(id=r['id'], text=r['text'], truth=LABELS[r['y']],
                                     prediction=LABELS[choice(p)], confidence=max(p),
                                     routed=label))
        else:
            results = read(root/'results.json')
            model = load(root/'student.json')
            stats = audit(model, rows)
            report = score(rows, [predict(model, r['text']) for r in rows])
            saved = results['679']['student']
            samples = read(root/'latency_ns.json')['student']
            if (saved['file_bytes'] != (root/'student.json').stat().st_size or
                    saved['calls'] != len(samples) or
                    saved['p95_us'] != percentile(samples, .95)):
                raise SystemExit('模型大小或计时样本与本目录记录不符')
            gates = decide(stats, saved)
            if (stats != results['680']['routing'] or report != results['680']['student']
                    or gates != results['680']['checks']):
                raise SystemExit('与本目录记录不符')
            valid = [r for r in read(root/'data.json') if r['split'] == 'valid']
            val = audit(model, valid)
            if val not in results['677']:
                raise SystemExit('验证分流记录与导出模型不符')
            data = dict(reproduced=True, test_gates=gates, test_all_pass=all(gates.values()),
                        valid_auto_errors=val['errors'],
                        valid_error_gate=val['errors'] <= LIMITS['max_auto_errors'],
                        latency_source='本目录已保存样本，实时复测请运行 bench')
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
