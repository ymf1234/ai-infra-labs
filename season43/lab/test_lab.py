"""Standard library tests. All writes and pruning tests use disposable folders."""
import tempfile
import shutil
from pathlib import Path
import unittest
from storage43 import (ROOT, BATCH, read, write, inputs, order, fetch, digest, part,
                       rate, commit, inspect, candidates, snapshot, retention, inventory)


class Course(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = read(ROOT/"results.json")

    def test_files(self):
        self.assertEqual(inputs(), self.results["860"]["input_sha256"])
        self.assertEqual(set(self.results),set(map(str,range(841,861))))

    def test_order(self):
        ids = order()
        self.assertEqual(len(set(ids)),128)
        data = self.results["854"]
        self.assertEqual(ids[:18],data["prefix"])
        for field in ("source","target"):
            self.assertEqual(sum(data[field],[]),ids[18:24])

    def test_counts(self):
        cache = {}
        index = read(ROOT/"index.json")
        counts = [len(fetch(k,index,cache))-1 for k in order()[18:24]]
        self.assertEqual(sum(counts),67)
        self.assertEqual(sum(counts[:3]),37)
        self.assertEqual([sum(counts[i:i+2]) for i in range(0,6,2)],[22,23,22])
        self.assertEqual(sum(map(len,cache.values())),3062)

    def test_layout(self):
        for n in (32,64,96,320):
            for size in (2,3):
                rows = [i for r in range(size) for i in range(*part(n,r,size))]
                self.assertEqual(rows,list(range(n)))
        self.assertEqual(part(320,1,3),(106,213))
        with self.assertRaises(ValueError):
            part(2,0,3)

    def test_controls(self):
        data = self.results["855"]
        self.assertLessEqual(data["loss_abs"],data["tolerance"])
        self.assertLessEqual(max(data["max_abs"].values()),data["tolerance"])
        for case in self.results["860"]["controls"].values():
            self.assertGreater(case["delta_error"],data["tolerance"])
        self.assertEqual(rate(3),self.results["853"]["next_lr"])
        self.assertEqual(sum(self.results["851"]["local_elements"]),37024*3)
        self.assertEqual(BATCH,6)

    def test_async(self):
        s = self.results["849"]
        self.assertEqual(s["stage"],s["copy"])
        self.assertNotEqual(s["stage"],s["alias"])


class Faults(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.shapes = {kind+"/"+name:shape for name,shape in read(ROOT/"config.json")["tensors"].items()
                       for kind in ("weight","exp_avg","exp_avg_sq")}

    def fake(self,step):
        p = snapshot(self.base,step)
        p.mkdir()
        for name in (".metadata","__0_0.distcp","__1_0.distcp"):
            (p/name).write_bytes(b"old")
        commit(p,step,{key:digest(b"old") for key in self.shapes},self.shapes)
        return p

    def test_tamper(self):
        self.fake(1)
        p = self.fake(2)
        (p/"__0_0.distcp").write_bytes(b"new")
        self.assertEqual(candidates(self.base)[0],[1])

    def test_missing(self):
        p = self.fake(1)
        (p/".metadata").unlink()
        with self.assertRaisesRegex(ValueError,"missing"):
            inspect(p,1)

    def test_no_marker(self):
        p = self.fake(1)
        (p/"COMMITTED").unlink()
        with self.assertRaisesRegex(ValueError,"no valid"):
            candidates(self.base)

    def test_malformed(self):
        p = self.fake(1)
        (p/"COMMITTED").write_text("{")
        with self.assertRaisesRegex(ValueError,"no valid"):
            candidates(self.base)

    def test_wrong_progress(self):
        p = self.fake(1)
        state = read(p/"state.json")
        state["progress"]["cursor"] += 1
        write(p/"state.json",state)
        write(p/"COMMITTED",inventory(p))
        with self.assertRaisesRegex(ValueError,"incompatible"):
            inspect(p,1)

    def test_missing_slot(self):
        p = self.fake(1)
        state = read(p/"state.json")
        del state["hashes"]["exp_avg/head.weight"]
        write(p/"state.json",state)
        write(p/"COMMITTED",inventory(p))
        with self.assertRaisesRegex(ValueError,"schema"):
            inspect(p,1)

    def test_reserved(self):
        for n in range(1,4):
            self.fake(n)
        plan = retention(candidates(self.base)[0],1,[1])
        self.assertEqual(plan,{"keep":[1,3],"remove":[2]})
        for n in plan["remove"]:
            shutil.rmtree(snapshot(self.base,n))
        self.assertEqual(candidates(self.base)[0],[3,1])
        self.assertEqual(retention([3,1],1,[1])["remove"],[])

    def test_bad_rules(self):
        for args in (([1],0,[]),([1],2,[]),([1],1,[2])):
            with self.assertRaises(ValueError):
                retention(*args)


if __name__ == "__main__":
    unittest.main()
