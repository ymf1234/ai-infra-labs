"""第 322 至 326 课的数据回放与第 328 课的取整测试。"""

import json
import unittest
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path

from training import prepare, fit, predict


class PreparationTests(unittest.TestCase):
    def setUp(self):
        with Path(__file__).with_name("games.json").open(encoding="utf-8") as source:
            self.rows = json.load(source)
        self.one = dict(day=1, version=1, booked=50, actual=40,
                        made=-90, seen=-75, label_day=1)

    def test_fixture_and_audit(self):
        before = deepcopy(self.rows)
        train, held, audit = prepare(self.rows)
        self.assertEqual(self.rows, before)
        self.assertEqual(train, [(50, 40), (100, 80), (150, 120)])
        self.assertEqual(held, [(80, 65), (120, 95)])
        self.assertEqual(audit["train_days"], [1, 2, 3])
        self.assertEqual(audit["held_days"], [4, 5])
        self.assertEqual(audit["skipped_days"], [])
        counts = ("rows", "quarantined", "duplicates", "corrections",
                  "late_features", "late_labels")
        self.assertEqual([audit[k] for k in counts], [12, 3, 1, 3, 1, 1])
        self.assertEqual([r["row"] for r in audit["issues"]], [4, 7, 12])
        self.assertEqual(json.loads(json.dumps(audit)), audit)
        w = fit(train)
        self.assertEqual(w, Fraction(4, 5))
        self.assertEqual([predict(w, b) for b, _ in held], [64, 96])
        self.assertEqual(sum(abs(predict(w, b) - y) for b, y in held) / len(held), 1)

    def test_replay_does_not_repeat_games(self):
        expected = prepare(self.rows)[:2]
        for rows in [self.rows[::-1], self.rows * 2, self.rows[5:] + self.rows[:5]]:
            self.assertEqual(prepare(rows)[:2], expected)
        # 九张合法回执中有八个不同版本。重放两遍共十张重复件。
        self.assertEqual(prepare(self.rows * 2)[2]["duplicates"], 10)

    def test_conflicts_stop_even_if_newer_version_exists(self):
        conflict = dict(self.one, actual=41)
        new = dict(self.one, version=2)
        for rows in ([new, self.one, conflict], [conflict, self.one, new]):
            with self.assertRaisesRegex(ValueError, "conflict"):
                prepare(rows)

    def test_bad_rows_are_traceable(self):
        bad = [None, {}, dict(self.one, day=6), dict(self.one, version=0),
               dict(self.one, day=True), dict(self.one, made=-30, seen=-80),
               dict(self.one, label_day=0), dict(self.one, extra="unlisted")]
        for name in ("booked", "actual"):
            for value in (True, False, 2.0, "3", None, -1, 501):
                bad.append(dict(self.one, **{name: value}))
        train, _, audit = prepare(bad + [self.one])
        self.assertEqual(train, [(50, 40)])
        self.assertEqual(audit["quarantined"], len(bad))
        self.assertEqual(audit["issues"][-1]["row"], len(bad))
        with self.assertRaises(ValueError):
            prepare({})

    def test_cutoff_is_inclusive_and_missing_is_not_zero(self):
        exact = dict(self.one, seen=-60, booked=0, actual=0)
        late = dict(exact, version=2, seen=-59, booked=3)
        self.assertEqual(prepare([late, exact])[0], [(0, 0)])
        train, _, audit = prepare([late])
        self.assertEqual(train, [])
        self.assertIn(1, audit["skipped_days"])

    def test_selection_uses_event_time_then_version(self):
        first = dict(self.one, made=-85, seen=-65)
        earlier = dict(self.one, made=-95, seen=-60, version=2, booked=47)
        latest = dict(first, version=3, booked=51, actual=42)
        self.assertEqual(prepare([first, earlier])[0], [(50, 40)])
        self.assertEqual(prepare([latest, earlier, first])[0], [(51, 42)])

    def test_label_on_freeze_night_cannot_train_that_morning(self):
        late = dict(self.one, day=3, label_day=4)
        held = dict(self.one, day=4, label_day=5)
        train, check, audit = prepare([late, held])
        self.assertEqual(train, [])
        self.assertEqual(check, [(50, 40)])
        self.assertEqual(audit["late_labels"], 1)
        self.assertEqual(audit["skipped_days"], [1, 2, 3, 5])

    def test_feature_and_label_have_distinct_clocks(self):
        # 新预约晚到，入场更正却已在训练前送达。
        update = dict(self.one, version=2, booked=53, seen=-55, actual=42)
        self.assertEqual(prepare([self.one, update])[0], [(50, 42)])
        update.update(seen=-65, booked=52, actual=39, label_day=4)
        self.assertEqual(prepare([update, self.one])[0], [(52, 40)])


class PredictorTests(unittest.TestCase):
    def test_fits_by_squared_bookings(self):
        self.assertEqual(fit([(50, 50), (100, 70)]), Fraction(19, 25))
        self.assertEqual(fit([(0, 3), (5, 4)]), Fraction(4, 5))

    def test_bad_training_data(self):
        for rows in (None, [], [(0, 0), (0, 3)], [(True, 1)], [(5, 3.0)],
                     [(10, 501)], [(1, 2)], [(2,)], ["12"]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                fit(rows)

    def test_invalid_inputs(self):
        for x in (None, True, False, "3", 2.5, 2.0, -1, 501):
            with self.subTest(booked=x), self.assertRaises(ValueError):
                predict(Fraction(4, 5), x)
        for w in (None, False, 1, 0.8, Fraction(-1, 2), Fraction(6, 5)):
            with self.subTest(w=w), self.assertRaises(ValueError):
                predict(w, 80)

    def test_half_up_and_all_headcounts(self):
        self.assertEqual(predict(Fraction(1, 2), 5), 3)
        self.assertEqual(predict(Fraction(0), 500), 0)
        self.assertEqual(predict(Fraction(1), 500), 500)
        for w in (Fraction(4, 5), Fraction(79, 100)):
            for n in range(501):
                expected = Decimal(n * w.numerator) / w.denominator
                actual = predict(w, n)
                self.assertIs(type(actual), int)
                self.assertEqual(actual, int(expected.to_integral_value(rounding=ROUND_HALF_UP)))


if __name__ == "__main__":
    unittest.main()
