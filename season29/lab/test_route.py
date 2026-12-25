"""在 lab 中运行 python3 -B -m unittest -v test_route.py。无需重新训练。"""
import json
import math
from pathlib import Path
import shutil
import statistics
import tempfile
import unittest
import route as rt


class Course(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = rt.load("vocab.json")
        cls.data = rt.load("data.json")
        cls.records = rt.load("results.json")
        cls.again = rt.load("repeat.json")
        cls.rows = rt.load("golden.json")

    def test_inventory(self):
        self.assertEqual(set(self.records), set(map(str, range(561, 581))))
        for n in range(561, 576):
            self.assertEqual(self.records[str(n)], self.again[str(n)])
        self.assertEqual(rt.check_files(rt.ROOT), self.cfg)
        self.assertEqual(rt.config(self.data), self.cfg)
        self.assertEqual(len(self.cfg["chars"]), 77)
        self.assertEqual(self.records["562"]["params"], 77 * 8 + 8 * 4 + 4)
        train = {rt.clean(q) for q, _ in self.data["train"]}
        holdout = {rt.clean(q) for q, _ in self.data["test"]}
        self.assertEqual(len(train), 24)
        self.assertEqual(len(holdout), 8)
        self.assertFalse(train & holdout)

    def test_inputs(self):
        self.assertEqual(self.rows, self.records["564"]["rows"])
        for r in self.rows:
            self.assertEqual(rt.encode(r["text"], self.cfg), r["ids"])
        self.assertEqual(rt.encode(" 周末几点打烊 ? ", self.cfg)[:6], [25, 48, 16, 54, 1, 1])
        self.assertEqual(rt.encode("工作日几点开门", self.cfg, 2), [36, 12])
        self.assertEqual(rt.encode("?", self.cfg), [0] * 12)

    def test_export(self):
        self.assertEqual(self.records["566"]["opset"], 17)
        self.assertEqual(self.records["566"]["size"], (rt.ROOT / "route-static.onnx").stat().st_size)
        self.assertEqual(self.records["569"]["bytes"], (rt.ROOT / "route.onnx").stat().st_size)
        self.assertEqual(self.records["570"]["rewrite_max_abs"], 0)
        self.assertIn("heaviside", self.records["570"]["message"])
        self.assertTrue(all(x["same_class"] == 8 for x in self.records["565"]))

    def test_perturbations(self):
        d = self.records
        self.assertEqual(d["572"]["same_class"], 8)
        self.assertEqual([c["count"] for c in d["573"]["checks"]], [10, 31, 32, 31])
        self.assertEqual(d["574"]["first_mismatch"], "Gather")
        self.assertAlmostEqual(d["574"]["layers"][1]["broken_vs_good"], 0.5 / 7, places=6)
        self.assertEqual(d["575"]["changed_predictions"], [7])
        self.assertTrue(d["575"]["restored_equal"])

    def test_profile(self):
        for d in [self.records, self.again]:
            self.assertEqual(sum(d["577"]["providers"].values()), len(d["577"]["kernels"]))
            self.assertEqual(d["577"]["providers"], {"CPUExecutionProvider": 33})
            self.assertTrue(all(ev["provider"] == "CPUExecutionProvider" for ev in d["577"]["kernels"]))
            self.assertEqual(d["577"]["counts"]["ReduceSum"], 6)
            self.assertEqual(len(d["578"]["trials"]), 9)
            for row in d["576"]["modes"] + d["578"]["trials"]:
                self.assertEqual(len(row["ns"]), 200)
                raw = sorted(row["ns"])
                self.assertEqual(raw[189] / 1000, row["p95_us"])
                self.assertEqual(statistics.median(raw) / 1000, row["median_us"])
                self.assertEqual(round(row["median_us"] / row["batch"], 4), row["per_item_us"])

    def test_clean_receipts(self):
        for d in [self.records, self.again]:
            self.assertFalse(d["579"]["torch_available"] or d["579"]["onnx_available"])
            self.assertEqual(d["579"]["scores_match"], 32)
            self.assertTrue(d["580"]["mismatch_blocked"] and d["580"]["repaired"])

    def test_tampered_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            for name in self.records["580"]["files"]:
                shutil.copyfile(rt.ROOT / name, target / name)
            self.assertEqual(rt.check_files(target), self.cfg)
            wrong = rt.load("vocab.json")
            wrong["chars"][52], wrong["chars"][58] = wrong["chars"][58], wrong["chars"][52]
            rt.save(target / "vocab.json", wrong)
            with self.assertRaisesRegex(ValueError, "vocab.json"):
                rt.check_files(target)
            shutil.copyfile(rt.ROOT / "vocab.json", target / "vocab.json")
            self.assertEqual(rt.check_files(target), self.cfg)


class Runtime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import onnxruntime
        except ModuleNotFoundError as exc:
            raise unittest.SkipTest("安装 requirements.txt 可实测 ONNX Runtime") from exc
        cls.cfg = rt.load("vocab.json")
        cls.rows = rt.load("golden.json")

    def test_static_rejection(self):
        sess = rt.session(rt.ROOT / "route-static.onnx")
        ids = [row["ids"] for row in self.rows]
        self.assertEqual(rt.score(sess, ids[:2]).shape, (2, 4))
        with self.assertRaisesRegex(Exception, "Got: 3 Expected: 2"):
            rt.score(sess, ids[:3])

    def test_dynamic_shapes(self):
        sess = rt.session(rt.ROOT / "route.onnx")
        for n, width in [(1, 5), (3, 12), (4, 18)]:
            x = [rt.encode(r["text"], self.cfg, width) for r in self.rows[:n]]
            self.assertEqual(rt.score(sess, x).shape, (n, 4))
        self.assertTrue(all(math.isfinite(float(s)) for s in rt.score(sess, [[0] * 12])[0]))

    def test_drift(self):
        sess = rt.session(rt.ROOT / "route.onnx")
        wrong = rt.load("vocab.json")
        wrong["chars"][52], wrong["chars"][58] = wrong["chars"][58], wrong["chars"][52]
        x = [rt.encode(r["text"], wrong) for r in self.rows]
        y = rt.score(sess, x)
        self.assertEqual(y.argmax(1).tolist(), rt.load("results.json")["575"]["labels_after"])

    def test_predictions(self):
        check = rt.validate(rt.ROOT)
        self.assertEqual(check["predictions_match"], 8)
        cases = ["工作日几点开门？", "我的水杯丢了", "", "🪁"]
        self.assertEqual([r["route"] for r in rt.predict(rt.ROOT, cases)], ["营业时间", "失物招领", "转人工", "转人工"])


if __name__ == "__main__":
    unittest.main()
