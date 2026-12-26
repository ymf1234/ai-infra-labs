"""在 lab 目录运行 python3 -B -m unittest -v。"""
from copy import deepcopy
import json
import math
import multiprocessing
import tempfile
import unittest
from pathlib import Path

from policy import (TRAIN, HOLDOUT, fare, grade, initial, task, prob, quality,
                    likelihood, matches, scored, update)
from pipeline import boundary, recover, run, save_snapshot
from lab import ROOT, reconstruct, slow_sample, summarize


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.state = initial()
        self.job = task(self.state,0)
        self.rows = scored(self.job)

    def test_boundaries(self):
        self.assertEqual(fare([9,0,1]), ["S",9,270,0,270])
        self.assertEqual(fare([10,0,0]),["G",10,300,30,270])
        self.assertEqual(fare([6,5,2]), ["G",11,255,33,222])
        for case in ([True,0,0],[-1,0,0],[0,0,1.5]):
            with self.assertRaises(ValueError):
                fare(case)

    def test_wrong_column(self):
        case = TRAIN["B"]
        for i,v in enumerate(["G",10,300,30,0]):
            answer = fare(case)
            answer[i] = v
            self.assertEqual(grade(case, answer),0)
        self.assertEqual(grade(case, ["S",9,270,False,270]),0)
        self.assertEqual(grade(case, ["S",9,270,0]),0)

    def test_path_probability(self):
        p = [.7,.6]
        paths = [math.prod(likelihood(p,[a,b])) for a in [1,0] for b in [1,0]]
        self.assertEqual([round(x,2) for x in paths],[.42,.28,.18,.12])
        self.assertAlmostEqual(sum(paths),1.)
        self.assertAlmostEqual(math.prod(likelihood([.8,.3],[1,0]))/paths[1],2.)

    def test_replay(self):
        self.assertEqual([r["reward"] for r in self.rows],[1,0,0,1])
        self.assertEqual([r["seed"] for r in self.rows],[4,5,6,7])
        self.assertEqual(self.rows,scored(json.loads(json.dumps(self.job))))

    def test_exact_types(self):
        self.rows[0]["bits"][0] = True
        with self.assertRaisesRegex(ValueError, "bits"):
            update(self.state, self.job, self.rows)
        self.assertEqual(self.state, initial())

    def test_update_snapshot(self):
        self.assertEqual(update(self.state,self.job,self.rows),"apply")
        self.assertEqual(self.state["m"]["10"],[.25,.25])
        self.assertEqual(self.state["w"]["10"],[.1,.1])
        self.assertEqual(self.job["w"],[0.,0.])
        self.assertAlmostEqual(math.prod(prob(self.state["w"]["10"])),.27560314728604807)

    def test_broken_group(self):
        for rows in (self.rows[:3],self.rows[1:]+[self.rows[0]],self.rows[:3]+[self.rows[1]]):
            with self.assertRaises(ValueError):
                update(self.state,self.job,rows)
        self.assertEqual(self.state,initial())

    def test_bad_fields(self):
        for k,v in [("id","4.0"),("seed",6),("bits",[1,0]),("reward",0),
                    ("behavior",[.7,.5]),("quote",["G",10,300,0,270])]:
            rows = deepcopy(self.rows)
            rows[0][k] = v
            with self.assertRaises(ValueError):
                update(self.state,self.job,rows)
            self.assertEqual(self.state,initial())

    def test_duplicate_and_conflict(self):
        update(self.state,self.job,self.rows)
        before = deepcopy(self.state)
        self.assertEqual(update(self.state,self.job,self.rows),"duplicate")
        self.rows[0]["reward"] = 0
        with self.assertRaisesRegex(ValueError,"冲突"):
            update(self.state,self.job,self.rows)
        self.assertEqual(before,self.state)

    def test_future(self):
        with self.assertRaisesRegex(ValueError,"未来"):
            update(self.state,dict(self.job,v=1),self.rows)
        self.assertEqual(self.state,initial())

    def test_drop(self):
        self.state["version"] = 2
        self.assertEqual(update(self.state,self.job,self.rows,1),"drop")
        self.assertEqual(update(self.state,self.job,self.rows,1),"duplicate")
        self.assertEqual(self.state["version"],2)
        self.assertEqual(self.state["w"],initial()["w"])

    def test_holdout(self):
        self.assertFalse(set(map(tuple,TRAIN.values())) & set(map(tuple,HOLDOUT.values())))
        self.assertEqual(quality(self.state)["expected"],.25)

    def test_snapshot_disk(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"ckpt.json"
            save_snapshot(path,self.state,[[self.job,self.rows]])
            ckpt = json.loads(path.read_text())
            self.assertEqual(ckpt["pending"],[[self.job,self.rows]])
            self.assertEqual(ckpt["state"],self.state)
            self.assertEqual(list(Path(root).iterdir()),[path])


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((ROOT/"trace.json").read_text(encoding="utf8"))
        cls.runs = cls.raw["runs"]

    def test_export(self):
        summary = summarize(self.raw)
        self.assertEqual(set(summary),set(map(str,range(681,701))))
        self.assertTrue(matches(summary,json.loads((ROOT/"results.json").read_text(encoding="utf8"))))

    def test_repeated_measurements(self):
        from statistics import median
        repeats = json.loads((ROOT/"repeats.json").read_text(encoding="utf8"))
        for label,delay in [("repeat",2),("no_delay",0)]:
            self.assertEqual(repeats[label]["delay_each_ms"],delay)
            for mode,result in repeats[label]["comparison"].items():
                stats = self.runs[mode]["stats"]
                self.assertEqual(result["per_case"],stats["quality"]["per_case"])
                self.assertEqual(result["used"],stats["used"])
                rates = []
                for row in result["measurements"]:
                    self.assertLessEqual(row["wait_ns"],row["span_ns"])
                    rate = result["used"]*1e9/row["span_ns"]
                    self.assertAlmostEqual(row["used_per_s"],rate)
                    rates.append(rate)
                self.assertEqual(len(rates),3)
                self.assertAlmostEqual(median(rates),result["median_used_per_s"])

    def test_traces(self):
        for name,record in self.runs.items():
            self.assertTrue(reconstruct(record))
            rows = record["state"]["seen"]
            self.assertEqual(len({r["id"] for _,rs in rows.values() for r in rs}),96)
            self.assertEqual(len({r["seed"] for _,rs in rows.values() for r in rs}),96)
            self.assertEqual([j["q"] for j,_ in rows.values()],list("ABCD"*6))

    def test_wrong_snapshot(self):
        record = deepcopy(self.runs["async"])
        record["state"]["seen"]["6"][0]["v"] += 1
        with self.assertRaisesRegex(ValueError,"快照"):
            reconstruct(record)

    def test_log_tampering(self):
        record = deepcopy(self.runs["sync"])
        record["state"]["log"][0]["after"] = 2
        with self.assertRaisesRegex(ValueError,"日志"):
            reconstruct(record)

    def test_altered_rate(self):
        raw = deepcopy(self.raw)
        raw["timing"]["async"][2]["used_per_s"] *= 2
        with self.assertRaisesRegex(ValueError, "速率"):
            summarize(raw)

    def test_lag_and_weight(self):
        log = self.runs["async"]["state"]["log"]
        self.assertEqual([r["lag"] for r in log],[0,1]+[2]*22)
        self.assertEqual(log[2]["ratio"],[1.]*4)
        self.assertAlmostEqual(log[5]["ratio"][0],1.1024125891441923)
        self.assertAlmostEqual(log[5]["gradient"][0],-.26183446191435983)

    def test_strict_counts(self):
        status = self.runs["strict"]["state"]
        drops = {r["group"] for r in status["log"] if r["status"]=="drop"}
        self.assertEqual(drops,set(range(2,24,3)))
        scores = [sum(r["reward"] for r in rows) for job,rows in status["seen"].values()]
        self.assertEqual(sum(scores),28)
        self.assertEqual(sum(s for i,s in enumerate(scores) if i not in drops),18)

    def test_three_live_modes(self):
        for name,w,l,n in (("sync",1,2,96),("strict",3,1,64),("async",3,2,96)):
            result = run(w,l,delay=0)
            self.assertEqual(result["stats"]["used"],n)
            self.assertTrue(matches(result["state"],self.runs[name]["state"]))
            self.assertTrue(reconstruct(result))
        self.assertEqual(multiprocessing.active_children(),[])

    def test_zero_age_limit(self):
        result = run(3,0,delay=0)
        self.assertEqual([row["group"] for row in result["state"]["log"]
                         if row["status"] == "apply"],list(range(0,24,3)))

    def test_restart(self):
        result = recover(run(3,2,delay=0))
        self.assertTrue(matches(result,self.raw["recovery"]))
        self.assertEqual([a["exit"] for a in result["retry"]],[17,0])
        self.assertEqual(result["duplicate"],dict(before=7,after=7,status="duplicate"))
        self.assertEqual(result["pending"],[6,7,8])
        self.assertNotEqual(result["final_w"],result["reset_m_replay_w"])
        self.assertEqual(multiprocessing.active_children(),[])

    def test_backpressure(self):
        self.assertEqual(boundary(),dict(capacity=2,rejected=2,consumed=[0,1,2]))

    def test_straggler(self):
        outcome = slow_sample(task(initial(),0))
        self.assertEqual(outcome["complete"],[1,0,0,1])
        self.assertEqual(outcome["first_three"],[1,0,0])
        self.assertGreater(outcome["full_ns"],outcome["early_ns"])


if __name__ == "__main__":
    unittest.main()
