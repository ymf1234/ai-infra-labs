"""东馆开门演练。全部数据虚构，单机单写者，项目入口见 README.md。"""
import argparse
import json
import os
import re
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from retrieval import Index
from training import fit, predict, prepare

HERE = Path(__file__).resolve().parent
CONTRACT = {"schema": 1, "unit": "人", "rounding": "half_up"}
# 验收答案独立保存，不从候选的规则表反推。第六张卡是故障复盘后新增的。
CHECKS = (
    ("北门停车", ("答复", "二号停车场", ("东馆", "P1", 10))),
    ("存包", ("拒答", None, None)),
    ("停车", ("追问", None, None)),
    ("南门停车", ("答复", "一号停车场", ("东馆", "P2", 1))),
)
ID = re.compile(r"[A-Za-z0-9_-]{1,32}")
FIELDS = {"id", "game", "hall", "day", "booked", "text"}


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def replace_json(path, data):
    """先关闭同目录临时文件，再替换正式名字。此处只演练原子可见性。"""
    text = dump(data) + "\n"
    f = NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False)
    draft = Path(f.name)
    try:
        with f:
            f.write(text)
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)


def bucket(game):
    if not isinstance(game, str) or not ID.fullmatch(game):
        raise ValueError("game 必须是全局唯一的场次代号")
    return int(sha256(game.encode("utf-8")).hexdigest(), 16) % 100


@lru_cache(maxsize=128)
def cached(version, weight, booked):
    # 固定版本的参数也入键，多个独立演练目录可以在同一进程中测试。
    return predict(weight, booked)


class Bundle:
    """读入一个完整的模型与规则快照。请求持有这个对象直至结束。"""
    def __init__(self, data, version):
        if (not isinstance(data, dict) or data.get("version") != version
                or dump(data.get("contract")) != dump(CONTRACT)):
            raise ValueError("清单版本或模型契约不匹配")
        w = data.get("weight")
        if (not isinstance(w, list) or len(w) != 2
                or any(type(x) is not int for x in w) or not 0 <= w[0] <= w[1] or not w[1]):
            raise ValueError("到场系数应为零到一之间的分数")
        self.version, self.weight = version, Fraction(*w)
        self.index = Index(data.get("rules"))

    def forecast(self, booked):
        # True 和 1 相等，先检查类型再读缓存。
        if type(booked) is not int or not 0 <= booked <= 500:
            raise ValueError("booked 须为零到五百的整数")
        return cached(self.version, self.weight, booked)

    def review(self, held, *, legacy=False):
        n = 3 if legacy else 4
        errors = [abs(self.forecast(x) - y) for x, y in held]
        passed = sum(self.index.ask("东馆", 10, q) == a for q, a in CHECKS[:n])
        mae = sum(errors) / len(errors)
        return dict(mae=mae, passed=passed, questions=n, ok=mae <= 2 and passed == n)


def artifact(version, w, rules):
    return dict(version=version, contract=CONTRACT, weight=[w.numerator, w.denominator],
                rules=rules)


def initialize(folder, *, fault=False):
    """只往空目录写入，禁止以同一个版本号覆盖正在使用的清单。"""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise ValueError("请为本次演练选择新的空目录")
    train, held, audit = prepare(read(HERE / "games.json"))
    if audit["skipped_days"] or held != [(80, 65), (120, 95)]:
        raise ValueError("训练或验收卡不齐，检查 games.json")
    old_rules = read(HERE / "rules.json")
    trial_rules = [r.copy() for r in old_rules]
    if fault:
        for rule in trial_rules:
            if (rule["hall"], rule["rid"]) == ("东馆", "P2"):
                rule["answer"] = "三号停车场"
    old = artifact("v1", Fraction(79, 100), old_rules)
    trial = artifact("v2", fit(train), trial_rules)
    if not Bundle(old, "v1").review(held)["ok"]:
        raise ValueError("旧版未通过六张卡，不能充当回退目标")
    Bundle(trial, "v2")
    meta = dict(audit=audit, held=held, train=train, fault=fault,
                baseline_mae=sum(abs(x-y) for x, y in held) / len(held))
    for name, value in (("v1", old), ("v2", trial), ("data", meta)):
        replace_json(folder / (name + ".json"), value)
    replace_json(folder / "route.json", {"canary": 0})
    return Venue(folder)


def request_id(row):
    if (type(row) is not dict or not isinstance(row.get("id"), str)
            or not ID.fullmatch(row["id"])):
        raise ValueError("回执 id 必须是 1 到 32 个英文字母、数字、下划线或短横线")
    return row["id"]


