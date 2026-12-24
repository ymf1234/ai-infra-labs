import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from desk import connect, check, request, approve, take, finish, suggest, remember


class Console(unittest.TestCase):
    def setUp(self):
        context = tempfile.TemporaryDirectory()
        self.addCleanup(context.cleanup)
        self.path = Path(context.name)/"球馆 #7.db"

    def call(self,*args,code=0):
        cmd = [sys.executable,"-B",str(Path(__file__).with_name("desk.py")),
               "--db",str(self.path),*map(str,args)]
        p = subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",timeout=15)
        self.assertEqual(p.returncode,code,p.stderr)
        if p.returncode==2:
            self.assertFalse(p.stdout)
            self.assertNotIn("Traceback",p.stderr)
            return
        return json.loads(p.stdout)

    def test_demo(self):
        data = self.call("demo")
        self.assertFalse(self.path.exists())
        self.assertEqual(data["first"],{"job":7,"gen":1,"until":3})
        self.assertEqual(data["second"],{"job":7,"gen":2,"until":6})
        self.assertEqual(data["events"][-1],[4,7,2,"debit"])
        self.assertEqual(data["after_forget"],{"ask":"请先选择场馆"})
        self.assertEqual(data["audit"]["jobs"],[[7,"done"]])
        self.assertEqual(data["audit"]["receipts"],1)
        self.assertEqual(data["audit"]["issues"],[])

    def test_new_process_each_step(self):
        self.call("check",code=2)
        self.assertFalse(self.path.exists())
        self.call("init")
        self.call("remember","甲","东馆",15,code=2)
        self.call("remember","甲","东馆",15,"--consent")
        self.assertEqual(self.call("suggest","甲",20)["free"],2)
        self.assertIn("ask",self.call("suggest","乙",20))
        self.call("request",7,"甲","东馆",20,1)
        self.assertIsNone(self.call("take"))
        self.call("approve",7,"甲","东馆",21,1,10,code=2)
        self.call("approve",7,"甲","东馆",20,1,10)
        self.assertEqual(self.call("take")["gen"],1)
        self.assertEqual(self.call("advance",3),3)
        self.assertEqual(self.call("take")["gen"],2)
        self.call("finish",7,1,code=2)
        self.assertEqual(self.call("advance",1),4)
        self.assertFalse(self.call("finish",7,2)["replayed"])
        self.assertTrue(self.call("finish",7,2)["replayed"])
        self.call("init",code=2)
        self.assertEqual(self.call("suggest","甲",20)["free"],1)
        self.assertEqual(self.call("forget","甲"),1)
        self.assertIn("ask",self.call("suggest","甲",20))
        self.assertEqual(len(self.call("events")),5)
        self.assertEqual(self.call("check")["issues"],[])

    def test_total_can_hide_wrong_order(self):
        with connect(self.path,init=True) as db:
            for i in [1,2,3]:
                scope=(i,"甲","东馆" if i<3 else "西馆",20,1)
                request(db,*scope)
                approve(db,*scope,5)
                take(db)
                finish(db,i,1)
            self.assertEqual(check(db)["issues"],[])
            db.execute("UPDATE events SET job=2 WHERE kind='debit' AND job=3")
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE kind='debit'").fetchone()[0],3)
        self.assertEqual(self.call("check",code=1)["issues"],["job-2","job-3"])

    def test_closed_hour(self):
        with connect(self.path,init=True) as db:
            remember(db,"甲","西馆",10,True)
            with self.assertRaises(ValueError):
                suggest(db,self.path,"甲",21)
            self.assertEqual(check(db)["jobs"],[])
