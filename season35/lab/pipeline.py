"""父进程持有训练状态，子进程分别采样、评分。启动与关闭不计入训练区间。"""
import json
import multiprocessing as mp
import os
import tempfile
from pathlib import Path
from queue import Full
from time import perf_counter_ns as tick, sleep

from policy import initial, task, sample, mark, update, quality, SIZE

CTX = mp.get_context("spawn")
TIMEOUT = 30
N_GROUPS = 24


def sampler(jobs, inbox, ready, delay):
    ready.put(("sampler", os.getpid()))
    while (job := jobs.get(timeout=TIMEOUT)) is not None:
        sleep(delay)
        rows = sample(job)
        inbox.put((job, rows), timeout=TIMEOUT)
    inbox.put(None, timeout=TIMEOUT)


def grader(inbox, replies, ready, delay):
    ready.put(("grader", os.getpid()))
    while (packet := inbox.get(timeout=TIMEOUT)) is not None:
        job, rows = packet
        sleep(delay)
        replies.put((job, mark(job, rows)), timeout=TIMEOUT)


class Workers:
    def __init__(self, window, cap, delay):
        self.jobs, inbox, self.replies, self.ready = self.queues = [
            CTX.Queue(n) for n in (window, cap, window, 2)]
        self.workers = [CTX.Process(target=sampler, args=(self.jobs, inbox, self.ready, delay)),
                        CTX.Process(target=grader, args=(inbox, self.replies, self.ready, delay))]

    def __enter__(self):
        try:
            for p in self.workers:
                p.start()
            pids = dict(self.ready.get(timeout=TIMEOUT) for _ in self.workers)
            if len({os.getpid(), *pids.values()}) != 3:
                raise RuntimeError("未启动三个独立进程")
            return self
        except BaseException:
            self.__exit__(True, None, None)
            raise

    def __exit__(self, error, *_):
        failed = False
        try:
            if error is None:
                self.jobs.put(None, timeout=TIMEOUT)
                for p in self.workers:
                    p.join(TIMEOUT)
                    failed = failed or p.exitcode != 0
        finally:
            for p in self.workers:
                if p.is_alive():
                    p.terminate()
                    p.join(TIMEOUT)
                p.close()
            for q in self.queues:
                q.cancel_join_thread()
                q.close()
        if failed:
            raise RuntimeError("子进程关闭异常")


def boundary():
    """暂停消费，确保第三个任务在容量二的进程队列外等待。"""
    box = CTX.Queue(2)
    try:
        box.put(0)
        box.put(1)
        try:
            box.put_nowait(2)
            raise AssertionError("未触发背压")
        except Full:
            first = box.get(timeout=TIMEOUT)
            box.put(2, timeout=TIMEOUT)
        return dict(capacity=2, rejected=2,
                    consumed=[first, box.get(timeout=TIMEOUT), box.get(timeout=TIMEOUT)])
    finally:
        box.close()
        box.join_thread()


def run(window=3, limit=2, count=N_GROUPS, cap=2, delay=.002):
    if min(count, cap, window) < 1 or delay < 0 or limit < 0:
        raise ValueError("窗口、容量、组数为正，延时及年龄上限非负")
    state = initial()
    pending, waits = [], []
    with Workers(window, cap, delay) as pool:
        start = tick()
        for i in range(count):
            while i+len(pending) < count and len(pending) < window:
                job = task(state, i+len(pending))
                pool.jobs.put(job, timeout=TIMEOUT)
                pending.append(job)
            t = tick()
            job, rows = pool.replies.get(timeout=TIMEOUT)
            waits.append(tick()-t)
            if job != pending.pop(0):
                raise ValueError("回执与已登记任务不符")
            update(state, job, rows, limit)
        span = tick()-start
    n = SIZE*state["version"]
    stats = dict(window=window, cap=cap, limit=limit, injected_ms=1000*delay, processes=3,
                 groups=count, raw=count*SIZE, used=n, dropped=count*SIZE-n, waits_ns=waits,
                 wait_ns=sum(waits), span_ns=span, used_per_s=n*1e9/span, quality=quality(state))
    return dict(stats=stats, state=state)


