"""运行 python3 -B -m unittest -v test_lab。"""
from copy import deepcopy
import json
import unittest

import governance as g
import lab


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        self.data = g.load()
        self.packet = g.approved_packet()
        self.target = {"model":"M3", "index":"I3"}

    def check_gate(self, packet=None, items=g.BUNDLE):
        return g.gate(self.data, packet or self.packet, {"C1"}, self.target, items)

    def test_941_manifest(self):
        result = lab.records()["941"]
        self.assertEqual(result["行来源"][1], ["A1", 2, "5公里"])
        self.assertEqual(result["意外增加"], ["C1"])

    def test_942_permissions(self):
        self.assertEqual(lab.records()["942"]["按批次检查训练"],
                         {"D1":True, "D2":False, "D3":True})
        self.assertFalse(lab.records()["942"]["空批次允许训练"])

    def test_943_vocab(self):
        self.assertEqual(lab.records()["943"]["逐题通过"],
                         {"T1":[True, True], "T2":[False,True]})

    def test_944_impact(self):
        found, edges = g.descendants(g.edges_for(self.data), "C1")
        self.assertEqual(found, ["C1","D2","I2","M2","R2","S2"])
        self.assertIn(["M2","S2"], edges)
        self.assertIn(["I2","S2"], edges)

    def test_graph_cycle(self):
        self.assertEqual(g.descendants({"A":["B"], "B":["A"]}, "A")[0], ["A","B"])

    def test_945_served(self):
        self.assertEqual(lab.records()["945"]["部署模型运行快照"]["Q7"],
                         ["S2","M2","R2","D2"])

    def test_946_matrix(self):
        self.assertEqual(lab.records()["946"]["矩阵"], {
            "观众":[True,False,False],"志愿者":[True,True,False],"内部":[True,False,True]})
        for role in ("", None, "未知"):
            self.assertFalse(g.can_read(self.data, role, "B1"))

    def test_947_mixed(self):
        self.assertTrue(g.can_reuse(self.data, "内部", ["B1","C1"]))
        self.assertFalse(g.can_reuse(self.data, "观众", ["B1","C1"]))
        for role in g.ROLES:
            self.assertFalse(g.can_reuse(self.data, role, ["C1","V1"]))
            self.assertFalse(g.can_reuse(self.data, role, ["X1"]))
            self.assertFalse(g.can_reuse(self.data, role, []))

    def test_948_rank(self):
        self.assertEqual(g.search(self.data, "观众"), ["B1"])
        self.assertEqual(g.search(self.data, "内部", 2), ["C1","B1"])
        self.assertEqual(g.search(self.data, "内部", 2, {"C1"}), ["B1"])
        self.assertEqual(g.search(self.data, "未知"), [])
        with self.assertRaises(ValueError):
            g.search(self.data, "观众", -1)

    def test_949_isolation(self):
        for i in range(5):
            row = ["模拟甲","东区",4,"I2","题目"]
            key = g.cache_key(*row)
            row[i] = "不同值"
            self.assertNotEqual(key, g.cache_key(*row))
        self.assertFalse(g.can_reuse(self.data, "内部", ["C1"], {"C1"}))

    def test_950_transition(self):
        self.assertEqual(g.replay(self.data,"逐次复核")["决定"][:3], [True,False,False])
        self.assertEqual(lab.records()["950"]["换岗后历史"], ["B1"])

    def test_951_admission(self):
        form = lab.records()["951"]["候选"]
        self.assertEqual(g.intake(form,self.data), [])
        for bad in (" ", "R1", "R9", None):
            self.assertTrue(g.intake(dict(form,任务=bad),self.data))
        self.assertTrue(g.intake(dict(form,任务="R2",模型="M2"),self.data))

    def test_952_manifest(self):
        manifest = self.packet["报告"]["清单"]
        self.assertFalse(g.verify_bundle(g.BUNDLE, manifest))
        self.assertEqual(g.verify_bundle(g.BUNDLE + (g.BUNDLE[0],), manifest),
                         {"重复登记":["model"]})
        self.assertEqual(lab.records()["952"]["错误包"],
                         {"缺少":["env"],"多出":["note"],"不符":["vocab"]})

    def test_953_scores(self):
        report = self.packet["报告"]
        self.assertTrue(g.score(report))
        report["题目"][8][1] = True
        report["题目"][-1][1] = False
        self.assertFalse(g.score(report))
        report["题目"][-1] = report["题目"][-2]
        self.assertFalse(g.score(report))
        self.assertFalse(g.score({"题目":[]}))

    def test_report_binding(self):
        self.assertFalse(self.check_gate())
        self.packet["报告"]["修订"] = 2
        self.assertEqual(self.check_gate(), ["缺少对应的批准"])

    def test_content_drift(self):
        self.data["sources"]["B1"]["rows"] = ["错误地点"]
        self.assertIn("受测组合已变", self.check_gate())

    def test_954_archive(self):
        self.assertEqual(lab.records()["954"]["保留答复"], ["乙"])
        self.assertEqual(lab.records()["954"]["从归档重建"], ["B1"])

    def test_955_parents(self):
        self.assertFalse(g.training_errors(self.data,"M3"))
        for links in ({"M3":["M2"],"M2":[]},{"M3":["M3"]},{"M3":["M8"]}):
            self.assertTrue(g.training_errors(self.data,"M3",parents=links))
        self.data["snapshots"]["D1"].append("C1")
        self.assertTrue(self.check_gate())

    def test_missing_train(self):
        for refs in ([],["X1"]):
            self.data["snapshots"]["D3"] = refs
            self.assertTrue(g.training_errors(self.data, "M3"))
        self.data["runs"]["R4"] = deepcopy(self.data["runs"]["R3"])
        self.assertIn("M3 来源待查", g.training_errors(self.data,"M3"))

    def test_956_minimal(self):
        row = lab.records()["956"]["事件"]
        self.assertEqual(len(row),6)
        self.assertEqual(g.audit_event(dict(row,正文="蓝箱",备注="练习",其他="新增")),row)
        for bad in ({"请求":"蓝箱"},{"分钟":True},{"目标":"随意"},{"规则":None},{"原因":"自由输入"}):
            with self.assertRaises(ValueError):
                g.audit_event({**row,**bad})

    def test_957_inventory(self):
        result = lab.records()["957"]
        self.assertEqual(result["实物核对"],{"M1":"齐全","M2":"缺任务","M3":"缺快照","M4":"未登记"})
        self.assertEqual(result["有记录缺实物"],["M5"])
        for refs,reason in (([],"空批次"),(["A1","Z1"],"缺来源 Z1")):
            state,_ = g.inventory(["M"],{"M":"R"},{"R":"D"},{"D":refs},["A1"])
            self.assertEqual(state["M"],reason)

    def test_958_counterexamples(self):
        self.assertEqual(g.replay(self.data,"旧卡")["错放题号"], [2,3])
        self.assertEqual(g.replay(self.data,"全部拒绝")["错拒题号"], [1,4])
        self.assertEqual(g.replay(self.data,"逐次复核")["决定"], [1,0,0,1,0,0])
        for expected, actual in (([],[]),([True],[]),([],[False])):
            with self.assertRaises(ValueError):
                g.compare(expected,actual)

    def test_959_fallback(self):
        self.assertEqual(g.fallback(["S2","S1"],{"S2"},{"S1"}),"暂停")
        self.assertEqual(g.fallback(["S2","S1"],{"S1","S2"},{"S1"}),"S1")

    def test_960_normal(self):
        row = g.incident(self.data)
        self.assertTrue(row["验收通过"])
        self.assertEqual(row["现役部署"],["S3"])
        self.assertEqual(row["保留缓存"],["乙"])
        self.assertEqual(row["可交付队列"],["Q8"])
        self.assertEqual(row["回放"],[[role,ref,ref=="B1","星湾公园东门" if ref=="B1" else None]
                                     for role in g.ROLES for ref in ("B1","C1")])

    def test_faults(self):
        for fault in g.FAULTS[1:]:
            with self.subTest(fault=fault):
                self.assertFalse(g.incident(self.data,fault)["验收通过"])
        self.assertEqual(self.data,g.load())

    def test_no_approval(self):
        row = g.incident(self.data, "no-approval")
        self.assertEqual(row["入口"]["首页"],"暂停")
        self.assertEqual(row["现役部署"],[])
        self.assertEqual(row["可交付队列"],[])

    def test_independent_paths(self):
        row = g.incident(self.data,"reused-cache")
        self.assertEqual(row["不符项"],[])
        self.assertEqual(row["错误残留"],["甲"])
        self.assertEqual(g.incident(self.data,"allow-old")["不符项"],[["内部","C1"]])

    def test_all_records(self):
        expected = json.loads((g.ROOT / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(list(expected), list(map(str,range(941,961))))
        self.assertEqual(g.digest(lab.records()),g.digest(expected))


if __name__ == "__main__":
    unittest.main()
