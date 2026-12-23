"""在本目录运行 python3 -m unittest -v。只需 Python 3.10 及以上版本。"""

from copy import deepcopy
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import engine


SCRIPT = Path(__file__).with_name("engine.py").resolve()
PARTS = [
    [[4, 1, 0], [0, 2, 0], [2, 0, 0]],
    [[0, 0, 2], [0, 6, 0], [0, 2, 8]],
]
EXPECTED = [[4, 2, 2], [0, 9, 0], [2, 3, 8]]
LABELS = ["照常开放", "延时开放", "转入室内"]


class ComputationTests(unittest.TestCase):
    def test_full_model_and_shards(self):
        self.assertEqual(engine.reference(), EXPECTED)
        a, b = engine.task(0), engine.task(1)
        self.assertEqual([x + y for x, y in zip(a["up"], b["up"])], engine.W1)
        self.assertEqual(a["down"] + b["down"], engine.W2)
        self.assertEqual(a["up"], [[2, 1], [-1, 2], [1, -2]])
        self.assertEqual(b["up"], [[-1, 1], [3, -2], [1, 4]])
        for job in (a, b):
            self.assertEqual(job["x"], engine.X)
            self.assertNotIn("bias", job)
            self.assertEqual(engine.worker(job)["values"], PARTS[job["rank"]])

    def test_uses_given_input_and_local_relu(self):
        job = engine.task(0)
        job["x"] = [[1, 1, 0], [0, 0, 0], [0, 1, 1]]
        self.assertEqual(engine.worker(job)["values"], [[2, 3, 0], [0, 0, 0], [0, 0, 0]])

    def test_invalid_shapes_fail(self):
        for a, b in [([[1]], [[1], [2]]), ([[1, 2]], [[1], [2, 3]]), ([], [[1]])]:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                engine.matmul(a, b)
        for rank in (-1, 2, False, 0.0):
            with self.subTest(rank=rank), self.assertRaises(ValueError):
                engine.task(rank)

    def test_bias_added_only_once(self):
        report = engine.merge([engine.worker(engine.task(i)) for i in range(2)])
        self.assertEqual(report["partial_by_rank"], PARTS)
        self.assertEqual(report["summed"], [[4, 1, 2], [0, 8, 0], [2, 2, 8]])
        self.assertEqual(report["bias"], [0, 1, 0])
        self.assertEqual(report["logits"], EXPECTED)
        self.assertEqual(report["predictions"], LABELS)
        # 再加一次偏置不会改变这三项分类，但会让三个分数都出错。
        twice = [[a, b + 1, c] for a, b, c in report["logits"]]
        self.assertNotEqual(twice, EXPECTED)
        self.assertEqual([r.index(max(r)) for r in twice], [0, 1, 2])


class MessageTests(unittest.TestCase):
    def setUp(self):
        self.valid = [engine.worker(engine.task(i)) for i in range(2)]

    def reject(self, rows, reason):
        with self.assertRaises(engine.Rejected) as error:
            engine.merge(rows)
        self.assertEqual(error.exception.code, reason)

    def test_reversed_results(self):
        normal = engine.merge(self.valid)
        self.assertEqual(engine.merge(self.valid[::-1]), normal)
        self.assertEqual(normal["batch"], "batch-8")
        self.assertEqual(normal["version"], "v1")

    def test_every_fault_and_recovery(self):
        for kind in engine.FAULTS:
            with self.subTest(kind=kind):
                rows = deepcopy(self.valid)
                engine.inject(rows, kind)
                self.reject(rows, kind)
                self.assertEqual(engine.merge(self.valid[::-1])["logits"], EXPECTED)

    def test_require_both_ranks_once(self):
        a, b = self.valid
        for rows in ([], [a], [b]):
            self.reject(rows, "missing")
        for rows in ([a, a], [b, b], [a, b, a]):
            self.reject(rows, "duplicate")
        for rank in (None, "0", -1, 2, 1.0, True):
            self.reject([a, dict(b, rank=rank)], "rank")

    def test_shape_and_format(self):
        a, b = self.valid
        for value in (None, {}, [], [[], [], []], [[1, 2, 3]] * 2, ["abc"] * 3):
            self.reject([a, dict(b, values=value)], "shape")
        self.reject([a, None], "format")
        self.reject([a, dict(b, batch=None)], "batch")
        self.reject([a, dict(b, version=None)], "version")

    def test_strict_numeric_types(self):
        for value in ("0", False, True, 0.0, None, math.inf, -math.inf, math.nan):
            with self.subTest(value=value):
                rows = deepcopy(self.valid)
                rows[1]["values"][0][0] = value
                invalid = isinstance(value, float) and not math.isfinite(value)
                self.reject(rows, "nan" if invalid else "type")

    def test_opposite_errors_do_not_cancel(self):
        self.valid[0]["values"][0][0] += 1
        self.valid[1]["values"][0][0] -= 1
        self.reject(self.valid, "value")

    def test_full_reference_mismatch(self):
        with patch.object(engine, "reference", return_value=[[1, 2, 3]] * 3):
            self.reject(self.valid, "mismatch")


