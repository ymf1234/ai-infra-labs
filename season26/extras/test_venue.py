"""整票、链路、账单及验收门槛的可复算边界。"""

import unittest
from copy import deepcopy
from venue import load, compare, account, allocate, judgments, reconcile


class TicketTests(unittest.TestCase):
    def setUp(self):
        self.data = load()
        self.expected = judgments(self.data["tickets"])
        self.rows = self.data["baseline"]["events"]

    def parse(self):
        return reconcile(self.expected, self.rows, 500)

    def test_baseline_funnel(self):
        s = self.parse()
        self.assertEqual(
            [s[k] for k in ("deliveries", "attempts", "ingress", "success", "fast", "good")],
            [12, 11, 10, 9, 8, 7],
        )
        self.assertEqual((s["duplicates"], s["retries"], s["bad"]), (1, 1, 3))
        self.assertEqual(
            [t["issues"] for t in s["tickets"] if t["issues"]], [["wrong"], ["late"], ["failed"]]
        )
        self.assertEqual(s["buckets"], [3, 8, 9, 9])
        self.assertEqual((s["median_ms"], s["p95_ms"]), (340, 820))

    def test_inclusive_deadline(self):
        self.rows[7]["answer"] = self.expected[8]
        self.assertEqual(self.parse()["good"], 8)
        self.rows[7]["elapsed_ms"] += 1
        self.assertEqual(self.parse()["good"], 7)

    def test_no_double_cost_for_late_wrong(self):
        self.rows[7]["elapsed_ms"] = 580
        s = self.parse()
        self.assertEqual(s["tickets"][7]["issues"], ["late", "wrong"])
        self.assertEqual(s["bad"], 3)

    def test_out_of_order_and_retransmit(self):
        first = self.parse()
        self.rows.reverse()
        self.assertEqual(first, self.parse())
        self.rows += deepcopy(self.rows)
        s = self.parse()
        self.assertEqual((s["deliveries"], s["attempts"], s["good"]), (24, 11, 7))

    def test_same_id_different_payload(self):
        self.rows[-2]["elapsed_ms"] = 821
        with self.assertRaisesRegex(ValueError, "投递冲突"):
            self.parse()

    def test_new_event_same_run(self):
        self.rows[-2]["event"] = "other"
        with self.assertRaisesRegex(ValueError, "多个不同事件"):
            self.parse()

    def test_missing_outcome_not_silently_dropped(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, "执行序号"):
            self.parse()

    def test_no_final_or_two_finals(self):
        self.rows[-1]["final"] = False
        with self.assertRaisesRegex(ValueError, "终态"):
            self.parse()
        self.rows[-1]["final"] = True
        self.rows[8]["final"] = True
        with self.assertRaisesRegex(ValueError, "终态"):
            self.parse()

    def test_impossible_order_or_unknown_ticket(self):
        self.rows[8]["elapsed_ms"] = 999
        with self.assertRaisesRegex(ValueError, "时间倒退"):
            self.parse()
        self.rows[0]["q"] = 1000
        with self.assertRaisesRegex(ValueError, "入口不存在"):
            self.parse()

    def test_invalid_keys_and_types(self):
        for field, value in [
            ("elapsed_ms", True),
            ("elapsed_ms", -1),
            ("q", False),
            ("extra", 1),
            ("answer", None),
            ("final", 1),
            ("status", 600),
            ("run", 0),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                rows = deepcopy(self.rows)
                rows[0][field] = value
                reconcile(self.expected, rows, 500)
        with self.assertRaisesRegex(ValueError, "重复"):
            judgments(self.data["tickets"] * 2)

    def test_no_success_no_latency(self):
        for event in self.rows:
            event.update(status=500, answer=None)
        s = self.parse()
        self.assertIsNone(s["p95_ms"])
        self.assertIsNone(s["median_ms"])
        self.assertEqual((s["good"], s["buckets"]), (0, [0, 0, 0, 0]))
        # 端到端项目要求额外提供一张成功的流式样本，无法定位时拒签。
        with self.assertRaisesRegex(ValueError, "流式样本"):
            compare(self.data)


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.data = load()
        self.trace = self.data["baseline"]["trace"]
        self.spans = {s["stage"]: s for s in self.trace["spans"]}

    def test_path_and_token_gap(self):
        result = compare(self.data)
        a, b = [result[k]["trace"] for k in ("baseline", "expanded")]
        self.assertEqual(a["critical"], ["queue", "search_timeout", "search_retry", "generate"])
        self.assertEqual((a["elapsed_ms"], a["sum_child_ms"]), (820, 960))
        self.assertEqual((a["ttft_ms"], b["ttft_ms"], b["elapsed_ms"]), (600, 250, 470))
        self.assertEqual(a["gaps_ms"], [50, 50, 60, 60])
        self.assertEqual(a["gaps_ms"], b["gaps_ms"])
        self.assertEqual((a["max_gap_ms"], a["mean_gap_ms"]), (60, 55))
        self.assertEqual(result["decision"]["saved_ms"], 350)
        self.assertNotEqual(a["trace_id"], b["trace_id"])

    def test_trace_and_span_both_required(self):
        self.trace["spans"].reverse()
        a = compare(self.data)["baseline"]["trace"]
        self.assertEqual(a["timeout_evidence"], ["检索超时，触发第二次尝试"])
        self.trace["logs"].pop(1)
        self.assertFalse(compare(self.data)["baseline"]["trace"]["timeout_evidence"])

    def test_cycle_missing_predecessor_and_hidden_wait(self):
        for changes in [
            dict(after=[self.spans["generate"]["id"]]),
            dict(after=["c" * 16]),
            dict(start_ms=351),
            dict(parent="c" * 16),
            dict(parent=[]),
            dict(id="0" * 16),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                data = deepcopy(self.data)
                data["baseline"]["trace"]["spans"][2].update(changes)
                compare(data)

    def test_trace_conflicts_with_attempt(self):
        self.data["baseline"]["events"][8]["elapsed_ms"] += 1
        with self.assertRaisesRegex(ValueError, "两次尝试"):
            compare(self.data)

    def test_single_token_undefined_gap(self):
        self.trace["token_ms"] = [820]
        trace = compare(self.data)["baseline"]["trace"]
        self.assertIsNone(trace["max_gap_ms"])
        self.assertIsNone(trace["mean_gap_ms"])

    def test_token_regression_or_missing_tail(self):
        for times in [[600, 700, 690, 820], [600, 810], [100, 820], []]:
            with self.subTest(times=times), self.assertRaises(ValueError):
                self.trace["token_ms"] = times
                compare(self.data)


class CostTests(unittest.TestCase):
    def setUp(self):
        self.data = load()
        self.bill = self.data["baseline"]["bill"]

    def test_example_cost_and_gate(self):
        r = compare(self.data)
        a, b = [r[k]["bill"] for k in ("baseline", "expanded")]
        self.assertEqual(
            [a[k] for k in ("active_fen", "idle_fen", "fixed_fen", "total_fen")],
            [450, 50, 200, 700],
        )
        self.assertEqual(
            [b[k] for k in ("active_fen", "idle_fen", "fixed_fen", "total_fen")],
            [530, 80, 200, 810],
        )
        self.assertEqual(a["allocation_fen"], dict(east=467, west=233, unassigned=0))
        self.assertEqual(b["allocation_fen"], dict(east=535, west=275, unassigned=0))
        self.assertEqual((a["unit_fen"], b["unit_fen"]), (100, 90))
        self.assertEqual(r["expanded"]["stats"]["p95_ms"], 500)
        d = r["decision"]
        self.assertTrue(d["accept"])
        self.assertEqual((d["gained"], d["lost"], d["remaining"]), ([9, 10], [], [8]))
        self.assertEqual((d["bill_change_fen"], d["saving_ratio"]), (110, 0.1))

    def test_exact_gates_and_one_unit_over(self):
        self.data["acceptance"]["max_bill_fen"] = 810
        self.assertTrue(compare(self.data)["decision"]["accept"])
        for k, v, gate in [
            ("min_good_bp", 9001, "quality"),
            ("max_p95_ms", 499, "tail"),
            ("max_bill_fen", 809, "budget"),
            ("min_saving_bp", 1001, "savings"),
        ]:
            data = deepcopy(self.data)
            data["acceptance"][k] = v
            checks = compare(data)["decision"]["checks"]
            self.assertEqual([k for k, b in checks.items() if not b], [gate])

    def test_same_total_hidden_regression(self):
        rows = self.data["expanded"]["events"]
        rows[0]["answer"] = "南门"
        rows[7]["answer"] = "东馆"
        d = compare(self.data)["decision"]
        self.assertFalse(d["accept"])
        self.assertTrue(d["checks"]["quality"])
        self.assertTrue(d["checks"]["savings"])
        self.assertEqual(d["lost"], [1])

    def test_zero_good_undefined_cost(self):
        self.data["acceptance"]["deadline_ms"] = 1
        r = compare(self.data)
        self.assertIsNone(r["expanded"]["bill"]["unit_fen"])
        self.assertIsNone(r["decision"]["saving_ratio"])
        self.assertFalse(r["decision"]["accept"])

    def test_allocation_conservation_and_tie(self):
        for a in range(10):
            for b in range(10):
                for cost in range(a + b, a + b + 18):
                    parts = allocate(cost, [a, b])
                    self.assertEqual(sum(parts.values()), cost)
                    self.assertEqual(parts["unassigned"], 0 if a + b else cost)
        self.assertEqual(allocate(3, [1, 1]), dict(east=2, west=1, unassigned=0))

    def test_no_allocation_basis(self):
        self.bill["reservations"][0]["busy_s"] = 0
        self.bill["direct_fen"] = [0, 0]
        r = compare(self.data)
        self.assertEqual(r["baseline"]["bill"]["allocation_fen"]["unassigned"], 700)
        self.assertFalse(r["decision"]["checks"]["allocated"])

    def test_charges_exact_before_rounding(self):
        row = self.bill["reservations"][0]
        # 两段相邻同卡预留，每段三分之一分与三分之二分，整班恰为一分。
        self.bill.update(
            statement_fen=201,
            direct_fen=[1, 0],
            reservations=[
                dict(row, start_s=0, end_s=1, busy_s=1, fen_per_minute=20),
                dict(row, start_s=1, end_s=3, busy_s=2, fen_per_minute=20),
            ],
        )
        self.assertEqual(account(self.bill, 3)["unit_fen"], 67)
        self.bill["reservations"][-1]["start_s"] = 0
        with self.assertRaisesRegex(ValueError, "重叠"):
            account(self.bill, 3)

    def test_reject_mismatch(self):
        for changes in [dict(statement_fen=699), dict(window_s=501), dict(direct_fen=[300, 151])]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                data = deepcopy(self.data)
                data["baseline"]["bill"].update(changes)
                compare(data)
