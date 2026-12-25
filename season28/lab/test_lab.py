"""不加载权重即可复算随课样本的 20 项记录。"""
import json
import statistics
import unittest
from pathlib import Path
import frontdesk as lab


class TestCourse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((Path(__file__).parent / "results.json").read_text(encoding="utf-8"))

    def test_inventory(self):
        d = self.data
        self.assertEqual(set(d), set(map(str, range(541, 561))))
        self.assertEqual(d["541"]["logical"], 12)
        self.assertEqual(d["542"]["KV_bytes_per_token_f16"], 2 * 24 * 2 * 64 * 2)
        self.assertEqual(d["542"]["weights_budget_MiB"], 744)
        for q, (size, sha) in lab.WEIGHTS.items():
            item = d["543"]["files"][q]
            self.assertEqual((item["file"], item["bytes"], item["sha256"]), (lab.filename(q), size, sha))
        self.assertEqual(d["543"]["revision"], lab.REV)
        self.assertEqual(d["544"]["status"], "ok")
        self.assertTrue(d["545"]["offline"] and d["545"]["network_outbound_denied"])

    def test_prompt(self):
        d = self.data
        self.assertEqual(d["546"]["qwen2.block_count"], 24)
        sample = d["547"]
        self.assertEqual(sample["text"], sample["restored"])
        self.assertEqual((len(sample["text"]), len(sample["text"].encode()), len(sample["tokens"])), (7, 21, 4))
        for prompt in d["548"].values():
            self.assertIn(lab.CARD, prompt["text"])
            self.assertEqual(prompt["timings"]["prompt_n"], prompt["tokens"])
        self.assertEqual(d["549"]["params"], lab.PARAMS)
        self.assertEqual(d["549"]["repeats"], [row["answer"] for row in d["551"]["same_process"]])

    def test_latency(self):
        d = self.data
        restart = [row["ready_ms"] for row in d["551"]["process_launches"]][1:]
        self.assertEqual(statistics.median(restart), d["551"]["median_relaunch_ms"])
        timing = d["552"]
        self.assertAlmostEqual(timing["prompt_per_second"], timing["prompt_n"] * 1000 / timing["prompt_ms"], places=2)
        self.assertAlmostEqual(timing["predicted_per_second"],
                               (timing["predicted_n"] - 1) * 1000 / timing["predicted_ms"], places=2)
        self.assertEqual(d["553"]["chunks"], d["557"]["chunks"])
        for n, med in d["554"]["median_tps"].items():
            obs = [r["tps"] for r in d["554"]["trials"] if r["threads"] == int(n)]
            self.assertEqual(len(obs), 3)
            self.assertEqual(med, statistics.median(obs))
        self.assertEqual([row["ctx"] for row in d["555"]], [2048, 8192])
        self.assertTrue(all(row["samples"] and row["peak_RSS_MiB"] > 0 for row in d["555"]))

    def test_stream(self):
        d = self.data
        self.assertEqual(d["556"]["host"], "127.0.0.1")
        self.assertEqual(d["556"]["slots"], 1)
        self.assertEqual(d["557"], d["550"]["rows"][0])
        for row in d["550"]["rows"] + d["559"]["q8_rows"] + [d["558"]["next"]]:
            self.assertEqual(row["answer"], "".join(piece for _, piece in row["chunks"]))
            self.assertEqual(row["first_ms"], row["chunks"][0][0])
            self.assertGreaterEqual(row["total_ms"], row["chunks"][-1][0])
            self.assertEqual(row["timings"]["cache_n"], 0)
            self.assertTrue(row["done"])
        cancel = d["558"]
        self.assertFalse(cancel["interrupted"]["done"])
        self.assertEqual(len(cancel["interrupted"]["chunks"]), 3)
        self.assertEqual(cancel["checks_ms_busy"][-1], [cancel["idle_seen_ms"], False])
        self.assertEqual(cancel["next"]["finish"], "stop")

    def test_scores(self):
        d = self.data
        for rows in [d["550"]["rows"], d["559"]["q8_rows"]]:
            self.assertEqual([(r["question"], r["reference"]) for r in rows], lab.QA)
            for row in rows:
                self.assertEqual(row["exact"], row["finish"] == "stop" and lab.grade(row["answer"], row["reference"]))
        blind = d["559"]
        expected = {"550": d["550"]}
        lab.selection(expected, blind["q8_rows"])
        for k in ("559", "560"):
            self.assertEqual(d[k], expected[k])
        self.assertEqual(blind["scores"], {"A": 8, "B": 8})
        self.assertTrue(all(v["value_match"] == 9 for v in blind["summaries"].values()))
        self.assertEqual(d["560"]["admitted"], [])

    def test_repeat(self):
        again = json.loads((Path(__file__).parent / "repeat.json").read_text(encoding="utf-8"))
        self.assertEqual(set(again), set(self.data))
        self.assertEqual(again["559"]["sheet"], self.data["559"]["sheet"])
        self.assertEqual(again["560"], self.data["560"])
        for sample in [self.data, again]:
            self.assertEqual(lab.summarize(sample["550"]["rows"]), sample["559"]["summaries"][lab.Q4])
            self.assertEqual(lab.summarize(sample["559"]["q8_rows"]), sample["559"]["summaries"][lab.Q8])
        def difference(sample):
            s = sample["559"]["summaries"]
            return s[lab.Q4]["median_first_ms"] - s[lab.Q8]["median_first_ms"]
        self.assertGreater(difference(self.data), 0)
        self.assertLess(difference(again), 0)

    def test_fallback(self):
        self.assertEqual(lab.lookup("周末开门"), "08:00")
        self.assertEqual(lab.lookup("周末闭馆"), "22:00")
        self.assertEqual(lab.lookup("失物招领"), "东门")
        self.assertEqual(lab.lookup("年卡"), "请咨询人工")
        self.assertEqual(lab.lookup("周末几点开门？"), "请咨询人工")
        self.assertFalse(lab.grade("周末开门：08:00", "08:00"))


if __name__ == "__main__":
    unittest.main()
