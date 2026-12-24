"""学员可直接运行的离线验收。测试只向临时的本机服务发请求。"""
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from threading import Event
import unittest
from unittest.mock import patch

from engine import Bucket, Circuit, bucket, clean
from gateway import demo, platform, ticket
from net import HOST, call
from providers import FAST, DEEP, invoke


class ContractTests(unittest.TestCase):
    def test_bad_input(self):
        for data in (None, [], {}, ticket(extra=1), ticket(id=""),
                     ticket(tenant="no"), ticket(model="invented"), ticket(model=[]),
                     ticket(text="  "), ticket(image="map2"), ticket(game="中文"),
                     ticket(cap=False), ticket(cap=1.0), ticket(cap=0), ticket(cap=17),
                     ticket(deadline_ms=True), ticket(deadline_ms=-1)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                clean(data)

    def test_defaults_do_not_mutate_original(self):
        r = ticket()
        self.assertEqual(clean(r)["deadline_ms"], 80)
        self.assertNotIn("deadline_ms", r)

    def test_stable_group(self):
        self.assertEqual([bucket(g) for g in ("E01","E02","E03","E04","E16")],
                         [23,13,42,12,20])

    def test_price_crossing(self):
        self.assertEqual([(FAST.price(20,y),DEEP.price(20,y)) for y in (5,10,20)],
                         [(40,50),(60,60),(100,80)])

    def test_interval_refill(self):
        b = Bucket()
        self.assertEqual([b.take(t) for t in (0,0,250,500,1000,1000,9000,9000,9000)],
                         [0,0,750,500,0,1000,0,0,1000])
        with self.assertRaises(ValueError):
            b.take(8999)

    def test_consecutive_failures(self):
        c = Circuit()
        for i, state in enumerate(("busy","ok","timeout","busy")):
            c.finish(state, i)
        self.assertEqual(c.streak, 2)
        self.assertFalse(c.available(5002))
        self.assertTrue(c.available(5003))

    def test_single_probe(self):
        c = Circuit()
        c.finish("busy", 1)
        c.finish("busy", 10)
        self.assertTrue(c.begin(5010))
        self.assertFalse(c.available(5011))
        with self.assertRaises(RuntimeError):
            c.begin(5012)
        c.finish("busy", 5020)
        self.assertFalse(c.available(10019))
        self.assertTrue(c.begin(10020))
        c.finish("ok", 10030)
        self.assertEqual((c.streak,c.until,c.testing), (0,None,False))


class SimulationTests(unittest.TestCase):
    def test_lesson_480(self):
        d = demo()
        self.assertEqual(d["backend_calls"], {"快":3, "精":3})
        self.assertEqual([x["status"] for x in d["replies"]], [200,200,409,200,429,200,200])
        self.assertEqual(d["replies"][4]["retry_after"],"1")
        self.assertEqual(d["replies"][4]["receipt"]["wait_ms"],800)
        ledger = d["ledger"]
        self.assertEqual([r["outcome"] for r in ledger["arrivals"]],
                         ["admit","replay","conflict","admit","limited","admit","admit"])
        ok = [d["replies"][i]["receipt"] for i in (0,3,5,6)]
        self.assertEqual([r["path"] for r in ok], [["快","精"],["快","精"],["精"],["快"]])
        self.assertEqual([r["free_after"] for r in ok], [84,68,56,44])
        self.assertEqual([r["reserved"] for r in ok], [24,24,12,24])
        self.assertEqual([r["elapsed_ms"] for r in ok], [40,40,25,15])
        self.assertEqual([r["answer"] for r in ok], ["右侧"]*4)
        self.assertEqual([r["cost"] for r in ledger["attempts"]], [4,12,4,12,12,12])
        self.assertEqual([r["probe"] for r in ledger["attempts"]], [False]*5+[True])
        self.assertEqual(ledger["accounts"]["tickets"],
            dict(initial=100,free=44,frozen=0,supplier=56,deliveries=4,customer=48,unbilled=0))

    def test_repeated_full_replay(self):
        self.assertEqual(demo(), demo())

    def start(self, fast=(), deep=(), **options):
        self.ms = 0
        s = ExitStack()
        self.addCleanup(s.close)
        self.port, self.gw, self.services = s.enter_context(
            platform(fast, deep, clock=lambda: self.ms, **options))

    def ask(self, key="A1", **changes):
        code, body, _ = call(self.port, "/ask", ticket(key, **changes))
        return code, body

    def ledger(self):
        status, obj, _ = call(self.port, "/ledger")
        self.assertEqual(status, 200)
        return obj

    def account(self):
        return self.ledger()["accounts"]["tickets"]

    def test_normal(self):
        self.start()
        status, receipt = self.ask()
        self.assertEqual((status,receipt["answer"],receipt["path"]), (200,"右侧",["快"]))
        self.assertEqual(self.account()["free"], 88)

    def test_alias(self):
        self.start()
        r = self.ask(model="detail")[1]
        self.assertEqual((r["path"], r["reserved"]), (["精"],12))

    def test_vision_required(self):
        self.start()
        r = self.ask(image="east-map",text="绿区在哪")[1]
        self.assertEqual((r["answer"],r["path"],r["supplier"]), ("东侧",["精"],20))
        self.assertEqual(self.services[FAST].calls, 0)

    def test_window(self):
        self.start(initial=1000)
        self.assertEqual(self.ask(text="甲"*62)[0], 200)
        self.assertEqual(self.ask("B",text="甲"*63)[0], 422)
        self.assertEqual(len(self.ledger()["attempts"]), 1)

    def test_trial_sticky_tie(self):
        self.start(trial=20)
        self.assertEqual(self.ask(game="E02")[1]["path"], ["精"])
        self.assertEqual(self.ask("A2",game="E16")[1]["path"], ["快"])

    def test_lower_price_first(self):
        self.start()
        self.assertEqual(self.ask(cap=4)[1]["path"], ["精"])
        self.assertEqual(self.ask("A2",text="能给我查南门吗")[1]["path"], ["快"])

    def test_replay_does_not_charge(self):
        self.start()
        _, r1 = self.ask()
        _, r2 = self.ask(deadline_ms=80)
        self.assertEqual(r2, {**r1,"reused":True})
        self.assertEqual(self.account()["customer"], 12)
        self.assertEqual(self.services[FAST].calls, 1)

    def test_conflict(self):
        self.start()
        self.ask()
        for change in (dict(text="北门在哪"),dict(deadline_ms=40),dict(cap=3)):
            self.assertEqual(self.ask(**change)[0], 409)
        self.assertEqual(self.ask("A2")[0], 200)
        self.assertEqual(self.services[FAST].calls, 2)

    def test_tenant_isolation(self):
        self.start()
        self.ask()
        self.ask("A2")
        self.assertEqual(self.ask("A3")[0], 429)
        self.assertEqual(self.ask(tenant="clinic")[0], 200)
        self.assertEqual(self.account()["free"], 76)
        self.assertEqual(self.ledger()["accounts"]["clinic"]["free"], 88)

    def test_expiry_boundary(self):
        self.start()
        self.ask()
        self.ask("A2")
        self.ms = 999
        self.assertEqual(self.ask("A3")[1]["wait_ms"], 1)
        self.ms = 1000
        self.assertEqual(self.ask("A3")[0], 200)

    def test_insufficient_reservation(self):
        self.start(initial=23)
        self.assertEqual(self.ask()[0], 403)
        self.assertEqual(self.account()["free"], 23)
        self.assertEqual(self.ask(model="detail")[0], 200)

    def test_deadline_without_sending(self):
        self.start()
        self.assertEqual(self.ask(deadline_ms=14)[0], 504)
        self.assertEqual(self.services[FAST].calls,0)
        self.assertEqual(self.ask(deadline_ms=15)[0],200)

    def test_failover_budget_boundary(self):
        self.start(["busy","busy"])
        code, row = self.ask(deadline_ms=39)
        self.assertEqual((code,row["path"],row["supplier"]), (504,["快"],4))
        self.assertEqual(self.ask("A2",deadline_ms=40)[1]["path"],["快","精"])

    def test_failed_probe_resets_clock(self):
        self.start(["busy"]*3)
        self.ask()
        self.ms=100
        self.ask("A2")
        self.assertEqual(self.ledger()["circuits"]["快"]["until_ms"],5110)
        self.ms=5110
        self.assertEqual(self.ask("A3")[1]["path"], ["快","精"])
        self.assertEqual(self.ledger()["circuits"]["快"]["until_ms"],10120)

    def test_all_open(self):
        self.start(["busy"]*2, ["busy"]*2)
        self.assertEqual(self.ask()[0],503)
        self.assertEqual(self.ask("A2")[0],503)
        self.ms=1000
        self.assertEqual(self.ask("A3")[1]["state"], "cooling")
        self.assertEqual(len(self.ledger()["attempts"]),4)

    def test_partial_no_silent_failover(self):
        self.start(["partial"])
        code,r=self.ask()
        self.assertEqual((code,r["state"],r["answer"],r["customer"]), (502,"partial","右",0))
        self.assertEqual(self.services[DEEP].calls,0)
        self.assertEqual(self.account()["supplier"],8)

    def test_invalid_no_retry(self):
        self.start(["invalid"])
        self.assertEqual(self.ask()[0],400)
        self.assertEqual(self.services[DEEP].calls,0)
        self.assertEqual(self.account()["supplier"],0)

    def test_malformed_holds_budget(self):
        self.start(["malformed"])
        code, r = self.ask()
        self.assertEqual((code,r["state"],r["frozen"]), (502,"bad_reply",12))
        self.assertEqual(self.ledger()["pending"],["tickets/A1/1"])

    def test_missing_usage_after_delivery(self):
        self.start(["missing"])
        code,r = self.ask()
        self.assertEqual((code,r["customer"],r["answer"]), (200,None,"右侧"))
        self.assertEqual(self.account()["unbilled"], 1)
        self.assertEqual(self.account()["frozen"], 12)
        key = "tickets/A1/1"
        for wrong in [(True,2),(0,0),(4,3),(4,1)]:
            with self.assertRaises(ValueError):
                self.gw.reconcile(key,*wrong)
        self.assertTrue(self.gw.reconcile(key,4,2))
        self.assertFalse(self.gw.reconcile(key,4,2))
        with self.assertRaises(ValueError):
            self.gw.reconcile(key,4,1)
        self.assertEqual(self.account()["frozen"],0)
        self.assertEqual(self.account()["customer"],12)
        self.assertEqual(self.ledger()["pending"],[])
        self.assertTrue(self.ask()[1]["reused"])

    def test_timeout_ledger(self):
        self.start(["timeout"])
        code,r = self.ask()
        self.assertEqual((code,r["supplier"],r["frozen"]), (200,12,12))
        self.assertTrue(self.gw.reconcile("tickets/A1/1",4,0))
        self.assertEqual(self.account()["supplier"],16)
        self.assertEqual(self.account()["free"],84)
        with self.assertRaises(ValueError):
            self.gw.reconcile("tickets/X/1",4,2)

    def test_unconfirmed_zero(self):
        self.start(["timeout"])
        self.ask()
        self.assertEqual(self.account()["free"],76)
        self.gw.reconcile("tickets/A1/1",0,0)
        self.assertEqual(self.account()["free"],88)

    def test_transport_missing(self):
        self.start()
        with patch("engine.invoke", side_effect=OSError("模拟无应答")):
            self.assertEqual(self.ask()[0],502)
        self.assertEqual(len(self.ledger()["pending"]),2)
        self.assertEqual(self.account()["free"],76)

    def test_inflight_protection(self):
        self.start()
        entered, leave = Event(), Event()
        def slow(*args):
            entered.set()
            if not leave.wait(3):
                raise AssertionError("等待主线程超时")
            return invoke(*args)
        with patch("engine.invoke",slow), ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(self.ask)
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.ask()[1]["state"],"in_flight")
            finally:
                leave.set()
            self.assertEqual(first.result()[0],200)
        self.assertTrue(self.ask()[1]["reused"])
        self.assertEqual(self.services[FAST].calls,1)

    def test_http_contract(self):
        self.start()
        self.assertEqual(call(self.port,"/unknown")[0],404)
        self.assertEqual(self.ask(cap=False)[0],400)
        def post(body,media):
            conn=HTTPConnection(HOST,self.port,timeout=3)
            try:
                conn.request("POST","/ask",body,{"Content-Type":media})
                return conn.getresponse().status
            finally:
                conn.close()
        self.assertEqual(post(b'{}','text/plain'),415)
        self.assertEqual(post(b'{"id":"a","id":"b"}','application/json'),400)
        self.assertEqual(post(b' '*8193,'application/json'),413)
        self.assertEqual(self.ledger()["attempts"],[])


if __name__ == "__main__":
    unittest.main()