def score_once(pipe, fail):
    job, rows, attempt = pipe.recv()
    pipe.send(("claimed", job["group"], attempt))
    if fail:
        raise SystemExit(17)
    pipe.send(("done", attempt, mark(job, rows)))


def reassign(job, rows):
    """专用管道反馈认领，第一次确认认领后退出。父进程保留未完成任务的内容。"""
    history = []
    for attempt in (1, 2):
        recv, send = CTX.Pipe()
        p = CTX.Process(target=score_once, args=(send, attempt == 1))
        p.start()
        send.close()
        try:
            recv.send((job, rows, attempt))
            if not recv.poll(TIMEOUT) or recv.recv() != ("claimed", job["group"], attempt):
                raise RuntimeError("未确认认领")
            if attempt == 2:
                if not recv.poll(TIMEOUT):
                    raise TimeoutError("补发无回执")
                msg, token, scored_rows = recv.recv()
                if msg != "done" or token != attempt:
                    raise ValueError("回执已失效")
            p.join(TIMEOUT)
            history.append(dict(group=job["group"], attempt=attempt, exit=p.exitcode))
            if p.exitcode != (17 if attempt == 1 else 0):
                raise RuntimeError("退出路径异常")
        finally:
            if p.is_alive():
                p.terminate()
                p.join(TIMEOUT)
            p.close()
            recv.close()
    return history, scored_rows


def save_snapshot(path, state, pending):
    """单机停止发新组，连同已返回、待提交的轨迹一起写入快照。"""
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf8") as f:
        json.dump(dict(state=state, pending=pending), f, allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def recover(trace, cut=6):
    """把真实运行的三组窗口流水线切在第六组提交后。恢复时以日志作独立对照。"""
    stats, baseline = trace["stats"], trace["state"]
    window, count, limit = stats["window"], stats["groups"], stats["limit"]
    if not 0 < cut <= count-window:
        raise ValueError("切点后需留一个完整窗口")
    state = initial()
    for i in range(cut):
        update(state, *baseline["seen"][str(i)], limit)
    pending = [baseline["seen"][str(i)] for i in range(cut, cut+window)]
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / "state.json"
        save_snapshot(path, state, pending)
        loaded = json.loads(path.read_text(encoding="utf8"))
        altered = json.loads(path.read_text(encoding="utf8"))
    for key in altered["state"]["m"]:
        altered["state"]["m"][key] = [0.,0.]
    # 重取第一份待提交组的奖励，提交后模拟迟来的重复消息。
    job, rows = loaded["pending"][0]
    history, retry = reassign(job, [{k:v for k,v in row.items() if k != "reward"} for row in rows])
    loaded["pending"][0] = [job, retry]
    restored, stale = loaded["state"], altered["state"]
    with Workers(window, stats["cap"], 0) as pool:
        for i in range(cut, count):
            if i < cut+window:
                packet = loaded["pending"][i-cut]
            else:
                packet = pool.replies.get(timeout=TIMEOUT)
            if list(packet) != baseline["seen"][str(i)]:
                raise ValueError("续采与连续运行不符")
            update(restored, *packet, limit)
            # 反例仅重放同一批记录，清空动量后继续按当前参数计算概率比。
            update(stale, *packet, limit)
            if i == cut:
                before = restored["version"]
                status = update(restored, job, rows, limit)
                duplicate = dict(before=before, status=status, after=restored["version"])
            if i+window < count:
                pool.jobs.put(task(restored, i+window), timeout=TIMEOUT)
    if restored != baseline or stale["w"] == baseline["w"]:
        raise AssertionError("断点恢复检查失败")
    return dict(cut=cut, saved_version=state["version"], saved_m=state["m"],
                pending=[j["group"] for j,_ in pending], retry=history, duplicate=duplicate,
                complete_match=restored == baseline, version=restored["version"],
                final_w=restored["w"], reset_m_replay_w=stale["w"])
