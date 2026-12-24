import contextlib
import http.server
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

import museum as m


@contextlib.contextmanager
def loopback(status=200):
    requests = []
    class MockHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def do_POST(self):
            length = int(self.headers["Content-Length"])
            data = json.loads(self.rfile.read(length))
            requests.append((self.path, data))
            if status == 200:
                ticket = data["rid"].split("-")[2]
                reply = dict(text=m.TICKETS[ticket][1],
                             meta_info=dict(id=data["rid"],prompt_tokens=70,cached_tokens=10,
                                            completion_tokens=2,finish_reason={"type":"stop"}))
                body = json.dumps(reply).encode()
            else:
                body = b'{}'
            self.send_response(status)
            if status == 302:
                self.send_header("Location","http://127.0.0.1:1/not-followed")
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    with http.server.HTTPServer(("127.0.0.1",0),MockHandler) as srv:
        worker = threading.Thread(target=srv.serve_forever,kwargs={"poll_interval":0.01},daemon=True)
        worker.start()
        try:
            yield srv.server_port, requests
        finally:
            srv.shutdown()
            worker.join()


class ReportTests(unittest.TestCase):
    def test_schedule_and_prompt(self):
        order = list(m.batches())
        self.assertEqual(len(set(order)),12)
        self.assertEqual(order[0],("AB","lamp","A"))
        self.assertEqual(order[6],("BA","lamp","B"))
        payloads = [m.payload("dry",k) for k in order]
        self.assertEqual(len({p["rid"] for p in payloads}),12)
        for key,body in zip(order,payloads):
            text = body["text"]
            fault = m.TICKETS[key[1]][0]
            self.assertEqual(text.index(fault) < text.index(m.RULE),key[2] == "A")
            self.assertEqual(body["sampling_params"],{"temperature":0,"max_new_tokens":16})
            self.assertIs(body["stream"],False)

    def test_expected(self):
        result = m.report(m.demo())
        self.assertEqual(result["faults"],[])
        self.assertEqual(result["mean_gain_ms"],10.0)
        self.assertEqual(result["scores"]["A"]["ratio"],0.125)
        self.assertEqual(result["scores"]["B"]["ratio"],0.625)
        self.assertEqual(result["decision"],"扩大验证")

    def test_reordered_results(self):
        b = m.demo()
        b["records"].reverse()
        self.assertEqual(m.report(b),m.report(m.demo()))

    def test_fault_matrix(self):
        for fault,why in [("label","工种不符"),("length","未自然停止"),
                          ("timeout","超时"),("lost","漏单"),("duplicate","重复")]:
            with self.subTest(fault=fault):
                s = m.report(m.demo(fault=fault))
                self.assertIn(why," ".join(s["faults"]))
                self.assertEqual(s["decision"],"保留旧版")

    def test_no_reward_for_missing_sample(self):
        result = m.report(m.demo(fault="lost"))
        self.assertIsNone(result["mean_gain_ms"])
        self.assertEqual(result["received"],11)

    def test_one_nanosecond_affects_gain_gate(self):
        data = m.demo()
        data["records"][1]["elapsed_ns"] += 1
        self.assertIn("平均收益不足",m.report(data)["faults"])

    def test_exact_deadline_and_compensated_timeout(self):
        bundle = m.demo()
        bundle["records"][0]["elapsed_ns"] = 100_000_000
        self.assertEqual(m.report(bundle)["faults"],[])
        result = m.report(m.demo(fault="timeout"))
        self.assertEqual(result["mean_gain_ms"],10)
        self.assertEqual(len(result["faults"]),1)
        self.assertIn("超时",result["faults"][0])

    def test_meta_schema(self):
        for k,v in [("id","misroute"),("prompt_tokens",0),("completion_tokens",17),
                    ("cached_tokens",1000),("cached_tokens",-1),("prompt_tokens",True),
                    ("finish_reason",None)]:
            with self.subTest(k=k,v=v):
                bundle=m.demo()
                bundle["records"][0]["response"]["meta_info"][k]=v
                self.assertTrue(m.report(bundle)["faults"])

    def test_bad_records(self):
        for value in [None,[],{},{"key":[[],0,1]},{"key":["AB","unknown","A"]}]:
            bundle = m.demo()
            bundle["records"][0]=value
            self.assertTrue(m.report(bundle)["faults"])
        with self.assertRaises(ValueError):
            m.report({"records":{}})

    def test_invalid_duration(self):
        for value in [None,0,-5,1.0,True]:
            bundle = m.demo()
            bundle["records"][0]["elapsed_ns"]=value
            self.assertIn("用时无效"," ".join(m.report(bundle)["faults"]))

    def test_prompt_drift(self):
        b=m.demo()
        b["records"][1]["body"]["sampling_params"]["max_new_tokens"]=8
        self.assertIn("请求条件漂移"," ".join(m.report(b)["faults"]))

    def test_io(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            path = str(Path(tmp)/"case.json")
            self.assertEqual(m.main(["--save",path]),0)
            self.assertEqual(m.main(["--read",path]),0)
            self.assertEqual(m.main(["--fault","duplicate"]),1)
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                m.main(["--save",path])
            self.assertEqual(json.loads(Path(path).read_text())["mode"],"教学回放")

    def test_loopback_transport(self):
        with loopback() as (port,received):
            bundle=m.probe(port,timeout=4)
        self.assertEqual([path for path,_ in received],["/generate"]*12)
        self.assertEqual([body for _,body in received],[r["body"] for r in bundle["records"]])
        for r in bundle["records"]:
            self.assertNotIn("error",r)
            self.assertGreater(r["elapsed_ns"],0)
            self.assertEqual(r["response"]["meta_info"]["id"],r["body"]["rid"])
        # No assumptions about machine timing or the speed of the mock.
        self.assertEqual(m.report(bundle)["scores"]["A"]["correct"],6)

    def test_no_redirect(self):
        with loopback(302) as (port,received):
            with self.assertRaisesRegex(ValueError,"HTTP 302"):
                m.request(port,{},3)
            self.assertEqual(len(received),1)

    def test_transport_error(self):
        with mock.patch.object(m,"request",side_effect=TimeoutError()):
            result=m.report(m.probe(12345))
        self.assertEqual(len(result["faults"]),12)
        self.assertIsNone(result["mean_gain_ms"])

    def test_bad_ports(self):
        for port in [-1,0,65536,"80"]:
            with self.assertRaises(ValueError):
                m.request(port,{},3)


if __name__ == "__main__":
    unittest.main()
