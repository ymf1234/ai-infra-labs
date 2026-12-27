"""标准库测试。SQLite 和配对计时的样本全部为自编边界用例。"""
import sqlite3
import unittest
from random import Random
import evidence
import lab
import target
import timeline


def database(with_count=False):
    db=sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE NVTX_EVENTS(start,end,eventType,globalTid,text,textId);
    CREATE TABLE StringIds(id,value);
    CREATE TABLE CUPTI_ACTIVITY_KIND_KERNEL(start,end,deviceId,contextId,globalPid,
        streamId,correlationId,shortName);
    CREATE TABLE CUPTI_ACTIVITY_KIND_MEMCPY(start,end,deviceId,contextId,globalPid,
        streamId,correlationId,bytes,copyKind);
    CREATE TABLE ENUM_CUDA_MEMCPY_OPER(id,name,label);
    INSERT INTO StringIds VALUES(1,'mul'),(2,'add'),(3,'compute');
    INSERT INTO NVTX_EVENTS VALUES(1000,121000,59,1,'request',NULL),
      (1100,9000,59,1,'h2d',NULL),(10000,42000,59,1,NULL,3),
      (43000,99000,59,1,'d2h',NULL);
    INSERT INTO ENUM_CUDA_MEMCPY_OPER VALUES(1,'HTOD','up'),(2,'DTOH','down');
    INSERT INTO CUPTI_ACTIVITY_KIND_KERNEL VALUES(48000,56000,0,1,1,7,11,1),
      (68000,76000,0,1,1,7,12,2);
    INSERT INTO CUPTI_ACTIVITY_KIND_MEMCPY VALUES(11000,27000,0,1,1,7,20,131072,1),
      (27000,43000,0,1,1,7,21,131072,1),(81000,97000,0,1,1,7,22,131072,2);
    """)
    if with_count:
        db.execute("ALTER TABLE CUPTI_ACTIVITY_KIND_MEMCPY ADD COLUMN copyCount DEFAULT 1")
        db.execute("UPDATE CUPTI_ACTIVITY_KIND_MEMCPY SET copyCount=2 WHERE correlationId=20")
    return db


def paired():
    return [dict(a=a,b=b,pair=p,position=o,case=c,input_id="demo",output_id=c,
                 host_us=100 if c==a else 80) for a,b,p,o,c in target.schedule()]


class Verify(unittest.TestCase):
    def test_all(self):
        data=lab.read("results.json")
        self.assertEqual(list(data),list(map(str,range(741,761))))
        for n,r in data.items():
            self.assertEqual(len(lab.verify(n,r)),5)

    def test_report_checks(self):
        r=lab.read("reports.json")
        for name,h in evidence.FILES.items():
            self.assertEqual(r[name]["sha256"],h)
        a,b=[r[k] for k in evidence.FILES if k.endswith(".ncu-rep")]
        self.assertNotEqual(a["command"].split()[1], b["command"].split()[1])
        self.assertEqual(a["dram_sectors"]-a["l2_miss"],568)
        self.assertEqual(lab.replay(754)[2].splitlines()[0],str(a["stall_percent"]))
        self.assertEqual(lab.replay(754)[4].splitlines()[1],str(b["stall_percent"]))
        self.assertEqual(lab.replay(760)[1],"[192.0, 76.0]\n2.53\n60.4")

    def test_cpu_evidence(self):
        data=lab.read("cpu.json")
        self.assertEqual(data["mode"],"cpu")
        self.assertEqual([g["n"] for g in data["groups"]],list(target.SIZES))
        for group in data["groups"]:
            checks=group["correctness"]
            self.assertEqual([r["case"] for r in checks],list(target.CASES))
            self.assertEqual(len({r["input_id"] for r in checks}),1)
            self.assertEqual(checks[0]["output_id"],checks[1]["output_id"])
            for r in checks:
                self.assertLessEqual(r["max_abs_error"],target.ATOL)
                self.assertNotIn("host_us",r)

    def test_t1(self):
        events=[(s,e) for _,s,e in timeline.DEMO]
        self.assertEqual(timeline.coverage(120,events)["uncovered"],56)
        self.assertEqual(timeline.coverage(120,events+[(58,65)])["uncovered"],49)
        with self.assertRaises(ValueError):
            timeline.coverage(1,[(2,1)])

    def test_interval_crosscheck(self):
        random=Random(22)
        for _ in range(500):
            events=[sorted(random.choices(range(-20,145),k=2)) for _ in range(random.randrange(15))]
            expected=sum(any(s<=x<e for s,e in events) for x in range(120))
            self.assertEqual(timeline.coverage(120,events)["covered"],expected)

    def test_sqlite(self):
        for use_count in [True,False]:
            db=database(use_count)
            try:
                r=timeline.inspect(db)
                self.assertEqual(r["coverage_ns"]["uncovered"],56000)
                self.assertEqual(r["activity"][0]["count"],2 if use_count else 1)
                self.assertEqual(len(r["activity"]),5)
            finally:db.close()

    def test_sqlite_rejects(self):
        for sql in ["DELETE FROM CUPTI_ACTIVITY_KIND_MEMCPY WHERE copyKind=2",
                    "UPDATE NVTX_EVENTS SET end=NULL WHERE text='request'",
                    "UPDATE CUPTI_ACTIVITY_KIND_KERNEL SET deviceId=2",
                    "UPDATE CUPTI_ACTIVITY_KIND_KERNEL SET end=220000"]:
            db=database()
            try:
                db.execute(sql)
                with self.assertRaises(ValueError):timeline.inspect(db)
            finally: db.close()

    def test_order(self):
        rows=paired()
        self.assertEqual(len(rows)*len(target.SIZES),240)
        for a,b in target.PAIRS:
            self.assertEqual(sum(r["a"]==a and r["position"]==0 and r["case"]==a for r in rows),10)
        for k,r in target.summarize(rows).items():
            self.assertEqual(r["speedup_by_median"],1.25)
            self.assertEqual(r["paired_delta_median_us"],20)
        self.assertEqual(target.stats(list(range(1,21)))["p95_us"],19)

    def test_invalid_measures(self):
        for key,val in [("host_us",float("nan")),("host_us",-1),("input_id","new"),("pair",9)]:
            rows=paired()
            rows[3][key]=val
            with self.assertRaises(ValueError):target.summarize(rows)
        with self.assertRaises(ValueError):target.summarize(paired()[:-1])


if __name__=="__main__":
    unittest.main()
