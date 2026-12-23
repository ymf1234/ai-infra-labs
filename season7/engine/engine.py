"""第 140 课 · 双槽微型推理引擎。运行 python3 engine.py 即可复现三组实验。"""

import argparse
import json
from collections import deque
from dataclasses import dataclass
from itertools import islice


def require_int(value, minimum, name):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name}必须是大于等于 {minimum} 的整数")


def check_token(x):
    if type(x) is not int or not 0 <= x <= 9:
        raise ValueError("词元编号必须是 0 到 9 的整数")


@dataclass(frozen=True)
class Request:
    name: str
    prompt: int
    budget: int

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("请求名不能为空")
        check_token(self.prompt)
        require_int(self.budget, 1, "生成预算")


DEFAULT = (Request("A", 1, 4), Request("B", 4, 1), Request("C", 7, 2))


def recompute(request):
    """独立对照组。每次从原提示和全部历史输出重算权重，不接触分页缓存。"""
    history = [request.prompt]
    for _ in range(request.budget):
        weights = [2 ** (x % 3) for x in history]
        total = sum(x * w for x, w in zip(history, weights))
        history.append((total // sum(weights) + 1) % 10)
    return history[1:]


class CacheFull(RuntimeError):
    """本轮需要的新页超过剩余容量。"""


class PagedKV:
    """页内按位置追加 (key, value)，页表按逻辑顺序保存物理页号。"""

    def __init__(self, blocks=4, block_size=2):
        require_int(blocks, 1, "页数")
        require_int(block_size, 1, "每页记录数")
        self.block_size = block_size
        self.storage = [[] for _ in range(blocks)]
        self.free = set(range(blocks))
        self.table = {}

    def needs_block(self, name):
        ids = self.table.get(name)
        return not ids or len(self.storage[ids[-1]]) == self.block_size

    def append(self, name, x):
        check_token(x)
        if self.needs_block(name):
            if not self.free:
                raise CacheFull(f"{name} 没有可用的缓存页")
            page = min(self.free)
            self.free.remove(page)
            self.table.setdefault(name, []).append(page)
        page = self.table[name][-1]
        block = self.storage[page]
        block.append((x % 3, x))
        return page, len(block) - 1

    def predict(self, name):
        # 每次只写一个位置，注意力仍须按页表访问所有历史键值。
        weighted = normalizer = 0
        for page in self.table[name]:
            for key, value in self.storage[page]:
                weight = 1 << key
                weighted += value * weight
                normalizer += weight
        return (weighted // normalizer + 1) % 10

    def release(self, name):
        ids = self.table.pop(name, [])
        for page in ids:
            self.storage[page].clear()
            self.free.add(page)
        return ids

    def check(self):
        owned = [p for ids in self.table.values() for p in ids]
        occupied = {i for i, block in enumerate(self.storage) if block}
        if len(set(owned)) != len(owned) or set(owned) != occupied:
            raise RuntimeError("页表重复或与缓存内容不一致")
        if self.free != set(range(len(self.storage))) - occupied:
            raise RuntimeError("空闲页与已用页不互补")
        for ids in self.table.values():
            if any(len(self.storage[p]) != self.block_size for p in ids[:-1]):
                raise RuntimeError("只有最后一页允许未写满")
            if not ids or len(self.storage[ids[-1]]) > self.block_size:
                raise RuntimeError("页表为空或末页越界")


class Engine:
    """按轮运行。调用 step 之间可以取消，已交付的词元保留。"""

    def __init__(self, requests=DEFAULT, policy="continuous", slots=2,
                 blocks=4, block_size=2):
        if policy not in ("continuous", "static"):
            raise ValueError("策略只能是 static 或 continuous")
        require_int(slots, 1, "槽位数")
        self.policy, self.slots = policy, slots
        self.jobs = {}
        for job in requests:
            if not isinstance(job, Request) or job.name in self.jobs:
                raise ValueError("请提供名称唯一的 Request 对象")
            self.jobs[job.name] = job
        self.cache = PagedKV(blocks, block_size)
        self.waiting = deque(self.jobs)
        self.active = []
        self.outputs = {name: [] for name in self.jobs}
        self.rounds = []
        self.cancellations = []

    def cancel(self, name):
        if name not in self.jobs:
            raise KeyError(name)
        if name in self.waiting:
            self.waiting.remove(name)
        elif name in self.active:
            self.active.remove(name)
        else:
            return False  # 已取消或正常结束
        released = self.cache.release(name)
        self.cache.check()
        # 把两轮之间的回收计入刚结束的一轮，与验收台的轮末快照一致。
        if released and self.rounds:
            self.rounds[-1]["released"][name] = released
            self.rounds[-1]["free"] = sorted(self.cache.free)
        self.cancellations.append(dict(after=len(self.rounds), name=name,
                                       released=released, free=sorted(self.cache.free)))
        return True

    def step(self):
        if not self.waiting and not self.active:
            return False
        # 先确定整轮名单。静态策略只在上一批全部离开后取下一批。
        picked = self.active.copy()
        if self.policy == "continuous" or not picked:
            vacancies = self.slots - len(picked)
            picked.extend(islice(self.waiting, vacancies))
        # 必须保证整轮都放得下，不能借用要到轮末才释放的页。
        need = sum(self.cache.needs_block(k) for k in picked)
        if need > len(self.cache.free):
            raise CacheFull(f"第 {len(self.rounds)+1} 轮需新增 {need} 页，"
                            f"只剩 {len(self.cache.free)} 页，本轮尚未执行")
        for _ in range(len(picked) - len(self.active)):
            self.waiting.popleft()

        steps, finished = [], []
        for name in picked:
            job, out = self.jobs[name], self.outputs[name]
            x = out[-1] if out else job.prompt
            page, offset = self.cache.append(name, x)
            y = self.cache.predict(name)
            out.append(y)
            steps.append(dict(name=name, input=x, output=y, page=page,
                              offset=offset, table=self.cache.table[name].copy()))
            if len(out) == job.budget:
                finished.append(name)

        # 保存释放前的峰值。本轮末才释放，释放后的空位在下一轮使用。
        self.cache.check()
        used = len(self.cache.storage) - len(self.cache.free)
        released = {name: self.cache.release(name) for name in finished}
        self.active = [k for k in picked if k not in released]
        self.cache.check()
        self.rounds.append(dict(picked=picked, steps=steps, used=used,
                                released=released, free=sorted(self.cache.free)))
        return True

    def finish(self):
        while self.step():
            pass
        # 验收时按每条请求的实际调度次数检查取消前缀，避免空结果蒙混过关。
        self.cache.check()
        if self.cache.table or len(self.cache.free) != len(self.cache.storage):
            raise RuntimeError("结束后仍有缓存未回收")
        stopped = {event["name"]: event["after"] for event in self.cancellations}
        for name, job in self.jobs.items():
            times = [t for t, row in enumerate(self.rounds, 1) if name in row["picked"]]
            if name in stopped:
                if any(t > stopped[name] for t in times) or len(times) >= job.budget:
                    raise RuntimeError(f"{name} 在取消后仍被调度或取消时已经完成")
                count = len(times)
            else:
                count = job.budget
            if len(times) != count or self.outputs[name] != recompute(job)[:count]:
                raise RuntimeError(f"{name} 与独立全量重算结果不一致")
        return dict(policy=self.policy, rounds=self.rounds, outputs=self.outputs,
                    cancellations=self.cancellations, free=sorted(self.cache.free))


def experiment(mode, blocks=4):
    if mode not in ("static", "continuous", "cancel"):
        raise ValueError("未知实验")
    engine = Engine(policy="continuous" if mode == "cancel" else mode, blocks=blocks)
    if mode == "cancel":
        engine.step()
        engine.cancel("A")
    return engine.finish()


def show(mode, result):
    title = {"static": "静态批次", "continuous": "连续补位",
             "cancel": "连续补位，第一轮末取消 A"}[mode]
    print(f"\n【{title}】")
    for t, row in enumerate(result["rounds"], 1):
        print(f"第 {t} 轮  {''.join(row['picked'])}")
        for step in row["steps"]:
            print("  {name}  输入 {input} → 写入页 {page} 的位置 {offset}"
                  "  页表 {table} → 输出 {output}".format(**step))
        for event in result["cancellations"]:
            if event["after"] == t:
                print("  取消 {name}，保留已经生成的输出".format(**event))
        print(f"  写入后占用 {row['used']} 页，轮末归还 {row['released']}，空闲 {row['free']}")
    print(f"共 {len(result['rounds'])} 轮，输出 {result['outputs']}")
    print(f"逐词核对通过，空闲 {len(result['free'])} 页")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["all", "static", "continuous", "cancel"],
                        default="all", help="默认依次展示三组实验")
    parser.add_argument("--blocks", type=int, default=4, help="可用缓存页数，默认 4")
    parser.add_argument("--json", action="store_true", help="输出可解析的完整轨迹")
    args = parser.parse_args()
    modes = ["static", "continuous", "cancel"] if args.mode == "all" else [args.mode]
    try:
        results = {mode: experiment(mode, args.blocks) for mode in modes}
    except (ValueError, CacheFull) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for mode, result in results.items():
            show(mode, result)


if __name__ == "__main__":
    main()
