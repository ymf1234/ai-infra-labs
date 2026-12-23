"""在当前目录运行 python3 -m unittest -v。"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from engine import CacheFull, Engine, PagedKV, Request, experiment, recompute


class CourseTraceTests(unittest.TestCase):
    def test_reference_traces(self):
        for mode, trace, used in [
            ("static", ["AB", "A", "A", "A", "C", "C"], [2, 1, 2, 2, 1, 1]),
            ("continuous", ["AB", "AC", "AC", "A"], [2, 2, 3, 2]),
            ("cancel", ["AB", "C", "C"], [2, 1, 1]),
        ]:
            with self.subTest(mode=mode):
                report = experiment(mode)
                rows = report["rounds"]
                self.assertEqual(["".join(r["picked"]) for r in rows], trace)
                self.assertEqual([r["used"] for r in rows], used)
                self.assertEqual(report["free"], [0, 1, 2, 3])
                a = [2] if mode == "cancel" else [2, 2, 2, 2]
                self.assertEqual(report["outputs"], {"A": a, "B": [5], "C": [8, 8]})
                if mode == "cancel":
                    self.assertEqual(report["cancellations"], [
                        dict(after=1, name="A", released=[0], free=[0, 1, 2, 3])])
                    self.assertEqual(rows[1]["steps"][0]["page"], 0)
                    self.assertEqual([len(r["free"]) for r in rows], [4, 3, 4])

    def test_only_input_is_written(self):
        e = Engine()
        e.step()
        self.assertEqual(e.cache.storage, [[(1, 1)], [], [], []])
        self.assertEqual(e.rounds[0]["released"], {"B": [1]})
        e.step()
        self.assertEqual(e.cache.storage[:2], [[(1, 1), (2, 2)], [(1, 7)]])
        e.step()
        self.assertEqual(e.cache.table, {"A": [0, 2]})
        self.assertEqual(e.rounds[2]["released"], {"C": [1]})
        self.assertEqual(e.rounds[0]["steps"][0]["table"], [0])
        e.finish()
        self.assertEqual(e.cache.storage, [[], [], [], []])
        self.assertFalse(e.step())

    def test_wrap_and_weighted_mean(self):
        # 9 的首词回绕到 0。再次输入 0 后，(9 + 0) // 2 + 1 = 5。
        job = Request("X", 9, 4)
        self.assertEqual(recompute(job), [0, 5, 5, 5])
        e = Engine([job])
        report = e.finish()
        steps = [r["steps"][0] for r in report["rounds"]]
        self.assertEqual([s["input"] for s in steps], [9, 0, 5, 5])
        self.assertEqual([s["offset"] for s in steps], [0, 1, 0, 1])
        self.assertEqual([s["page"] for s in steps], [0, 0, 1, 1])

    def test_sweep_all_tokens(self):
        for x in range(10):
            for size in (1, 2, 3):
                jobs = [Request("X", x, 7), Request("Y", 9-x, 1), Request("Z", 8, 3)]
                for policy in ("static", "continuous"):
                    with self.subTest(x=x, size=size, policy=policy):
                        e = Engine(jobs, policy, blocks=11, block_size=size)
                        actual = e.finish()["outputs"]
                        self.assertEqual(actual, {r.name: recompute(r) for r in jobs})
                        self.assertEqual(e.cache.free, set(range(11)))

    def test_slots_and_empty_queue(self):
        self.assertEqual(Engine([]).finish()["rounds"], [])
        for width, rounds in [(1, 7), (2, 4), (3, 4)]:
            self.assertEqual(len(Engine(slots=width).finish()["rounds"]), rounds)


class LifecycleTests(unittest.TestCase):
    def test_cancel_before_admission_and_after_finish(self):
        e = Engine()
        self.assertTrue(e.cancel("C"))
        self.assertFalse(e.cancel("C"))
        e.step()
        self.assertFalse(e.cancel("B"))
        self.assertEqual(e.finish()["outputs"], {"A": [2]*4, "B": [5], "C": []})
        self.assertEqual(len(e.cancellations), 1)

    def test_duplicate_cancel_cannot_free_reused_page(self):
        e = Engine()
        e.step()
        self.assertTrue(e.cancel("A"))
        self.assertEqual(e.cache.free, set(range(4)))
        e.step()
        self.assertEqual(e.cache.table, {"C": [0]})
        self.assertFalse(e.cancel("A"))
        self.assertEqual(e.cache.storage[0], [(1, 7)])
        self.assertEqual(e.finish()["free"], [0, 1, 2, 3])

    def test_capacity_failure_is_atomic(self):
        e = Engine(blocks=2)
        e.step()
        e.step()
        with self.assertRaises(CacheFull):
            e.step()
        self.assertEqual(len(e.rounds), 2)
        self.assertEqual(e.outputs, {"A": [2, 2], "B": [5], "C": [8]})
        self.assertEqual(e.cache.table, {"A": [0], "C": [1]})
        e.cancel("C")
        self.assertEqual(e.finish()["free"], [0, 1])

    def test_no_same_round_reuse(self):
        # 即使第一条只用一轮，也不能提前归还它的页给同轮第二条。
        e = Engine([Request("X", 1, 1), Request("Y", 2, 1)], blocks=1)
        with self.assertRaises(CacheFull):
            e.step()
        self.assertEqual(list(e.waiting), ["X", "Y"])
        self.assertEqual(e.cache.table, {})
        e.cancel("X")
        self.assertEqual(e.finish()["outputs"], {"X": [], "Y": [3]})

    def test_validation(self):
        for args in [("", 1, 4), ("A", 10, 2), ("A", -1, 1), ("A", True, 1),
                     ("A", 4, 0), ("A", 4, 1.5)]:
            with self.assertRaises(ValueError):
                Request(*args)
        r = Request("X", 1, 1)
        for kwargs in [dict(slots=0), dict(blocks=0), dict(block_size=-1),
                       dict(policy="other"), dict(requests=[r, r])]:
            with self.assertRaises(ValueError):
                Engine(**kwargs)
        with self.assertRaises(KeyError):
            Engine().cancel("unknown")

    def test_page_validation_and_reuse(self):
        cache = PagedKV(1, 1)
        cache.append("X", 2)
        with self.assertRaises(CacheFull):
            cache.append("Y", 4)
        cache.check()
        self.assertEqual(cache.release("X"), [0])
        self.assertEqual(cache.release("X"), [])
        cache.append("Y", 4)
        self.assertEqual(cache.storage, [[(1, 4)]])
        cache.free.add(0)
        with self.assertRaises(RuntimeError):
            cache.check()

    def test_oracle_detects_wrong_output(self):
        e = Engine([Request("X", 9, 1)])
        e.step()
        e.outputs["X"][0] = 8
        with self.assertRaisesRegex(RuntimeError, "重算"):
            e.finish()


class CommandTests(unittest.TestCase):
    def test_command_json_and_failure(self):
        command = [sys.executable, "-B", str(Path(__file__).with_name("engine.py"))]
        report = json.loads(subprocess.check_output(command + ["--json"]))
        self.assertEqual(list(report), ["static", "continuous", "cancel"])
        result = subprocess.run(command + ["--mode", "continuous", "--blocks", "2"],
                                capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