class ProcessTests(unittest.TestCase):
    def tracked(self):
        actual_launch = engine.launch
        self.children = []

        def start():
            p = actual_launch()
            self.children.append(p)
            return p

        return patch.object(engine, "launch", side_effect=start)

    def check_closed(self):
        for child in self.children:
            self.assertIsNotNone(child.poll())
            for pipe in (child.stdin, child.stdout, child.stderr):
                self.assertTrue(pipe.closed)

    def test_real_children_and_repeatability(self):
        with self.tracked():
            first = engine.run()
        self.assertEqual(len(self.children), 2)
        self.assertNotEqual(self.children[0].pid, self.children[1].pid)
        self.assertTrue(all(p.returncode == 0 for p in self.children))
        self.check_closed()
        self.assertEqual(first["logits"], EXPECTED)
        self.assertEqual(first["partial_by_rank"], PARTS)
        self.assertEqual(first, engine.run())

    def test_expired_deadline_cleans_up(self):
        with self.tracked(), self.assertRaises(engine.Rejected) as error:
            engine.collect(timeout=1e-12)
        self.assertEqual(error.exception.code, "timeout")
        self.assertEqual(len(self.children), 2)
        self.check_closed()

    def test_workers_that_never_reply_are_reaped(self):
        self.children = []

        def start():
            program = "import sys,time; sys.stdin.read(); time.sleep(30)"
            p = subprocess.Popen([sys.executable, "-I", "-B", "-S", "-c", program],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, encoding="utf-8")
            self.children.append(p)
            return p

        with patch.object(engine, "launch", side_effect=start):
            with self.assertRaises(engine.Rejected) as error:
                engine.collect(timeout=0.35)
        self.assertEqual(error.exception.code, "timeout")
        self.assertEqual(len(self.children), 2)
        self.check_closed()

    def test_launch_failure_cleans_up(self):
        child = engine.launch()
        self.children = [child]
        with patch.object(engine, "launch", side_effect=[child, OSError("failed")]):
            with self.assertRaises(OSError):
                engine.collect()
        self.check_closed()

    def test_bad_timeout_never_starts_workers(self):
        with patch.object(engine, "launch") as launch:
            for value in (-1, 0, math.inf, math.nan):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    engine.collect(value)
            launch.assert_not_called()

    def test_bad_exit_and_unreadable_reply(self):
        for program, reason in [("raise SystemExit(3)", "worker"),
                                ("print('not-json')", "format")]:
            def launch():
                return subprocess.Popen([sys.executable, "-I", "-B", "-S", "-c", program],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, encoding="utf-8")
            with self.subTest(reason=reason), patch.object(engine, "launch", side_effect=launch):
                with self.assertRaises(engine.Rejected) as error:
                    engine.collect()
                self.assertEqual(error.exception.code, reason)


class CliTests(unittest.TestCase):
    @staticmethod
    def command(*flags):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *flags],
                              capture_output=True, timeout=100, text=True, encoding="utf-8")

    def test_normal(self):
        p = self.command()
        self.assertEqual(p.returncode, 0, p.stderr)
        for label in LABELS:
            self.assertIn(label, p.stdout)
        self.assertIn("[0, 9, 0]", p.stdout)

    def test_no_prediction_on_failure(self):
        p = self.command("--fault", "missing", "--json")
        self.assertEqual(p.returncode, 1)
        error = json.loads(p.stdout)
        self.assertEqual(error["error"], "missing")
        self.assertNotIn("predictions", error)
        p = self.command("--fault", "version")
        self.assertEqual(p.returncode, 1)
        self.assertFalse(p.stdout)
        self.assertIn("整批拒收", p.stderr)

    def test_drill_and_restore(self):
        p = self.command("--drill", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads(p.stdout)
        self.assertEqual(report["rejected"], list(engine.FAULTS))
        self.assertEqual(report["restored"]["logits"], EXPECTED)
        self.assertEqual(report["restored"]["predictions"], LABELS)

    def test_incompatible_options(self):
        self.assertEqual(self.command("--fault", "batch", "--drill").returncode, 2)
        self.assertEqual(self.command("--timeout", "0").returncode, 2)


if __name__ == "__main__":
    unittest.main()
