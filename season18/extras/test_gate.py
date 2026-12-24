"""轻量回归。覆盖五张固定卡、SSE 空行和本机 HTTP 回环。"""
import io
import itertools
import json
import math
import unittest
import gate as g

class Verdict(unittest.TestCase):
    def test_boundary(self):
        report = g.fixture()
        r = g.evaluate(report)
        self.assertEqual(r["accepted"],5)
        self.assertEqual(r["goodput_per_second"],5)
        self.assertEqual(r["verdict"],"进入复验")
    def test_slow_one_ms(self):
        r = g.evaluate(g.fixture("late"))
        self.assertEqual(r["issues"],{"4":["整体超时"]})
        self.assertEqual(r["accepted"],4)
    def test_early_one_ms(self):
        r = g.fixture()
        r["rows"][4]["first_ms"] = 41
        self.assertEqual(g.evaluate(r)["issues"],{"4":["首段超时"]})
    def test_identity(self):
        for k in ("drop","duplicate","short"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                g.evaluate(g.fixture(k))
    def test_termination(self):
        for k in ("wrong","eof","length"):
            self.assertEqual(g.evaluate(g.fixture(k))["accepted"],4)
    def test_bad_number(self):
        for t in (True,-1,math.nan,math.inf,200):
            report = g.fixture()
            report["rows"][0]["first_ms"] = t
            self.assertEqual(g.evaluate(report)["accepted"],4)
    def test_window(self):
        r = g.fixture()
        r["mode"] = "loopback"
        r["window_ms"] = 379
        self.assertIn("超出报告窗口",g.evaluate(r)["issues"]["4"])
        for t in [0,-1,math.nan,None]:
            r["window_ms"] = t
            with self.assertRaises(ValueError):
                g.evaluate(r)
    def test_hold_failure(self):
        r = g.fixture()
        r["rows"][0]["error"] = "超时"
        self.assertEqual(g.evaluate(r)["ratio"],0.8)
    def test_reply_permutations(self):
        r = g.fixture()
        for seq in itertools.permutations(r["rows"]):
            r["rows"] = list(seq)
            self.assertEqual(g.evaluate(r)["accepted"],5)
    def test_mode(self):
        with self.assertRaises(ValueError):
            g.config(workers=0)
        with self.assertRaises(ValueError):
            g.config(pattern="missing")

def sse(delta, finish=None):
    obj = {"model":"gym","choices":[{"index":0,"delta":delta,"finish_reason":finish}]}
    return ("data: "+json.dumps(obj,ensure_ascii=False)+"\r\n\r\n").encode()
DONE = b"data: [DONE]\n\n"
OK = sse({"role":"assistant"})+sse({"content":"北"})+sse({"content":"门"})+sse({},"stop")

class Protocol(unittest.TestCase):
    def test_no_role_timer(self):
        calls = iter([40])
        r = g.collect(io.BytesIO(OK+DONE),lambda:next(calls))
        self.assertEqual(r,dict(first_ms=40, text="北门", finish="stop",done=True))
    def test_error_frame(self):
        with self.assertRaises(ValueError):
            g.collect(io.BytesIO(OK+b'data: {"error":true}\n\n'+DONE),lambda:40)
    def test_no_done(self):
        with self.assertRaises(ValueError):
            g.collect(io.BytesIO(OK),lambda:40)
    def test_no_finish(self):
        with self.assertRaises(ValueError):
            g.collect(io.BytesIO(sse({"content":"北"})+DONE),lambda:40)
    def test_no_text(self):
        with self.assertRaises(ValueError):
            g.collect(io.BytesIO(sse({"content":"  "},"stop")+DONE),lambda:40)
    def test_multiline(self):
        self.assertEqual(list(g.events(io.BytesIO(b": ping\r\ndata: first\ndata: second\n\n"))),["first\nsecond"])
    def test_incomplete(self):
        with self.assertRaises(ValueError):
            list(g.events(io.BytesIO(b"data: one\n")))
    def test_loopback(self):
        with g.local_server() as port:
            for arrival in ("burst","steady"):
                report = g.run(port,"loopback",arrival,2)
                self.assertEqual([x["text"] for x in report["rows"]],g.GOLD)
                self.assertTrue(all(r["done"] and r["error"] is None for r in report["rows"]))
                self.assertTrue(all(0<=r["first_ms"]<=r["end_ms"] for r in report["rows"]))
                self.assertEqual(g.evaluate(report)["total"],5)
    def test_reject_redirect(self):
        # Validate the transport's exact 200 requirement without accessing any host.
        from unittest.mock import patch,MagicMock
        conn = MagicMock()
        conn.getresponse.return_value.status = 302
        with patch("gate.http.client.HTTPConnection",return_value=conn) as build:
            with self.assertRaises(ValueError):
                g.preflight(8001)
            self.assertEqual(build.call_count,1)
            build.assert_called_once_with("127.0.0.1",8001,timeout=12)
        conn.close.assert_called_once()

if __name__=="__main__":
    unittest.main()
