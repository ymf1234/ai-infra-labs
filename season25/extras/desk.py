"""Trusted host console. Only tools_stdio.py is exposed to an MCP client."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from tools_stdio import HALLS, HOURS

LEASE, LIMIT = 3, 2
TEAMS = ("甲", "乙", "丙")
SCHEMA = """
CREATE TABLE clock(t INTEGER NOT NULL);
INSERT INTO clock VALUES (0);
CREATE TABLE stock(hall TEXT, hour INTEGER, initial INTEGER NOT NULL,
 free INTEGER NOT NULL CHECK(free BETWEEN 0 AND initial), PRIMARY KEY(hall,hour));
INSERT INTO stock VALUES ('东馆',20,2,2),('西馆',20,1,1),('东馆',21,1,1);
CREATE TABLE preference(team TEXT PRIMARY KEY, hall TEXT, expiry INTEGER);
CREATE TABLE jobs(id INTEGER PRIMARY KEY,team TEXT,hall TEXT,hour INTEGER,qty INTEGER,
 state TEXT NOT NULL, gen INTEGER DEFAULT 0, until_tick INTEGER DEFAULT 0,
 queued INTEGER, FOREIGN KEY(hall,hour) REFERENCES stock(hall,hour));
CREATE TABLE permits(job INTEGER PRIMARY KEY REFERENCES jobs(id),team TEXT,hall TEXT,
 hour INTEGER,qty INTEGER,expiry INTEGER,consumed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE receipt(job INTEGER PRIMARY KEY REFERENCES jobs(id),team TEXT,hall TEXT,
 hour INTEGER,qty INTEGER,gen INTEGER);
CREATE TABLE events(seq INTEGER PRIMARY KEY,t INTEGER,job INTEGER,gen INTEGER,kind TEXT);
"""


class Stop(ValueError):
    """A deliberate refusal by local policy."""


def require(ok, message):
    if not ok:
        raise Stop(message)


def integer(n, low=1, high=1_000_000):
    require(type(n) is int and low <= n <= high, "整数超出范围")
    return n


def subject(team):
    require(team in TEAMS, "未知队伍")
    return team


def scope(j, team, hall, hour, qty):
    require(hall in HALLS and type(hour) is int and hour in HOURS, "无此场次")
    return integer(j), subject(team), hall, hour, integer(qty, 1, 2)


@contextmanager
def connect(path, init=False):
    uri = Path(path).resolve().as_uri() + ("?mode=rwc" if init else "?mode=rw")
    db = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        if init:
            db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nCOMMIT;")
        yield db
    finally:
        db.close()


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db.execute("SELECT t FROM clock").fetchone()[0]
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def event(db, tick, j, gen, kind):
    return db.execute("INSERT INTO events(t,job,gen,kind) VALUES(?,?,?,?)", (tick,j,gen,kind)).lastrowid


def advance(db, delta):
    with write(db) as t:
        t += integer(delta)
        db.execute("UPDATE clock SET t=?", (t,))
        db.execute("DELETE FROM preference WHERE expiry<=?", (t,))
    return t


def remember(db, team, hall, ttl, consent=False):
    require(consent is True and hall in HALLS, "需要明确同意及已知场馆")
    with write(db) as t:
        expiry = t + integer(ttl)
        db.execute("""INSERT INTO preference VALUES(?,?,?)
                   ON CONFLICT(team) DO UPDATE SET hall=excluded.hall,expiry=excluded.expiry""",
                   (subject(team),hall,expiry))
    return {"expires": expiry}


def forget(db, team):
    with write(db):
        return db.execute("DELETE FROM preference WHERE team=?", (subject(team),)).rowcount


def preference(db, team):
    row = db.execute("SELECT hall FROM preference,clock WHERE team=? AND expiry>t",
                     (subject(team),)).fetchone()
    return row[0] if row else None


def request(db, *values):
    action = scope(*values)
    j = action[0]
    with write(db) as t:
        previous = db.execute("SELECT id,team,hall,hour,qty,state FROM jobs WHERE id=?", (j,)).fetchone()
        if previous:
            require(previous[:5]==action, "同号异参")
            return previous[-1]
        require(db.execute("SELECT 1 FROM stock WHERE hall=? AND hour=?",action[2:4]).fetchone(),
                "场次未开放")
        db.execute("INSERT INTO jobs(id,team,hall,hour,qty,state) VALUES(?,?,?,?,?,'waiting')",action)
        event(db,t,j,0,"request")
    return "waiting"


def approve(db, j, team, hall, hour, qty, ttl):
    action = scope(j,team,hall,hour,qty)
    with write(db) as t:
        row = db.execute("SELECT id,team,hall,hour,qty,state FROM jobs WHERE id=?", (j,)).fetchone()
        require(row and row[:5]==action and row[-1]=="waiting","确认与待办不符")
        db.execute("INSERT INTO permits(job,team,hall,hour,qty,expiry) VALUES(?,?,?,?,?,?)",
                   (*action,t+integer(ttl)))
        seq = event(db,t,j,0,"approve")
        db.execute("UPDATE jobs SET state='ready',queued=? WHERE id=?", (seq,j))
    return "ready"


def take(db):
    """FIFO by approval sequence. An expired lease gets at most one takeover."""
    with write(db) as t:
        rows = db.execute("""SELECT id,gen,expiry FROM jobs JOIN permits ON job=id
                         WHERE state='ready' OR (state='leased' AND until_tick<=?)
                         ORDER BY queued,id""",(t,)).fetchall()
        for j,g,end in rows:
            if end <= t or g >= LIMIT:
                db.execute("UPDATE jobs SET state='manual' WHERE id=?",(j,))
                event(db,t,j,g,"expired" if end<=t else "limit")
                continue
            until = min(end,t+LEASE)
            db.execute("UPDATE jobs SET state='leased',gen=?,until_tick=? WHERE id=?",
                       (g+1,until,j))
            event(db,t,j,g+1,"lease")
            return {"job":j,"gen":g+1,"until":until}
    return None


def finish(db, j, gen, *, after_debit=None):
    """The interruption hook can only be passed by test code, never via MCP or CLI."""
    integer(j)
    integer(gen,1,LIMIT)
    with write(db) as t:
        row = db.execute("SELECT team,hall,hour,qty,state,gen,until_tick FROM jobs WHERE id=?",
                         (j,)).fetchone()
        require(row and row[5]==gen, "旧代次或未知任务")
        team,hall,hour,qty,state,_,until = row
        grant = db.execute("SELECT team,hall,hour,qty,expiry,consumed FROM permits WHERE job=?",
                           (j,)).fetchone()
        require(grant and grant[:4]==row[:4], "授权内容不符")
        prev = db.execute("SELECT team,hall,hour,qty,gen FROM receipt WHERE job=?",(j,)).fetchone()
        if state == "done":
            require(prev==(*row[:4],gen) and grant[-1]==1, "完成证据缺失")
            return {"receipt":j, "replayed":True}
        require(state=="leased" and t<until and t<grant[4], "未领取或已过期")
        require(not prev and not grant[-1], "消费记录冲突")
        changed = db.execute("UPDATE stock SET free=free-? WHERE hall=? AND hour=? AND free>=?",
                             (qty,hall,hour,qty)).rowcount
        if changed == 0:
            db.execute("UPDATE jobs SET state='manual' WHERE id=?",(j,))
            event(db,t,j,gen,"unavailable")
            return {"manual":j}
        if after_debit:
            after_debit()
        db.execute("INSERT INTO receipt VALUES(?,?,?,?,?,?)",(j,team,hall,hour,qty,gen))
        db.execute("UPDATE permits SET consumed=1 WHERE job=?",(j,))
        db.execute("UPDATE jobs SET state='done' WHERE id=?",(j,))
        event(db,t,j,gen,"debit")
    return {"receipt":j,"replayed":False}


def check(db):
    """Check a consistent read snapshot of per-order events, receipts and inventory."""
    db.execute("BEGIN")
    try:
        issues = []
        jobs = db.execute("SELECT id,team,hall,hour,qty,state,gen FROM jobs ORDER BY id").fetchall()
        for j,team,hall,hour,qty,state,gen in jobs:
            debits = db.execute("SELECT gen FROM events WHERE job=? AND kind='debit'",(j,)).fetchall()
            r = db.execute("SELECT team,hall,hour,qty,gen FROM receipt WHERE job=?",(j,)).fetchone()
            a = db.execute("SELECT team,hall,hour,qty,consumed FROM permits WHERE job=?",(j,)).fetchone()
            done = state == "done"
            if (state not in ("waiting","ready","leased","done","manual") or
                    debits != ([(gen,)] if done else []) or
                    r != ((team,hall,hour,qty,gen) if done else None) or
                    a != (None if state=="waiting" else (team,hall,hour,qty,int(done)))):
                issues.append(f"job-{j}")
        if db.execute("PRAGMA foreign_key_check").fetchone() or db.execute(
                "SELECT 1 FROM events WHERE job NOT IN (SELECT id FROM jobs)").fetchone():
            issues.append("orphan")
        from client import CAPACITY
        stock = []
        baseline = {}
        for h,k,n,f in db.execute("SELECT hall,hour,initial,free FROM stock ORDER BY hall,hour"):
            baseline[h,k] = n
            used = db.execute("SELECT COALESCE(SUM(qty),0) FROM receipt WHERE hall=? AND hour=?",
                              (h,k)).fetchone()[0]
            if n-f != used:
                issues.append(f"{h}-{k}")
            stock.append((h,k,f))
        if baseline != CAPACITY:
            issues.append("capacity")
        return {"issues":issues, "stock":stock, "jobs":[(x[0],x[5]) for x in jobs],
                "receipts":db.execute("SELECT COUNT(*) FROM receipt").fetchone()[0]}
    finally:
        db.execute("ROLLBACK")
def suggest(db, path, team, hour):
    from client import lookup
    hall = preference(db, team)
    if hall is None:
        return {"ask": "请先选择场馆"}
    result = lookup(path,hall,hour)
    require(hall == preference(db,team), "查询期间偏好已变化，请重试")
    return result


def demo():
    with TemporaryDirectory() as folder:
        path = Path(folder)/"球馆.db"
        case = (7, "甲", "东馆", 20, 1)
        with connect(path,init=True) as db:
            remember(db,"甲","东馆",15,consent=True)
            hint = suggest(db,path,"甲",20)
            request(db,*case)
            try:
                approve(db,7,"甲","东馆",21,1,10)
            except Stop as e:
                changed = str(e)
            else:
                raise AssertionError("改签未拦截")
            approve(db,*case,10)
            first = take(db)
        with connect(path) as db:
            advance(db,3)
            second = take(db)
            advance(db,1)
            try:
                finish(db,7,1)
            except Stop as e:
                stale = str(e)
            else:
                raise AssertionError("旧代次未拦截")
            issued = finish(db,7,2)
        with connect(path) as db:
            reply = finish(db,7,2)
            forget(db,"甲")
            after = suggest(db,path,"甲",20)
            audit = check(db)
            events = db.execute("SELECT t,job,gen,kind FROM events ORDER BY seq").fetchall()
        require(not audit["issues"] and audit["receipts"]==1 and ("东馆",20,1) in audit["stock"],
                "库存与回执不一致")
        return dict(hint=hint, change=changed, first=first, second=second, stale=stale,
                    issued=issued, reply=reply, after_forget=after, audit=audit, events=events)


def main():
    parser = argparse.ArgumentParser(description="单日球馆助手，可信柜台命令，时间由 advance 推进")
    parser.add_argument("--db", type=Path, help="已有或要新建的本地 SQLite 文件")
    commands = parser.add_subparsers(dest="op", required=True)
    types = dict(team=str,hall=str,hour=int,job=int,qty=int,gen=int,ttl=int,delta=int)
    actions = {
        "init":(None,""), "demo":(None,""), "remember":(remember,"team hall ttl"),
        "forget":(forget,"team"), "suggest":(suggest,"team hour"),
        "request":(request,"job team hall hour qty"), "approve":(approve,"job team hall hour qty ttl"),
        "take":(take,""), "finish":(finish,"job gen"), "advance":(advance,"delta"),
        "check":(check,""), "events":(None,""),
    }
    for name,(_,fields) in actions.items():
        p = commands.add_parser(name)
        for field in fields.split():
            p.add_argument(field,type=types[field])
        if name=="remember":
            p.add_argument("--consent",action="store_true")
    opts = parser.parse_args()
    try:
        if opts.op=="demo":
            result = demo()
        else:
            if opts.db is None:
                parser.error("请在子命令之前指定 --db 文件")
            fn,fields = actions[opts.op]
            args = [getattr(opts,k) for k in fields.split()]
            with connect(opts.db,init=opts.op=="init") as db:
                if opts.op=="init":
                    result = check(db)
                elif opts.op=="events":
                    result = db.execute("SELECT seq,t,job,gen,kind FROM events ORDER BY seq").fetchall()
                elif opts.op=="remember":
                    result = fn(db,*args,consent=opts.consent)
                elif opts.op=="suggest":
                    result = fn(db,opts.db,*args)
                else:
                    result = fn(db,*args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(opts.op=="check" and bool(result["issues"]))
    except (sqlite3.Error, ValueError, OSError) as exc:
        parser.exit(2, f"停止办理，{exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
