"""球馆教学网关。仅在内存中维护状态，模拟价格及耗时。"""
from copy import deepcopy
from hashlib import sha256
from http.client import HTTPException
import re
from threading import Lock
from time import monotonic_ns

from providers import FAST, DEEP, REGISTRY, invoke, units

KEY = re.compile(r"[A-Za-z0-9_-]{1,32}")
TENANTS = ("tickets", "clinic")
CAPACITY, ONE = 2000, 1000   # 千分之一枚，补充速度为每毫秒一小单位
SWITCH, RETURN = 5, 5        # 切换和回传各占五个模拟毫秒
NEEDED = {"tenant", "id", "text", "cap", "model"}
DEFAULTS = {"image": None, "deadline_ms": 80, "game": None}


def clean(obj):
    if type(obj) is not dict or not NEEDED <= obj.keys() <= (NEEDED | DEFAULTS.keys()):
        raise ValueError("字段集合")
    req = {**DEFAULTS, **obj}
    if req["tenant"] not in TENANTS or req["model"] not in tuple(REGISTRY):
        raise ValueError("无此租户或别名")
    if type(req["id"]) is not str or not KEY.fullmatch(req["id"]):
        raise ValueError("编号")
    game = req["game"]
    if game is not None and (type(game) is not str or not KEY.fullmatch(game)):
        raise ValueError("场次")
    if type(req["text"]) is not str or not req["text"].strip() or len(req["text"]) > 128:
        raise ValueError("问题")
    if req["image"] not in (None, "east-map"):
        raise ValueError("只支持演练图")
    for field, high in (("cap", 16), ("deadline_ms", 30000)):
        if type(req[field]) is not int or not 1 <= req[field] <= high:
            raise ValueError(field)
    return req


def bucket(game):
    return int(sha256(game.encode("utf-8")).hexdigest(), 16) % 100


class Bucket:
    def __init__(self):
        self.credit = CAPACITY
        self.updated = None

    def take(self, now):
        if self.updated is not None:
            elapsed = now - self.updated
            if elapsed < 0:
                raise ValueError("需要非递减时钟")
            self.credit = min(CAPACITY, self.credit + elapsed)
        self.updated = now
        if self.credit < ONE:
            return ONE - self.credit
        self.credit -= ONE
        return 0


class Circuit:
    """由网关的锁保护。串行演练只允许一张探测单。"""
    def __init__(self):
        self.streak = 0
        self.until = None
        self.testing = False

    def available(self, now):
        return not self.testing and (self.until is None or now >= self.until)

    def begin(self, now):
        if not self.available(now):
            raise RuntimeError("探测名额已占用或仍在冷却")
        self.testing = self.until is not None
        return self.testing

    def finish(self, state, now):
        if state == "ok":
            self.streak = 0
            self.until = None
        elif state in ("busy", "timeout", "bad_reply", "offline") or self.testing:
            self.streak += 1
            if self.streak >= 2 or self.testing:
                self.until = now + 5000
        self.testing = False


