"""No files are written in the course directory. Test HTTP on loopback only."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
import lab
from tiny import ROOT, WEIGHTS, sample, trajectory, schedule, moon, grid, overlap, mix, alpha
from service import Queue, server, EVENT, SIZES


class Numerics(unittest.TestCase):
    def test_noise_endpoints(self):
        z = moon()
        self.assertEqual(mix(z, [1]*64, 0), z)
        self.assertTrue(all(alpha(t)<alpha(t-1) for t in range(1,33)))
        self.assertLess(alpha(32),.003)

    def test_schedule(self):
        for steps in range(1,33):
            times = schedule(steps)
            self.assertEqual([times[0],times[-1],len(times)],[32,0,steps+1])
            self.assertTrue(all(t>s for t,s in zip(times,times[1:])))

    def test_bad_inputs(self):
        for args in [dict(steps=0),dict(steps=33),dict(steps=True),dict(guide=6),
                     dict(eta=-1), dict(label="星空")]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                sample(**args)

    def test_seed(self):
        self.assertEqual(sample(),sample())
        self.assertNotEqual(sample(),sample(seed=45))
        self.assertEqual(sample(eta=1), sample(eta=1))
        self.assertNotEqual(sample(),sample(eta=1))

    def test_labels_and_guidance(self):
        self.assertEqual(sample(guide=0,label="圆月"),sample(guide=0,label="弯道"))
        self.assertNotEqual(sample(label="圆月"),sample(label="弯道"))

    def test_real_trajectory(self):
        states = list(trajectory())
        self.assertEqual([sum(i>0 for i in z) for t,z in states],[36,33,29,26,26,22,23,20,20])
        self.assertEqual(overlap(states[-1][1],moon()),.7143)
        self.assertTrue(all(-1<=x<=1 for x in states[-1][1]))

    def test_training_record(self):
        weights=json.loads(WEIGHTS.read_text())
        self.assertEqual(weights["device"],"cpu")
        self.assertLess(weights["test_mse"]["4000"],weights["test_mse"]["0"])
        self.assertEqual([(len(w),len(w[0]),len(b)) for w,b in weights["layers"]],
                         [(96,68,96),(96,96,96),(64,96,64)])

    def test_intersection(self):
        self.assertEqual(overlap(moon(),moon()),1)
        self.assertEqual(overlap([1,-1],[-1,1]),0)


class Requests(unittest.TestCase):
    def test_reject_invalid(self):
        q=Queue()
        for args in [dict(time="19:60"),dict(key="../demo"),dict(seed=-1),dict(label="图案")]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                q.submit(**dict({"key":"first"},**args))
        self.assertFalse(q.jobs)

    def test_duplicate(self):
        q=Queue(limit=1)
        req=q.submit("A")
        self.assertIs(q.submit("A"),req)
        with self.assertRaises(ValueError):
            q.submit("A",time="20:00")
        with self.assertRaises(OverflowError):
            q.submit("B")

    def test_waiting_cancel(self):
        q=Queue()
        q.submit("A")
        q.submit("B")
        self.assertEqual(q.cancel("A")["state"],"cancelled")
        self.assertEqual(q.tick()["key"],"B")
        self.assertEqual(q.jobs["A"]["done"],0)
        with self.assertRaises(ValueError):
            q.render("A","wide")

    def test_running_cancel(self):
        q=Queue(limit=1)
        job=q.submit("A")
        q.tick()
        q.tick()
        self.assertEqual(q.cancel("A")["state"],"cancelling")
        with self.assertRaises(OverflowError):
            q.submit("B")
        q.tick()
        self.assertIsNone(q.active)
        self.assertEqual([job["state"],job["done"]],["cancelled",2])
        self.assertNotIn("dots",job)
        q.submit("B",steps=1)
        self.assertEqual(q.tick()["state"],"ready")

    def test_sampler_fault(self):
        q=Queue()
        q.submit("A")
        q.submit("B",steps=2)
        with patch("tiny.predict",side_effect=RuntimeError("test failure")):
            with self.assertRaises(RuntimeError):
                q.tick()
        self.assertIsNone(q.active)
        self.assertEqual(q.jobs["A"]["state"],"failed")
        q.tick()
        self.assertEqual(q.tick()["state"],"ready")

    def test_burst_and_layout(self):
        q,blocked,pending,free = lab.burst()
        self.assertEqual((blocked,pending,free),(1,"cancelling",True))
        for s in SIZES:
            self.assertEqual(q.render("B",s),(ROOT/(s+".html")).read_text(encoding="utf8"))
            self.assertEqual(q.render("D",s),q.render("B",s).replace("19:30","20:00"))
            self.assertEqual(lab.dimensions(s+".png"),list(SIZES[s]))
        self.assertEqual(q.cancel("D")["state"],"ready")

    def test_poster_cli(self):
        with TemporaryDirectory() as folder:
            out=Path(folder)/"fresh"
            subprocess.run([sys.executable,"-B",str(ROOT/"lab.py"),"poster",str(out),
                            "--time","20:00"],check=True,capture_output=True)
            for s in SIZES:
                doc=(out/(s+".html")).read_text(encoding="utf8")
                self.assertIn("data:image/png;base64,",doc)
                self.assertIn("20:00",doc)
                self.assertNotIn("19:30",doc)

    def test_files(self):
        self.assertEqual(lab.dimensions(EVENT["source"]),[1536,1024])
        self.assertEqual(lab.contrast((255,245,216)),16)
        records=json.loads((ROOT/"results.json").read_text(encoding="utf8"))
        self.assertEqual(list(records),list(map(str,range(861,881))))
        for f,expected in records["879"]["sha256"].items():
            self.assertEqual(lab.digest(f),expected,f)


class LocalHTTP(unittest.TestCase):
    def setUp(self):
        self.s=server()
        self.client=build_opener(ProxyHandler({}))
        self.worker=Thread(target=self.s.serve_forever,kwargs=dict(poll_interval=.02))
        self.worker.start()

    def tearDown(self):
        self.s.shutdown()
        self.worker.join()
        self.s.server_close()

    def request(self,path,body=None):
        data=None if body is None else json.dumps(body).encode()
        req=Request(f"http://127.0.0.1:{self.s.server_port}"+path,data=data,
                    headers={"Content-Type":"application/json"})
        try:
            with self.client.open(req,timeout=10) as resp:
                text=resp.read().decode()
                if resp.headers.get_content_type()=="application/json":
                    text=json.loads(text)
                return resp.status,text
        except HTTPError as ex:
            with ex:
                return ex.code,ex.read().decode()

    def test_loopback(self):
        self.assertEqual(self.request("/jobs/A")[0],404)
        self.assertEqual(self.request("/jobs",dict(key="A",steps=0))[0],400)
        for key in "ABC":
            self.assertEqual(self.request("/jobs",dict(key=key,steps=2))[0],200)
        self.assertEqual(self.request("/jobs",dict(key="D"))[0],429)
        self.assertEqual(self.request("/jobs/A/wide")[0],409)
        self.assertEqual(self.request("/step",{})[1]["done"],1)
        self.assertEqual(self.request("/cancel",dict(key="A"))[1]["state"],"cancelling")
        self.assertEqual(self.request("/step",{})[1]["state"],"cancelled")
        self.assertEqual(self.request("/jobs",dict(key="D",time="20:00"))[0],200)
        self.request("/step",{})
        self.assertEqual(self.request("/step",{})[1]["state"],"ready")
        self.assertEqual(self.request("/jobs/B")[1]["done"],2)
        for s in SIZES:
            code,doc=self.request("/jobs/B/"+s)
            self.assertEqual(code,200)
            self.assertIn(EVENT["title"],doc)
            self.assertIn("data:image/png;base64,",doc)


if __name__=="__main__":
    unittest.main()
