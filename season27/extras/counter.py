"""双店备货平台。单机课堂，整数计费，调用者提供单调递增的逻辑时钟。"""

import sqlite3
from contextlib import contextmanager, closing
from tempfile import TemporaryDirectory
from time import monotonic
from os import link
from collections import namedtuple
from math import gcd
from pathlib import Path

Lease = namedtuple("Lease", "shop key epoch version quantity num den")
SCHEMA = """
CREATE TABLE IF NOT EXISTS shops(
 shop TEXT PRIMARY KEY NOT NULL, max_open INTEGER NOT NULL CHECK(max_open>0),
 weight INTEGER NOT NULL CHECK(weight>0), deployed TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS models(
 shop TEXT NOT NULL REFERENCES shops(shop), version TEXT NOT NULL,
 num INTEGER NOT NULL CHECK(num>=0), den INTEGER NOT NULL CHECK(den>0),
 PRIMARY KEY(shop,version));
CREATE TABLE IF NOT EXISTS jobs(
 seq INTEGER PRIMARY KEY, shop TEXT NOT NULL, job TEXT NOT NULL,
 quantity INTEGER NOT NULL CHECK(quantity>=0), version TEXT NOT NULL,
 epoch INTEGER NOT NULL DEFAULT 0, lease_end INTEGER NOT NULL DEFAULT 0,
 result INTEGER CHECK(result IS NULL OR result>=0), UNIQUE(shop,job),
 FOREIGN KEY(shop,version) REFERENCES models(shop,version));
CREATE TABLE IF NOT EXISTS outbox(
 pos INTEGER PRIMARY KEY, shop TEXT NOT NULL, job TEXT NOT NULL,
 version TEXT NOT NULL, result INTEGER NOT NULL, fee INTEGER NOT NULL,
 sent INTEGER NOT NULL DEFAULT 0 CHECK(sent IN (0,1)), UNIQUE(shop,job),
 FOREIGN KEY(shop,job) REFERENCES jobs(shop,job));
CREATE TABLE IF NOT EXISTS receipts(
 shop TEXT NOT NULL, job TEXT NOT NULL, result INTEGER NOT NULL, fee INTEGER NOT NULL,
 PRIMARY KEY(shop,job), FOREIGN KEY(shop,job) REFERENCES jobs(shop,job));
CREATE TABLE IF NOT EXISTS rotation(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1), pos INTEGER NOT NULL);
INSERT OR IGNORE INTO rotation VALUES(1,0);
"""


def valid_id(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value) > 48:
        raise ValueError("编号须为 1 到 48 个字符，首尾不能有空格")
    return value


def amount(value, low=0, high=10**9):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("整数越界")
    return value