class Gateway:
    def __init__(self, ports, *, clock=None, trial=0, initial=100):
        if type(trial) is not int or not 0 <= trial <= 100:
            raise ValueError("试放桶数")
        if type(initial) is not int or initial < 0:
            raise ValueError("预算")
        self.clock = clock or (lambda: monotonic_ns() // 1_000_000)
        self.ports = dict(ports)
        self.trial = trial
        self.lock = Lock()
        self.rates = {tenant: Bucket() for tenant in TENANTS}
        self.circuits = {m: Circuit() for m in (FAST, DEEP)}
        self.budget = initial
        self.free = dict.fromkeys(TENANTS, initial)
        self.completed = {}
        self.attempts = []
        self.arrivals = []
        self.pending = {}
        self.settled = {}

    def candidates(self, req):
        n = units(req["text"], req["image"])
        pilot = req["game"] and bucket(req["game"]) < self.trial
        eligible = []
        for m in REGISTRY[req["model"]]:
            if req["image"] and not m.vision:
                continue
            if n + req["cap"] > m.window or req["cap"] > m.max_new:
                continue
            eligible.append(m)
        # 试放仅改变同价时的次序，不能跳过兼容性、费用或健康检查。
        def rank(m):
            return m.price(n, req["cap"]), int(m != (DEEP if pilot else FAST))
        return sorted(eligible, key=rank)

    def __call__(self, method, path, obj):
        if method == "GET" and path == "/ledger":
            with self.lock:
                return 200, self._ledger()
        if method != "POST" or path != "/ask":
            return 404, {"state": "unknown_path"}
        try:
            req = clean(obj)
        except ValueError as e:
            return 400, {"state": "invalid", "field": str(e)}
        # 一次只执行一张，过载立即拒绝。读账与补录也共享此锁。
        if not self.lock.acquire(False):
            return 503, {"state": "in_flight", "retry_s": 1}
        try:
            return self._ask(req, self.clock())
        finally:
            self.lock.release()

    def _ask(self, req, now):
        tenant, key = req["tenant"], req["id"]
        ident = tenant, key
        event = {"tenant": tenant, "id": key, "at_ms": now}
        self.arrivals.append(event)

        def reject(code, state, **other):
            event["outcome"] = state
            return code, {"state": state, "id": key, **other}

        if ident in self.completed:
            old, code, receipt = self.completed[ident]
            if req != old:
                return reject(409, "conflict")
            event["outcome"] = "replay"
            return code, {**deepcopy(receipt), "reused": True}

        compatible = self.candidates(req)
        if not compatible:
            return reject(422, "incompatible")
        healthy = [m for m in compatible if self.circuits[m].available(now)]
        if not healthy:
            return reject(503, "cooling")
        routes = [m for m in healthy if m.duration_ms + RETURN <= req["deadline_ms"]]
        if not routes:
            return reject(504, "deadline")
        n = units(req["text"], req["image"])
        reserve = sum(m.price(n, req["cap"]) for m in routes)
        if reserve > self.free[tenant]:
            return reject(403, "budget", required=reserve)
        wait_ms = self.rates[tenant].take(now)
        if wait_ms:
            return reject(429, "limited", wait_ms=wait_ms, retry_s=(wait_ms + 999) // 1000)

        self.free[tenant] -= reserve
        event["outcome"] = "admit"
        elapsed = used = pending = 0
        path = []
        customer = 0
        answer = ""
        status = 502
        state = "failed"
        for i, model in enumerate(routes):
            switch = SWITCH if i else 0
            if elapsed + switch + model.duration_ms + RETURN > req["deadline_ms"]:
                state, status = "deadline", 504
                break
            elapsed += switch
            circuit = self.circuits[model]
            probe = circuit.begin(now + elapsed)
            try:
                state, output, usage = invoke(model, self.ports[model], req)
            except (OSError, HTTPException):
                state, output, usage = "offline", "", None
            except (ValueError, KeyError, TypeError, IndexError, RecursionError, OverflowError):
                state, output, usage = "bad_reply", "", None
            path.append(model.name)
            elapsed += model.duration_ms
            circuit.finish(state, now + elapsed)
            fee = model.price(*usage) if usage is not None else None
            attempt_id = f"{tenant}/{key}/{i+1}"
            record = dict(attempt_id=attempt_id, tenant=tenant, id=key, version=model.version,
                          state=state, probe=probe, usage=usage, cost=fee,
                          end_ms=now+elapsed, hold=0)
            self.attempts.append(record)
            if fee is None:
                record["hold"] = model.price(n, req["cap"])
                pending += record["hold"]
                self.pending[attempt_id] = (record, model, n, req["cap"], len(output))
            else:
                used += fee
            if state == "ok":
                answer, status, customer = output, 200, fee
                break
            if state == "partial":
                # 教学事件表示已有内容送出。不会把两家输出拼接在一起。
                answer, status = output, 502
                break
            if state == "invalid":
                status = 400
                break
            status = {"busy": 503, "timeout": 504}.get(state, 502)
            if state not in ("busy", "timeout", "offline"):
                break

        self.free[tenant] += reserve - used - pending
        receipt = dict(tenant=tenant, id=key, state=state, answer=answer, path=path,
                       reserved=reserve, supplier=used, frozen=pending, customer=customer,
                       elapsed_ms=elapsed+RETURN, free_after=self.free[tenant], reused=False)
        self.completed[ident] = (req, status, receipt)
        return status, deepcopy(receipt)

    def reconcile(self, attempt_id, inputs, outputs):
        """只供本地操作员补录已核实的凭据。不向 HTTP 客户端开放。"""
        if any(type(x) is not int or x < 0 for x in (inputs, outputs)):
            raise ValueError("明细必须为非负整数")
        with self.lock:
            if attempt_id in self.settled:
                if self.settled[attempt_id] != (inputs, outputs):
                    raise ValueError("与已结凭据冲突")
                return False
            if attempt_id not in self.pending:
                raise ValueError("没有未决尝试")
            row, model, n, cap, visible = self.pending[attempt_id]
            no_work = (not visible and inputs == outputs == 0)
            if not no_work and (inputs != n or outputs > cap or (visible and outputs != visible)):
                raise ValueError("明细超出本次请求范围")
            fee = model.price(inputs, outputs)
            self.free[row["tenant"]] += row["hold"] - fee
            row.update(usage=[inputs, outputs], cost=fee, hold=0)
            self.settled[attempt_id] = (inputs, outputs)
            del self.pending[attempt_id]
            return True

    def _ledger(self):
        accounts = {}
        for tenant in TENANTS:
            rows = [a for a in self.attempts if a["tenant"] == tenant]
            cost = sum(a["cost"] for a in rows if a["cost"] is not None)
            hold = sum(a["hold"] for a in rows)
            if self.free[tenant] < 0 or self.free[tenant] + cost + hold != self.budget:
                raise RuntimeError("供应预算不守恒")
            complete = [a for a in rows if a["state"] == "ok"]
            accounts[tenant] = dict(initial=self.budget, free=self.free[tenant], frozen=hold,
                supplier=cost, deliveries=len(complete),
                customer=sum(a["cost"] for a in complete if a["cost"] is not None),
                unbilled=sum(a["cost"] is None for a in complete))
        circuits = {m.name: dict(streak=c.streak, until_ms=c.until)
                    for m,c in self.circuits.items()}
        return deepcopy(dict(accounts=accounts, attempts=self.attempts, arrivals=self.arrivals,
                             circuits=circuits, pending=sorted(self.pending)))
