"""封账分钟、低流量保护和暴露样本测试。"""

import re
import unittest

from lab import analyze, load
from monitor import metrics, replay


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.conf = load()["monitoring"]
        self.rows = self.conf["windows"]

    def test_incident_open_once_and_resolve(self):
        ticks = replay(self.conf)
        self.assertEqual(
            [t["state"] for t in ticks],
            ["warming"] * 5
            + ["normal"] * 3
            + ["pending"]
            + ["firing"] * 3
            + ["normal"]
            + ["missing"] * 6
            + ["stale"]
            + ["low"] * 2
            + ["normal"] * 5,
        )
        self.assertEqual(
            [(t["minute"], t["notify"]) for t in ticks if t["notify"]],
            [(10, "open"), (13, "resolve")],
        )
        self.assertEqual(ticks[6]["short"]["burn"], 5)
        self.assertAlmostEqual(ticks[6]["long"]["burn"], 100 * 10 / 600)
        self.assertEqual(ticks[12]["short"]["burn"], 0)
        self.assertGreater(ticks[12]["long"]["burn"], 4)

    def test_minute_reordering(self):
        expected = replay(self.conf)
        self.rows.reverse()
        self.assertEqual(replay(self.conf), expected)

    def test_equal_threshold_and_hold(self):
        for i in range(7):
            self.rows[i].update(total=100, bad=4)
        a, b = replay(self.conf)[5:7]
        self.assertEqual((a["state"], b["state"]), ("pending", "firing"))
        self.assertEqual(a["long"]["burn"], 4)

    def test_aggregate_then_divide(self):
        self.rows[4].update(total=1, bad=1)
        self.rows[5].update(total=999, bad=0)
        tick = replay(self.conf)[5]
        self.assertEqual(tick["short"]["burn"], 0.1)
        self.assertEqual(tick["state"], "normal")

    def test_zero_and_low_are_distinct(self):
        for r in self.rows[:6]:
            r.update(total=0, bad=0)
        quiet = replay(self.conf)[5]
        self.assertEqual(quiet["state"], "quiet")
        self.assertNotIn("burn", quiet["short"])
        low = replay(self.conf)[20]
        self.assertEqual((low["state"], low["long"]["burn"]), ("low", 50))
        self.assertIsNone(low["notify"])

    def test_missing_breaks_hold(self):
        del self.rows[9]
        ticks = replay(self.conf)
        self.assertEqual(ticks[8]["state"], "pending")
        self.assertEqual(ticks[9]["state"], "missing")
        self.assertFalse(any(t["notify"] for t in ticks))

    def test_gap_while_firing_does_not_resolve(self):
        self.rows[10].update(total=None, bad=None)
        ticks = replay(self.conf)
        self.assertEqual(ticks[10]["state"], "missing")
        self.assertTrue(all(t["unresolved"] for t in ticks[9:22]))
        self.assertEqual(
            [(t["minute"], t["notify"]) for t in ticks if t["notify"]],
            [(10, "open"), (23, "resolve")],
        )

    def test_max_age_is_inclusive(self):
        self.rows[2]["age_s"] = 30
        self.assertEqual(replay(self.conf)[5]["state"], "normal")
        self.rows[2]["age_s"] = 31
        self.assertEqual(replay(self.conf)[5]["state"], "stale")

    def test_invalid_minutes(self):
        old = self.rows[0]
        for changes in [
            dict(bad=101),
            dict(total=-1),
            dict(total=None, bad=0),
            dict(age_s=-2),
            dict(minute=2),
            dict(bad=None),
            dict(total=False),
        ]:
            self.rows[0] = dict(old, **changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replay(self.conf)

    def test_invalid_window_config(self):
        for changes in [
            dict(objective_bp=10000),
            dict(short_minutes=6),
            dict(period_s=0),
            dict(min_per_minute=0),
            dict(windows=[]),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replay(dict(self.conf, **changes))


class ExpositionTests(unittest.TestCase):
    def setUp(self):
        self.report = analyze(load())

    def snapshot(self, minute=10, rounds=5):
        return metrics(self.report, self.report["alerts"][minute - 1], rounds)

    def test_no_identity_leak_or_duplicate_series(self):
        out = self.snapshot()
        keys = [line.rsplit(" ", 1)[0] for line in out.splitlines() if not line.startswith("#")]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(set(re.findall(r'(\w+)="', out)), {"version", "le", "stage", "window"})
        self.assertNotIn("ticket-", out)
        self.assertNotIn("9" * 32, out)
        self.assertTrue(out.endswith("\n"))

    def test_histogram_and_counters(self):
        snapshot = self.snapshot()
        self.assertIn('venue_requests_total{version="baseline"} 50\n', snapshot)
        self.assertIn('venue_attempts_total{version="baseline"} 55\n', snapshot)
        self.assertIn('venue_cost_fen_total{version="expanded"} 4050\n', snapshot)
        self.assertIn(
            'venue_trace_stage_seconds{version="baseline",stage="queue"} 0.35\n', snapshot
        )
        for mode, expected in [("baseline", [15, 40, 45, 45]), ("expanded", [15, 50, 50, 50])]:
            seen = [
                int(line.split()[-1])
                for line in snapshot.splitlines()
                if line.startswith("venue_seconds_bucket") and mode in line
            ]
            self.assertEqual(seen, expected)
            self.assertIn(f'venue_seconds_count{{version="{mode}"}} {seen[-1]}\n', snapshot)

    def test_missing_is_not_zero(self):
        out = self.snapshot(14)
        self.assertIn("venue_window_ready 0\n", out)
        self.assertIn("venue_observation_gap 1\n", out)
        self.assertNotIn("venue_slo_burn_ratio{", out)
        low = self.snapshot(21)
        self.assertIn("venue_low_traffic 1\n", low)
        self.assertIn('venue_slo_burn_ratio{window="long"} 50.0\n', low)

    def test_rounds_cannot_mutate_data(self):
        self.assertEqual(self.snapshot(), self.snapshot())
        with self.assertRaises(ValueError):
            self.snapshot(rounds=-1)