def fit(rows):
    """不带截距的最小二乘斜率，用分数表示。"""
    xx = xy = 0
    for x, y in rows:
        amount(x, 0, 10000)
        amount(y, 0, 10000)
        xx += x * x
        xy += x * y
    if not xx:
        raise ValueError("没有非零样本，请继续使用已验证的冷启动模型")
    g = gcd(xx, xy)
    return amount(xy // g), amount(xx // g, 1)


def predict(lease):
    return (lease.quantity * lease.num + lease.den - 1) // lease.den


def allocate(total, weights):
    """最大余数法分摊整数成本，同余数按店号顺序。"""
    amount(total)
    d = sum(amount(w) for w in weights.values())
    if not d:
        raise ValueError("缺少分摊依据")
    out = {s: total * w // d for s, w in weights.items()}
    for s in sorted(weights, key=lambda s: (-(total * weights[s] % d), s))[
        : total - sum(out.values())
    ]:
        out[s] += 1
    return out


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript(SCHEMA)
        except BaseException:
            self.db.close()
            raise

    @staticmethod
    def _verify_copy(db):
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"shops", "models", "jobs", "outbox", "receipts", "rotation"} <= tables:
            raise ValueError("快照缺少业务表")
        # 比较课堂建表定义，缺字段或丢失唯一约束的镜像不能参与接单。
        with closing(sqlite3.connect(":memory:")) as template:
            template.executescript(SCHEMA)
            for name, sql in template.execute(
                "SELECT name,sql FROM sqlite_master WHERE type='table'"
            ):
                actual = db.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)
                ).fetchone()
                if actual != (sql,):
                    raise ValueError("快照结构与本版工程不一致", name)
        if (
            db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("快照完整性检查失败")
        if not db.execute("SELECT pos FROM rotation WHERE singleton=1").fetchone():
            raise ValueError("快照缺少调度位置")
        if db.execute("""SELECT 1 FROM shops s LEFT JOIN models m
            ON s.shop=m.shop AND s.deployed=m.version WHERE m.version IS NULL""").fetchone():
            raise ValueError("快照中存在未登记的默认模型")

    @classmethod
    def restore(cls, path):
        # 只打开已有镜像，不执行建表语句。未确认的工单留给调用者重放。
        target = Path(path)
        if not target.is_file():
            raise FileNotFoundError(target)
        obj = cls.__new__(cls)
        obj.db = sqlite3.connect(
            target.resolve().as_uri() + "?mode=rw", uri=True, isolation_level=None, timeout=5
        )
        try:
            obj.db.execute("PRAGMA foreign_keys=ON")
            with obj.tx() as db:
                cls._verify_copy(db)
        except BaseException:
            obj.close()
            raise
        return obj

    def close(self):
        self.db.close()

    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def register(self, shop, slots, weight=1):
        with self.tx() as db:
            db.execute(
                "INSERT INTO shops VALUES(?,?,?,?)",
                (valid_id(shop), amount(slots, 1, 1000), amount(weight, 1, 8), "base"),
            )
            db.execute("INSERT INTO models VALUES(?,?,?,?)", (shop, "base", 1, 1))

    def train(self, shop, version, rows):
        num, den = fit(rows)
        with self.tx() as db:
            db.execute(
                "INSERT INTO models VALUES(?,?,?,?)", (valid_id(shop), valid_id(version), num, den)
            )
        return num, den

    def deploy(self, shop, version):
        valid_id(shop)
        valid_id(version)
        with self.tx() as db:
            if not db.execute(
                "SELECT 1 FROM models WHERE shop=? AND version=?", (shop, version)
            ).fetchone():
                raise LookupError("该店尚未登记此版")
            db.execute("UPDATE shops SET deployed=? WHERE shop=?", (version, shop))

    def submit(self, shop, key, quantity):
        valid_id(shop)
        valid_id(key)
        amount(quantity, 0, 1000000)
        with self.tx() as db:
            old = db.execute(
                "SELECT quantity,version FROM jobs WHERE shop=? AND job=?", (shop, key)
            ).fetchone()
            if old:
                if old[0] != quantity:
                    raise ValueError("同一张工单的输入发生改变")
                return old[1]
            row = db.execute("SELECT max_open,deployed FROM shops WHERE shop=?", (shop,)).fetchone()
            if not row:
                raise LookupError("未登记店号")
            count = db.execute(
                "SELECT count(*) FROM jobs WHERE shop=? AND result IS NULL", (shop,)
            ).fetchone()[0]
            if count >= row[0]:
                raise OverflowError("此店的未完成工单已满")
            db.execute(
                "INSERT INTO jobs(shop,job,quantity,version) VALUES(?,?,?,?)",
                (shop, key, quantity, row[1]),
            )
            return row[1]

    def claim(self, now, ttl=5):
        amount(now, 0, 10**12)
        amount(ttl, 1)
        amount(now + ttl, 1, 10**12)
        with self.tx() as db:
            slots = [
                s
                for s, w in db.execute("SELECT shop,weight FROM shops ORDER BY shop")
                for _ in range(w)
            ]
            pos = db.execute("SELECT pos FROM rotation WHERE singleton=1").fetchone()[0]
            for i in range(len(slots)):
                j = (i + pos) % len(slots)
                row = db.execute(
                    """SELECT j.shop,j.job,j.epoch+1,j.version,j.quantity,m.num,m.den
                 FROM jobs AS j JOIN models AS m ON (j.shop=m.shop AND j.version=m.version)
                 WHERE j.shop=? AND j.result IS NULL AND j.lease_end<=?
                 ORDER BY j.seq LIMIT 1""",
                    (slots[j], now),
                ).fetchone()
                if row:
                    t = Lease(*row)
                    db.execute(
                        "UPDATE jobs SET epoch=?,lease_end=? WHERE shop=? AND job=?",
                        (t.epoch, now + ttl, t.shop, t.key),
                    )
                    db.execute(
                        "UPDATE rotation SET pos=? WHERE singleton=1", ((j + 1) % len(slots),)
                    )
                    return t
            return None

    def finish(self, t, now):
        amount(now, 0, 10**12)
        if type(t) is not Lease or any(
            type(x) is not int for x in (t.epoch, t.quantity, t.num, t.den)
        ):
            return False
        if type(t.shop) is not str or type(t.key) is not str or type(t.version) is not str:
            return False
        with self.tx() as db:
            current = db.execute(
                """SELECT j.shop,j.job,j.epoch,j.version,j.quantity,m.num,m.den
              FROM jobs j JOIN models m ON j.shop=m.shop AND j.version=m.version
              WHERE j.shop=? AND j.job=? AND j.result IS NULL AND j.lease_end>? AND j.epoch>0""",
                (t.shop, t.key, now),
            ).fetchone()
            if current != t:
                return False
            units = predict(Lease(*current))
            updated = db.execute(
                """UPDATE jobs SET result=? WHERE shop=? AND job=?
             AND epoch=? AND lease_end>? AND result IS NULL""",
                (units, t.shop, t.key, t.epoch, now),
            )
            if updated.rowcount != 1:
                return False
            db.execute(
                "INSERT INTO outbox(shop,job,version,result,fee) VALUES(?,?,?,?,?)",
                (t.shop, t.key, t.version, units, 2 + units),
            )
            return True

    def deliver(self, lose_ack=False):
        # 收件人与发送方分两次提交。丢失确认时重新投递同一个键。
        with self.tx() as db:
            r = db.execute("""SELECT pos,shop,job,result,fee FROM outbox WHERE sent=0
                            ORDER BY pos LIMIT 1""").fetchone()
            if not r:
                return None
            source = db.execute(
                """SELECT j.result, j.version, o.version
               FROM jobs j JOIN outbox o ON (j.shop=o.shop AND j.job=o.job)
               WHERE o.pos=?""",
                (r[0],),
            ).fetchone()
            if (
                not source
                or type(r[3]) is not int
                or type(r[4]) is not int
                or source[0] != r[3]
                or source[1] != source[2]
                or r[4] != 2 + r[3]
            ):
                raise ValueError("发件箱与工单不符")
            db.execute(
                """INSERT INTO receipts VALUES(?,?,?,?)
                          ON CONFLICT(shop,job) DO NOTHING""",
                r[1:],
            )
            copy = db.execute(
                "SELECT result,fee FROM receipts WHERE shop=? AND job=?", r[1:3]
            ).fetchone()
            if copy != r[3:]:
                raise ValueError("回执和发件箱不一致")
        if not lose_ack:
            with self.tx() as db:
                db.execute("UPDATE outbox SET sent=1 WHERE pos=?", (r[0],))
        return r[1:3]

    def report(self, shop):
        return self.db.execute(
            """SELECT j.job,j.version,j.result,r.fee
          FROM jobs j LEFT JOIN receipts r ON j.shop=r.shop AND j.job=r.job
          WHERE j.shop=? ORDER BY j.seq""",
            (valid_id(shop),),
        ).fetchall()

    def snapshot(self, path):
        # 不在写事务内等待自身释放锁。校验通过后才让目标文件名可见。
        if self.db.in_transaction:
            raise RuntimeError("请先提交或回滚当前事务再备份")
        target = Path(path)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        expiry = monotonic() + 5

        def watch(status, _remaining, _total):
            if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) and monotonic() >= expiry:
                raise TimeoutError("等待备份锁超时")

        with TemporaryDirectory(prefix=".snapshot-", dir=target.parent) as tmp:
            candidate = Path(tmp) / "mirror.db"
            with closing(sqlite3.connect(candidate)) as mirror:
                self.db.backup(mirror, progress=watch, pages=128, sleep=0.05)
                self._verify_copy(mirror)
            # 同一文件系统的硬链接在目标已存在时会失败，不会覆盖旧备份。
            link(candidate, target)

    def check_delivery(self):
        # 同一个数据库快照覆盖核账、外键检查和汇总，防止跨时刻拼账。
        with self.tx() as db:
            bad = db.execute("""SELECT j.shop,j.job FROM jobs j
              LEFT JOIN outbox o ON o.shop=j.shop AND o.job=j.job
              LEFT JOIN receipts r ON j.shop=r.shop AND j.job=r.job
              JOIN models m ON m.shop=j.shop AND m.version=j.version
              WHERE j.result IS NULL
              OR typeof(j.quantity)<>'integer' OR j.quantity NOT BETWEEN 0 AND 1000000
              OR typeof(m.num)<>'integer' OR m.num NOT BETWEEN 0 AND 1000000000
              OR typeof(m.den)<>'integer' OR m.den NOT BETWEEN 1 AND 1000000000
              OR typeof(j.result)<>'integer' OR typeof(o.result)<>'integer'
              OR typeof(r.result)<>'integer' OR typeof(o.fee)<>'integer'
              OR typeof(r.fee)<>'integer' OR j.result<>(j.quantity*m.num+m.den-1)/m.den
              OR o.sent IS NOT 1 OR j.version IS NOT o.version OR j.result IS NOT o.result
              OR o.result IS NOT r.result OR o.fee IS NOT r.fee OR o.fee<>2+j.result""").fetchall()
            if db.execute("PRAGMA foreign_key_check").fetchone() or bad:
                raise ValueError("未交付或账实不符", bad)
            return db.execute("SELECT count(*),coalesce(sum(fee),0) FROM receipts").fetchone()
