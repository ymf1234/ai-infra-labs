"""python3 -B -m unittest -v test_lab. PyTorch tests skip if unavailable."""
from pathlib import Path
from tempfile import TemporaryDirectory
import importlib.util
import math
import shutil
import unittest
from checks import verify
from data41 import (BOS, EOS, PAD, Codec, corpus, merge, read, fetch, schedule)
from inference import FILES, generate, load

ROOT = Path(__file__).resolve().parent


class DataTests(unittest.TestCase):
    def test_acceptance(self):
        self.assertEqual(verify(ROOT)["runs"],6)

    def test_nonoverlap(self):
        self.assertEqual(merge([48]*3,(48,48),262),[262,48])

    def test_holdout_leak(self):
        with self.assertRaisesRegex(ValueError, "training documents"):
            Codec.fit(corpus())

    def test_split_imbalance(self):
        with self.assertRaisesRegex(ValueError, "equally"):
            schedule(corpus()[:-1])

    def test_unknown_unicode(self):
        tok,*_ = load(ROOT)
        for s in ("雪🌙", "<eos>", "\x00", "青港", ""):
            ids = tok.encode(s)
            self.assertTrue({BOS,EOS,PAD}.isdisjoint(ids))
            self.assertEqual(tok.decode(ids),s)

    def test_short_read(self):
        rec = read(ROOT/"index.json")["cnA10"]
        with TemporaryDirectory() as tmp:
            (Path(tmp)/rec["file"]).write_bytes(b"\x00"*29)
            with self.assertRaisesRegex(ValueError, "truncated"):
                fetch(Path(tmp),rec)

    def test_wrong_offset(self):
        rec = dict(read(ROOT/"index.json")["cnA10"], offset=2)
        with self.assertRaisesRegex(ValueError, "boundary"):
            fetch(ROOT,rec)

    def test_incorrect_whole_doc(self):
        index = read(ROOT/"index.json")
        tok,*_ = load(ROOT)
        other = fetch(ROOT,index["cnA11"])
        expected = next(d["text"] for d in corpus() if d["id"]=="cnA10")
        self.assertNotEqual(tok.decode(other[1:-1]),expected)

    def test_single_byte_fault(self):
        with TemporaryDirectory() as tmp:
            for name in FILES+["checksums.json"]:
                shutil.copyfile(ROOT/name,Path(tmp)/name)
            path = Path(tmp)/"weights.f32"
            raw = bytearray(path.read_bytes())
            raw[0] ^= 1
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                load(tmp)

    def test_context_limit(self):
        with self.assertRaisesRegex(ValueError, "exceeds"):
            generate(*load(ROOT),"z"*32)


@unittest.skipUnless(importlib.util.find_spec("torch"), "requires torch")
class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global torch, train
        import torch
        import training as train
        torch.set_num_threads(1)
        cls.m = train.restore(ROOT)
        cls.tok = load(ROOT)[0]
        cls.idx = read(ROOT/"index.json")

    def test_shapes(self):
        self.assertEqual(sum(p.numel() for p in self.m.parameters()),37024)
        self.assertEqual(self.m(torch.zeros(2,32,dtype=torch.long)).shape,(2,32,320))
        with self.assertRaises(ValueError):
            self.m(torch.zeros(2,33,dtype=torch.long))

    def test_paired_start(self):
        a,_ = train.build(41)
        b,_ = train.build(41)
        c,_ = train.build(42)
        self.assertTrue(all(torch.equal(x,y) for x,y in zip(a.parameters(),b.parameters())))
        self.assertFalse(torch.equal(a.embed.weight,c.embed.weight))

    def test_decay_groups(self):
        m,opt = train.build(41)
        counts = {g["weight_decay"]:sum(p.numel() for p in g["params"]) for g in opt.param_groups}
        self.assertEqual(counts,{0.01:36864,0.0:160})
        by_group = [id(p) for g in opt.param_groups for p in g["params"]]
        self.assertEqual(sorted(by_group),sorted(id(p) for p in m.parameters()))

    def test_zero_and_missing_grad(self):
        a,b = [torch.nn.Parameter(torch.tensor([2.0], dtype=torch.float64)) for _ in range(2)]
        opt = torch.optim.AdamW([a,b], lr=.004, weight_decay=.01, foreach=False)
        a.grad = torch.zeros_like(a)
        opt.step()
        self.assertAlmostEqual(a.item(),1.99992)
        self.assertEqual(b.item(),2.)

    def test_trace_rates(self):
        for run in read(ROOT/"traces.json").values():
            for row in run["steps"]:
                lr = train.rate(run["peak"],row["seen"],14030)
                self.assertAlmostEqual(row["lr"], lr, places=10)

    def test_causal(self):
        ids = torch.tensor([[BOS,65,66],[BOS,65,99]])
        y = self.m(ids)
        torch.testing.assert_close(y[0,:2],y[1,:2])
        self.assertGreater(float((y[0,2]-y[1,2]).detach().abs().max()),0.01)

    def test_padding_and_shift(self):
        a,b = [BOS,65,EOS], [BOS,66,67,EOS]
        xy = train.batch([a,b])
        self.assertEqual(xy[0].tolist(), [[BOS,65,PAD],[BOS,66,67]])
        self.assertEqual(xy[1].tolist(), [[65,EOS,PAD],[66,67,EOS]])
        total = sum(train.evaluate(self.m,train.batch([x]))["total"] for x in (a,b))
        self.assertAlmostEqual(train.evaluate(self.m,xy)["total"],total,places=4)

    def test_rotate(self):
        from model41 import rotate
        x = torch.randn(2,4,12,8)
        torch.testing.assert_close(rotate(x).norm(dim=-1),x.norm(dim=-1))

    def test_lr(self):
        self.assertAlmostEqual(train.rate(.004,1403,14030),.004)
        self.assertAlmostEqual(train.rate(.004,14030,14030),.0004)
        with self.assertRaises(ValueError):
            train.rate(.004,14031,14030)

    def test_single_sample_and_nan(self):
        smoke,fault = train.diagnostics(fetch(ROOT,self.idx["cnA10"]))
        self.assertLess(smoke["final"],smoke["initial"]/4)
        self.assertTrue(fault["nan_blocked"])
        self.assertEqual(fault["changed_tensors"],0)

    def test_valid_and_test(self):
        data = read(ROOT/"results.json")
        for split,expected in (("valid",data["816"]["checkpoints"][-1]["validation"]),
                                ("test",data["818"]["test"])):
            xy = train.batch([fetch(ROOT,self.idx[r["id"]]) for r in corpus() if r["split"]==split])
            scores = train.evaluate(self.m,xy)
            self.assertEqual(scores["tokens"],expected["tokens"])
            self.assertTrue(math.isclose(expected["mean"],scores["mean"],abs_tol=1e-5))

    def test_standalone(self):
        proof = train.independent(ROOT,self.m,self.tok)
        self.assertEqual(proof["compared"],320)
        self.assertLess(proof["max_abs"],1e-4)


if __name__=="__main__":
    unittest.main()