class Venue:
    """制品写好后只读。一个进程负责改入口，任意请求可读取入口。"""
    def __init__(self, folder):
        self.folder = Path(folder)
        self.route = self.folder / "route.json"
        self.data = read(self.folder / "data.json")
        if (type(self.data) is not dict or type(self.data.get("fault")) is not bool
                or self.data.get("held") != [[80, 65], [120, 95]]):
            raise ValueError("本次演练须使用约定的两张留出卡")
        self.bundles = {v: Bundle(read(self.folder / (v + ".json")), v) for v in ("v1", "v2")}
        self.limit()

    def limit(self):
        # 配置损坏属于服务异常，不能误报成来访者填错了表格。
        try:
            route = read(self.route)
        except ValueError as exc:
            raise RuntimeError("无法解析路由入口") from exc
        if (type(route) is not dict or set(route) != {"canary"}
                or type(route["canary"]) is not int or not 0 <= route["canary"] <= 100):
            raise RuntimeError("入口损坏")
        return route["canary"]

    def reviews(self, *, legacy=False):
        return {v: item.review(self.data["held"], legacy=legacy) for v, item in self.bundles.items()}

    def status(self):
        return {"canary": self.limit(), "stable": "v1", "candidate": "v2",
                "checks": self.reviews(), "exercise_fault": self.data["fault"]}

    def launch(self, limit, *, legacy=False):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("开放桶数须为一到一百的整数")
        # 仅 demo 的故障复现使用旧清单，普通发布始终包含南门测试。
        if legacy and (self.data["fault"] is not True or limit != 20):
            raise ValueError("五卡演练限定故障样本和二十个桶")
        if not all(row["ok"] for row in self.reviews(legacy=legacy).values()):
            raise ValueError("验收未通过，拒绝更改路由")
        replace_json(self.route, {"canary": limit})

    def rollback(self):
        if not self.reviews()["v1"]["ok"]:
            raise ValueError("旧版不满足恢复条件")
        if self.limit() != 0:
            replace_json(self.route, {"canary": 0})

    def _run(self, row, limit):
        ident = request_id(row)
        if set(row) != FIELDS:
            raise ValueError("请求必须且只能含 id、game、hall、day、booked、text")
        b = bucket(row["game"])
        bundle = self.bundles["v2" if b < limit else "v1"]
        people = bundle.forecast(row["booked"])
        action, answer, cite = bundle.index.ask(row["hall"], row["day"], row["text"])
        return dict(id=ident, game=row["game"], bucket=b, version=bundle.version,
                    predicted=people, action=action, answer=answer, cite=cite)

    def visit(self, row):
        return self._run(row, self.limit())

    def batch(self, rows):
        if type(rows) is not list or not 1 <= len(rows) <= 100:
            raise ValueError("批次须包含一到一百张请求")
        ids = [request_id(item) for item in rows]
        if len(set(ids)) != len(ids):
            raise ValueError("同批回执 id 不能重复")
        limit = self.limit()
        out = {}
        for item in sorted(rows, key=request_id):
            try:
                out[item["id"]] = self._run(item, limit)
            except ValueError as exc:
                out[item["id"]] = {"id": item["id"], "error": str(exc)}
        # 处理次序可以变，返回次序服从原始请求。
        return [out[ident] for ident in ids]


def demo(folder):
    """还原第 340 课。在每次切换之后重新读盘，验证重启后的行为。"""
    venue = initialize(folder, fault=True)
    probe = dict(id="S1", game="E02", hall="东馆", day=10, booked=100, text="南门停车")
    expected = CHECKS[-1][1]

    def answer(row):
        return row["action"], row["answer"], row["cite"]

    first = venue.reviews(legacy=True)
    venue.launch(20, legacy=True)
    try:
        live = Venue(folder)
        canary, control = live.batch([probe, dict(probe, id="S2", game="E03")])
        if answer(canary) == expected or answer(control) != expected:
            raise RuntimeError("故障演练未按预期复现，请检查两本手册")
    finally:
        venue.rollback()
    restored = Venue(folder)
    fixed = restored.visit(probe)
    if (fixed["version"] != "v1" or fixed["predicted"] != 79
            or answer(fixed) != expected or restored.reviews()["v2"]["ok"]):
        raise RuntimeError("撤回或新增用例核验失败")
    trace = dict(audit=venue.data["audit"], weight=str(live.bundles["v2"].weight),
                 baseline_mae=live.data["baseline_mae"], before=first,
                 canary=canary, control=control, replay=fixed, after=restored.status())
    replace_json(Path(folder) / "trace.json", trace)
    return trace


def main():
    parser = argparse.ArgumentParser(description="虚构球馆的本机模型服务")
    commands = parser.add_subparsers(dest="action", required=True)
    for action, help_text in (
        ("demo", "从空目录重现第340课，省略目录则自动清理"),
        ("init", "从虚构数据训练并写入两个正确版本，默认只开旧版"),
        ("check", "重读清单并回放两场客流和四个问题"),
        ("launch", "六张卡全部通过才允许改变新版流量"),
        ("rollback", "核对旧版后将新版流量归零"),
        ("serve", "在本机回环地址提供查询服务"),
    ):
        sub = commands.add_parser(action, help=help_text)
        sub.add_argument("--state", type=Path, required=action != "demo", help="本地演练目录")
        if action == "serve":
            sub.add_argument("--port", type=int, default=0, help="默认自动分配端口")
        if action == "launch":
            sub.add_argument("--percent", required=True, type=int, help="开放的桶数，1 到 100")
    args = parser.parse_args()
    if args.action == "demo":
        if args.state is None:
            with TemporaryDirectory() as tmp:
                print(dump(demo(tmp)))
        else:
            print(dump(demo(args.state)))
        return
    service = initialize(args.state) if args.action == "init" else Venue(args.state)
    if args.action == "launch":
        service.launch(args.percent)
    elif args.action == "rollback":
        service.rollback()
    elif args.action == "serve":
        from server import make_server
        if not 0 <= args.port <= 65535:
            parser.error("端口必须在 0 到 65535 之间")
        with make_server(service, args.port) as httpd:
            print(f"http://127.0.0.1:{httpd.server_port}", flush=True)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    print(dump(service.status()))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        raise SystemExit(f"演练未完成，{error}") from None
