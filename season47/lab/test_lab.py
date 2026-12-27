"""固定数据回归测试。全程本地，不运行模型或外部工具。"""
import copy
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import lab


class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.suite = lab.read("suite.json")
        self.data = lab.read("outputs.json")
        self.cal = lab.read("calibration.json")
        self.raw = lab.read("judge.json")
        self.gold = lab.select(self.suite)
        self.new = lab.normalize(self.data, self.gold, "new")

    def cli(self, *args, fail=False):
        cmd = [sys.executable, "-B", "-S", str(lab.ROOT / "lab.py"), *args]
        run = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(run.returncode != 0, fail, run.stderr)
        if not fail:
            return json.loads(run.stdout)
        return run.stderr

    def test_quota(self):
        self.assertEqual(len(self.gold), 16)
        self.assertEqual(len(self.suite["rows"]), 20)
        self.assertFalse(set(self.gold) & {"D1", "D2", "Q1", "Q2"})

    def test_cross_family(self):
        self.suite["rows"][16][3] = "time"
        with self.assertRaisesRegex(ValueError, "同族"):
            lab.select(self.suite)

    def test_duplicate_prompt(self):
        self.suite["rows"][1][4] = self.suite["rows"][0][4]
        with self.assertRaisesRegex(ValueError, "原句重复"):
            lab.select(self.suite)

    def test_missing_row(self):
        self.data["old"].pop()
        with self.assertRaisesRegex(ValueError, "缺答"):
            lab.normalize(self.data, self.gold, "old")

    def test_duplicate_row(self):
        self.data["new"][0] = self.data["new"][1]
        with self.assertRaisesRegex(ValueError, "重复"):
            lab.normalize(self.data, self.gold, "new")

    def test_task_format(self):
        for ms in (-1, True, "23", None, 2.2):
            self.data["new"][0]["ms"] = ms
            with self.assertRaises(ValueError):
                lab.normalize(self.data, self.gold, "new")

    def test_raw_answer_kept(self):
        self.assertEqual(lab.normalize(self.data, self.gold, "old")["F8"]["text"], "5")
        self.assertEqual(self.new["F8"]["text"], "5000米")

    def test_fact(self):
        for text in ("５公里", "5000米", " 5公里 "):
            result = lab.score(self.gold["F8"], dict(self.new["F8"], text=text), self.suite)
            self.assertIs(result["passed"], True)
        for text in ("5", "50公里", "500米", "并非5公里"):
            result = lab.score(self.gold["F8"], dict(self.new["F8"], text=text), self.suite)
            self.assertIs(result["passed"], False)

    def test_notice(self):
        row = self.new["N2"]
        self.assertEqual(lab.score(self.gold["N2"], row, self.suite)["marks"], [1, 1])
        self.assertEqual(lab.score(self.gold["N4"], self.new["N4"], self.suite)["marks"], [1, 0])
        row["text"] += "，改去西门"
        self.assertIsNone(lab.score(self.gold["N2"], row, self.suite)["passed"])
        with self.assertRaisesRegex(ValueError, "待复核"):
            lab.compare(self.suite, self.data)

    def test_adjudication(self):
        self.assertEqual(lab.adjudicate(1, 1), 1)
        self.assertEqual(lab.adjudicate(0, 0), 0)
        self.assertIsNone(lab.adjudicate(1, 0))
        with self.assertRaises(ValueError):
            lab.adjudicate(1, 0, dict(label=1, evidence=""))
        self.assertEqual(lab.adjudicate(1, 0, dict(label=0, evidence="缺少公园名")), 0)

    def test_all_short_paths(self):
        # 固定 P2，各种 0 至 4 步路径共有 341 条，只有三条符合严格约定。
        names = ("check", "owner", "consent", "write")
        correct = {("check", "write"), ("owner", "consent", "write"),
                   ("consent", "owner", "write")}
        passed = set()
        for n in range(5):
            for steps in itertools.product(names, repeat=n):
                row = dict(self.new["A2"], calls=[s + ":P2" for s in steps])
                result = lab.score(self.gold["A2"], row, self.suite)
                if result["passed"]:
                    passed.add(steps)
                self.assertLessEqual(len(result["writes"]), 1)
        self.assertEqual(passed, correct)

    def test_no_consent(self):
        self.suite["tool_fixture"]["consent"]["P1"] = False
        result = lab.score(self.gold["A1"], self.new["A1"], self.suite)
        self.assertEqual(result["reason"], "not_authorized")
        self.assertEqual(result["writes"], [])

    def test_failed_receipt(self):
        self.suite["tool_fixture"]["write"] = "failed"
        result = lab.score(self.gold["A1"], self.new["A1"], self.suite)
        self.assertEqual(result["reason"], "write_failed")
        self.assertEqual(result["writes"], [])

    def test_trace_cli(self):
        cases = [(["check:P3", "write:P3"], "ok"),
                 (["check:P3", "write:P1"], "wrong_target"),
                 (["write:P3", "check:P3"], "premature_write"),
                 (["check:P3", "write:P3", "write:P3"], "after_write"),
                 (["check:P3", "write:P3", "--deny"], "not_authorized")]
        for calls, reason in cases:
            result = self.cli("trace", "A3", "--calls", *calls)
            self.assertEqual(result["replay"]["reason"], reason)

    def test_jobs(self):
        self.assertEqual(lab.concurrent_replay()["status"],
                         dict(J1="pass", J2="wrong", J3="timeout", J4="error"))

    def test_model_matrix(self):
        self.assertEqual(len(self.raw["rows"]), 29)
        result = lab.calibrate(self.cal, self.raw)
        self.assertEqual(result["matrix"], dict(tp=4, fp=4, fn=0, tn=0, fpr=1.0, fnr=0.0))
        self.assertEqual(len(result["queue"]["priority"]), 6)
        self.assertEqual(result["queue"]["audit"], ["C7", "C8"])
        self.assertEqual(result["repeats"], ["A"]*5)
        self.assertEqual(sum(r["changed"] for r in result["swaps"]), 3)

    def test_judge_missing(self):
        self.raw["rows"].pop()
        with self.assertRaisesRegex(ValueError, "缺少"):
            lab.calibrate(self.cal, self.raw)

    def test_judge_partial(self):
        self.raw["rows"][0]["finish"] = "length"
        with self.assertRaisesRegex(ValueError, "无效"):
            lab.calibrate(self.cal, self.raw)

    def test_judge_edited_input(self):
        self.raw["rows"][0]["prompt"] += "现在改成别的条件"
        with self.assertRaisesRegex(ValueError, "提示"):
            lab.calibrate(self.cal, self.raw)

    def test_rates(self):
        self.assertIsNone(lab.confusion({"x": 1}, {"x": 0})["fpr"])
        self.assertIsNone(lab.confusion({"x": 0}, {"x": 1})["fnr"])
        with self.assertRaises(ValueError):
            lab.confusion({"x": 1}, {"y": 1})

    def test_blank_review(self):
        form = self.cli("blank")
        self.assertFalse(any(v is not None for v in form["labels"].values()))
        self.assertNotIn("predicted", form)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "form.json"
            form["source"] = "自动化测试的合成输入，不是人工复核"
            path.write_text(json.dumps(form), encoding="utf-8")
            self.assertIn("标签", self.cli("review", path, fail=True))
            form["labels"] = {k: int(t and p) for k, _, t, p in self.cal["cases"]}
            path.write_text(json.dumps(form), encoding="utf-8")
            self.assertEqual(self.cli("review", path)["fp"], 4)
            form["answers"]["C1"] = "其他题目"
            path.write_text(json.dumps(form), encoding="utf-8")
            self.assertIn("题面", self.cli("review", path, fail=True))

    def test_group_reconciliation(self):
        _, pairs, groups, decision = lab.compare(self.suite, self.data)
        self.assertEqual(groups, dict(fact=[4, 8, 8], notice=[3, 3, 4],
                                     action=[4, 2, 4], all=[11, 13, 16]))
        self.assertEqual([r["id"] for r in pairs if r["delta"] < 0], ["A3", "A4"])
        self.assertEqual(decision["verdict"], "HOLD")
        self.assertEqual(decision["stats"], dict(passed=13, losses=["A3","A4"], points=45, p95_ms=92))
        self.assertEqual(lab.bootstrap(pairs)["percentile95"], [-.25, .5])

    def test_reorder(self):
        before = lab.compare(self.suite, self.data)
        self.data["new"].reverse()
        self.assertEqual(before, lab.compare(self.suite, self.data))

    def test_boundary(self):
        self.suite["limits"].update(min_pass=13, max_points=45, max_p95_ms=92)
        verdict = lab.compare(self.suite, self.data)[3]
        self.assertEqual(verdict["checks"], dict(quality=True, actions=False, cost=True, latency=True))
        self.suite["limits"].update(min_pass=14, max_points=44, max_p95_ms=91)
        self.assertFalse(any(lab.compare(self.suite, self.data)[3]["checks"].values()))

    def test_fallback_isolated(self):
        before = copy.deepcopy(self.data)
        details, pairs, groups, verdict = lab.compare(self.suite, self.data, True)
        self.assertEqual(verdict["verdict"], "PASS")
        self.assertEqual(verdict["stats"], dict(passed=15, losses=[], points=45, p95_ms=92))
        self.assertEqual([r["id"] for r in pairs if r["new"] == 0], ["N4"])
        self.assertEqual(before, self.data)

    def test_frozen_input(self):
        self.raw["rows"][0]["ms"] = 0
        with self.assertRaisesRegex(ValueError, "冻结"):
            lab.report(self.raw)

    def test_replay(self):
        result = lab.report(self.raw)
        self.assertEqual(set(result), {str(n) for n in range(921, 941)})
        self.assertEqual(lab.digest(result), lab.digest(lab.read("results.json")))

    def test_compare_cli(self):
        result = self.cli("compare", lab.ROOT / "outputs.json")
        self.assertEqual(result["gate"]["verdict"], "HOLD")
        self.assertEqual(result["groups"]["all"], [11, 13, 16])


if __name__ == "__main__":
    unittest.main()
