"""第 180 课 · 在本目录执行 python3 -m unittest -v。"""

from dataclasses import asdict, replace
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import engine


# 每步分别是批次、平均梯度、更新后的动量和权重。手算值独立于程序。
EXPECTED = [
    ("ABC", -8 / 3, -8 / 3, 7 / 6),
    ("BD", -7 / 3, -11 / 3, 25 / 12),
    ("CDA", 7 / 6, -2 / 3, 9 / 4),
    ("AB", 5 / 8, 7 / 24, 209 / 96),
]


class TrainingTests(unittest.TestCase):
    def check_steps(self, rows):
        self.assertEqual(len(rows), 4)
        for i, (row, (batch, g, v, w)) in enumerate(zip(rows, EXPECTED), 1):
            state = row.state
            self.assertEqual((row.batch, state.done, state.cursor), (batch, i, i))
            self.assertEqual(state.version, "courts-v1")
            for actual, wanted in ((row.g, g), (state.v, v), (state.w, w)):
                self.assertAlmostEqual(actual, wanted, delta=1e-10)

    def test_single_and_parallel_against_hand_calculation(self):
        self.check_steps(engine.reference())
        rows = engine.parallel()
        self.check_steps(rows)
        self.assertEqual(rows[0].parts, ((-2.0, 2), (-6.0, 1)))
        self.assertEqual([[n for _, n in row.parts] for row in rows],
                         [[2, 1], [1, 1], [2, 1], [1, 1]])

    def test_new_workers_resume_from_disk(self):
        ctx = engine.mp.get_context("spawn")
        create = ctx.Process
        workers = []

        def track(*args, **kwargs):
            child = create(*args, **kwargs)
            workers.append(child)
            return child

        with TemporaryDirectory() as tmp, patch.object(ctx, "Process", side_effect=track):
            path = Path(tmp) / "state.json"
            prefix = engine.parallel(stop=2)
            self.assertEqual(len(workers), 2)
            self.assertTrue(all(p.exitcode == 0 for p in workers))
            engine.save(path, prefix[-1].state)
            restored = engine.load(path)
            self.assertEqual(restored, prefix[-1].state)
            tail = engine.parallel(restored)
            self.assertEqual(len(workers), 4)
            self.assertTrue(all(p.exitcode == 0 and p.pid != os.getpid() for p in workers))
        self.assertEqual([r.batch for r in tail], ["CDA", "AB"])
        self.check_steps(prefix + tail)
        self.assertIsNone(engine.first_difference(engine.reference(), prefix + tail))

    def test_wrong_mean_breaks_first_step(self):
        rows = engine.parallel(mean=True)
        self.assertEqual(engine.first_difference(engine.reference(), rows), 1)
        self.assertEqual((rows[0].g, rows[0].state.w), (-3.5, 1.375))

    def test_reset_changes_update_but_not_first_resumed_gradient(self):
        ref = engine.reference()
        tail = engine.parallel(replace(ref[1].state, v=0.0))
        self.assertEqual(engine.first_difference(ref, ref[:2] + tail), 3)
        self.assertAlmostEqual(tail[0].g, ref[2].g)
        self.assertAlmostEqual(tail[0].state.v, 7 / 6)
        self.assertAlmostEqual(tail[0].state.w, 43 / 24)

    def test_compare_every_step_and_field(self):
        ref = engine.reference()
        self.assertEqual(engine.first_difference(ref, ref[:-1]), 4)
        self.assertEqual(engine.first_difference(ref, ref + [ref[-1]]), 5)
        row = ref[1]
        for changed in (replace(row, batch="DB"), replace(row, g=row.g + 2e-10),
                        replace(row, state=replace(row.state, v=0.0)),
                        replace(row, state=replace(row.state, w=math.nan)),
                        replace(row, state=replace(row.state, cursor=1))):
            self.assertEqual(engine.first_difference(ref, [ref[0], changed, *ref[2:]]), 2)
        within = replace(row, g=row.g + 5e-11)
        self.assertIsNone(engine.first_difference(ref, [ref[0], within, *ref[2:]]))


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "step.json"
        self.state = engine.reference()[1].state
        engine.save(self.path, self.state)

    def test_reject_version_cursor_and_progress(self):
        for change, reason in [
            (dict(version="courts-v0"), "版本"),
            (dict(cursor=1), "游标"), (dict(cursor=3), "游标"),
            (dict(cursor=2.0), "游标"), (dict(done=True), "步数"),
            (dict(done=1, cursor=1), "步数"), (dict(done=3, cursor=3), "步数"),
        ]:
            with self.subTest(**change), self.assertRaisesRegex(ValueError, reason):
                engine.save(self.path, replace(self.state, **change))
                engine.load(self.path)

    def test_reject_missing_or_invalid_values(self):
        data = asdict(self.state)
        missing = data.copy()
        del missing["v"]
        for bad in (missing, dict(data, v=None), dict(data, w=True), dict(data, v=math.nan),
                    dict(data, w=math.inf), dict(data, w="2.0"), [], None):
            self.path.write_text(json.dumps(bad), encoding="utf-8")
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                engine.load(self.path)
        self.path.write_text("{", encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            engine.load(self.path)

    def test_failed_replace_preserves_last_checkpoint(self):
        with patch.object(Path, "replace", side_effect=OSError), self.assertRaises(OSError):
            engine.save(self.path, replace(self.state, v=0.0))
        self.assertEqual(engine.load(self.path), self.state)


class CliTests(unittest.TestCase):
    def test_drill(self):
        script = Path(__file__).with_name("engine.py")
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(script), "--drill"],
                                capture_output=True, encoding="utf-8", timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        for expected in ("验收通过", "丢动量", "进程等权", "游标应为", "版本应为", "故障演练通过"):
            self.assertIn(expected, result.stdout)


if __name__ == "__main__":
    unittest.main()
