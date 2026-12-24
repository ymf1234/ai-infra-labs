"""Regression and fault-injection tests. Run python3 -B -m unittest -v."""
from dataclasses import replace
from itertools import permutations, product
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest
import moe


class ExpertLayer(unittest.TestCase):
    def test_hand_checked_values(self):
        data = moe.forward(trace=True)
        self.assertEqual(data["tickets"], 10)
        self.assertEqual(data["waves"], [[2,2,2],[1,2,0],[0,1,0]])
        self.assertEqual(data["loads"], [3,5,2])
        self.assertEqual(data["routes"][4]["key"], (2,0,0))
        self.assertEqual(data["routes"][5]["key"], (2,1,1))
        self.assertEqual(len(data["returns"]), 10)
        for result, expected in zip(data["output"], [-3.8,-2.5,1,2.5,3.8]):
            self.assertAlmostEqual(result, expected, places=12)

    def test_independent_dense_oracle(self):
        # Explicitly evaluate all three experts, even the omitted one.
        # No reuse of the production sparse path or of the closed form.
        xs = [n/8 for n in range(-80,81)]
        got = moe.forward(xs, cap=7)["output"]
        for x, y in zip(xs, got):
            scores = [3**x, 1, 3**(-x)]
            smallest = min(range(3), key=lambda e:(scores[e],-e))
            scores[smallest] = 0.
            all_experts = [2+max(0,x), x, min(0,x)-2]
            want = sum(p*v for p,v in zip(scores,all_experts))/sum(scores)
            self.assertAlmostEqual(want, y, places=12)

    def test_near_ties_and_extreme_values(self):
        xs = [-500.,-.000001,-0.,0.,.000001,500.]
        data = moe.forward(xs, trace=True)
        selected = [r["key"][2] for r in data["routes"][::2]]
        self.assertEqual(selected, [2,2,0,0,0,0])
        self.assertTrue(all(math.isfinite(y) for y in data["output"]))
        self.assertEqual(data["output"][2:4], [1,1])

    def test_every_small_batch(self):
        for xs in product([-2,-1,0,1,2], repeat=3):
            for cap in (1,2,5):
                a = moe.forward(xs, cap=cap)
                b = moe.forward(xs, cap=cap, reverse=False)
                self.assertEqual(a["output"], b["output"])
                self.assertEqual(sum(a["loads"]), 6)
                self.assertEqual(len(a["waves"]), math.ceil(3/cap))
                self.assertTrue(all(max(w)<=cap for w in a["waves"]))

    def test_all_reply_orders(self):
        xs = [-1.,0.,1.]
        tickets = moe.route(xs)
        replies, _, _ = moe.execute(tickets, 2, 1)
        self.assertEqual(len(replies), 6)
        count = 0
        for order in permutations(replies):
            out, _ = moe.merge(xs, tickets, order, 1, "none")
            for y, z in zip(out, [-2.5,1,2.5]):
                self.assertAlmostEqual(y, z, places=12)
            count += 1
        self.assertEqual(count, 720)

    def test_nonempty_ranks_run_in_distinct_processes(self):
        for workers in [2,3]:
            a = moe.forward(workers=workers, cap=1, trace=True)
            self.assertEqual(a["active_compute_pids"], workers)
            self.assertEqual(a["output"], moe.forward()["output"])
            self.assertTrue(all(r["rank"] == r["key"][2] % workers for r in a["returns"]))

    def test_empty_expert_and_rank(self):
        a = moe.forward([0,1,1,2], cap=2, workers=3)
        self.assertEqual(a["loads"], [4,4,0])
        self.assertEqual(a["waves"], [[2,2,0],[2,2,0]])
        self.assertEqual(a["active_compute_pids"], 2)

    def test_invalid_input(self):
        for xs in ([], [True], [None], ["1"], [float("nan")], [float("inf")],
                   [-501], [501], [0.]*4097):
            with self.assertRaisesRegex(moe.Rejected, "^input"):
                moe.forward(xs)
        for kw in (dict(cap=0), dict(cap=True), dict(workers=4), dict(workers=0),
                   dict(workers=1.0),dict(fault="oops")):
            with self.assertRaisesRegex(moe.Rejected, "^input"):
                moe.forward(**kw)

    def test_wrong_rank_and_route(self):
        xs = [1.,-1.]
        tickets = moe.route(xs)
        with self.assertRaisesRegex(moe.Rejected, "^route"):
            moe.verify_route(xs, tickets[::-1])
        with self.assertRaisesRegex(moe.Rejected, "^dispatch"):
            moe.run_rank(1, 2, [tickets[0]])
        replies, _, _ = moe.execute(tickets, 1, 1)
        replies[0] = replace(replies[0], rank=1)
        with self.assertRaisesRegex(moe.Rejected, "^dispatch"):
            moe.merge(xs, tickets, replies, 1, "none")

    def test_injected_failures(self):
        expected = {"drop":"identity", "duplicate":"identity", "wrong-expert":"identity",
                    "wrong-weight":"weight", "bad-value":"expert", "nonfinite":"expert",
                    "overwrite":"output", "swap":"output"}
        self.assertEqual(set(expected), set(moe.FAULTS)-{"none"})
        for fault, stage in expected.items():
            with self.subTest(fault=fault):
                with self.assertRaises(moe.Rejected) as failure:
                    moe.forward(fault=fault)
                self.assertEqual(failure.exception.stage, stage)

    def test_invisible_fault_is_not_a_detection(self):
        with self.assertRaisesRegex(moe.Rejected, "^injection"):
            moe.forward([1,1], fault="swap")

    def test_process_interface(self):
        cli = [sys.executable, "-B", str(Path(__file__).with_name("moe.py"))]
        result = subprocess.run(cli+["--fault","duplicate"], text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["stage"], "identity")
        self.assertEqual(result.stdout, "")
        result = subprocess.run(cli+["--inputs","-1","0","1"], text=True, capture_output=True,
                                timeout=10, check=True)
        self.assertTrue(json.loads(result.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
