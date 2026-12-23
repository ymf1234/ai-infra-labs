"""使用独立的预期地址和引用核对检索，避免把待测规则当成答案。"""

import json
import unittest
from fractions import Fraction
from pathlib import Path

from retrieval import Index

NORTH = ("答复", "二号停车场", ("东馆", "P1", 10))
SOUTH = ("答复", "一号停车场", ("东馆", "P2", 1))
DECLINE = ("拒答", None, None)
CLARIFY = ("追问", None, None)


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads(Path(__file__).with_name("rules.json").read_text(encoding="utf-8"))
        self.index = Index(self.rows)

    def test_changeover(self):
        old = ("答复", "四号停车场", ("东馆", "P1", 1))
        for day, expected in ((1, old), (9, old), (10, NORTH), (20, NORTH), (21, DECLINE)):
            with self.subTest(day=day):
                self.assertEqual(self.index.ask("东馆", day, "北门停车"), expected)

    def test_hall_isolation(self):
        west = ("答复", "五号停车场", ("西馆", "P1", 1))
        self.assertEqual(self.index.ask("西馆", 10, "北门停车"), west)
        self.assertEqual(self.index.ask("西馆", 10, "北门检票"), DECLINE)
        self.assertEqual(self.index.ask("未知馆", 10, "北门停车"), DECLINE)

    def test_terms(self):
        for text in ("北门停车", "停车 北门", " 北门\t停车 停车 ", "北 门　停车"):
            with self.subTest(text=text):
                self.assertEqual(self.index.ask("东馆", 10, text), NORTH)
        ticket = ("答复", "三号窗口", ("东馆", "T1", 1))
        self.assertEqual(self.index.ask("东馆", 10, "北门检票"), ticket)

    def test_no_evidence(self):
        for text in ("", "　\n ", "存包", "北门存包", "南门检票", "北门不能停车",
                     "北门停车吗", "北门Parking停车", "北门停车\u200b", "北门停车检票"):
            with self.subTest(text=text):
                self.assertEqual(self.index.ask("东馆", 10, text), DECLINE)
        self.assertEqual(Index([]).ask("东馆", 10, "北门停车"), DECLINE)

    def test_incomplete_question(self):
        for text in ("北门", "停车", "检票", "停车停车"):
            self.assertEqual(self.index.ask("东馆", 10, text), CLARIFY)
        self.assertEqual(self.index.ask("西馆", 10, "停车"), CLARIFY)

    def test_ranking(self):
        for rows in (self.rows, self.rows[::-1]):
            ranked = Index(rows)._rank("东馆", 10, frozenset({"北门", "停车"}))
            self.assertEqual([(s, r.rid) for s, r in ranked],
                             [(1, "P1"), (Fraction(1, 2), "P2"), (Fraction(1, 2), "T1")])

    def test_full_score_ties(self):
        extra = dict(hall="东馆", rid="A1", start=1, end=21, title="北门停车", answer="二号停车场")
        same = Index(self.rows + [extra])
        self.assertEqual(same.ask("东馆", 10, "北门停车"), ("答复", "二号停车场", ("东馆", "A1", 1)))
        extra["answer"] = "六号停车场"
        self.assertEqual(Index([extra] + self.rows).ask("东馆", 10, "北门停车"), CLARIFY)

    def test_versions_do_not_share_words(self):
        a = dict(hall="东馆", rid="R1", start=1, end=5, title="北门检票", answer="三号窗口")
        b = dict(a, start=5, end=10, title="南门停车", answer="一号停车场")
        index = Index([b, a])
        for day in (4, 5):
            self.assertEqual(index.ask("东馆", day, "北门停车"), DECLINE)

    def test_history_must_join(self):
        old = dict(hall="东馆", rid="R1", start=1, end=10, title="北门停车", answer="四号停车场")
        for start in (1, 3, 9, 11):
            with self.subTest(start=start), self.assertRaises(ValueError):
                Index([dict(old, start=start, end=21), old])
        with self.assertRaises(ValueError):
            Index([old, old])

    def test_row_validation(self):
        row = self.rows[0]
        for rows in (None, {}, (row,), [None], [[]], [{}], [dict(row, tag=0)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                Index(rows)
        fields = {
            "hall": ["", 1, " 东馆"], "rid": [None, [], "P1 "],
            "start": [True, 1.5, 0, -1, 10, 11], "end": [True, 10.0, 1, "10"],
            "title": ["", [], "北门", "停车检票", "北门禁停", "北门不能停车"],
            "answer": [False, " ", "\u200b", None],
        }
        for name, values in fields.items():
            for value in values:
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    Index([dict(row, **{name: value})])

    def test_query_validation(self):
        for args in (([], 10, "停车"), ("东馆", 10, None), ("东馆", 10, ["停车"])):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.index.ask(*args)
        for day in (True, False, 0, -1, 10.0, "10", None):
            with self.subTest(day=day), self.assertRaises(ValueError):
                self.index.ask("东馆", day, "北门停车")

    def test_lesson_340_canary_and_rollback(self):
        # 第 340 课：更改传入的原始数据后，旧版必须保持原来的答复。
        old = self.index
        for row in self.rows:
            if (row["hall"], row["rid"]) == ("东馆", "P2"):
                row["answer"] = "三号停车场"
        candidate = Index(self.rows)
        self.rows.clear()
        cards = [("北门停车", NORTH), ("存包", DECLINE), ("停车", CLARIFY)]

        def passed(index):
            return sum(index.ask("东馆", 10, text) == target for text, target in cards)

        self.assertEqual((passed(old), passed(candidate)), (3, 3))
        wrong = ("答复", "三号停车场", ("东馆", "P2", 1))
        self.assertEqual(candidate.ask("东馆", 10, "南门停车"), wrong)
        self.assertEqual(old.ask("东馆", 10, "南门停车"), SOUTH)
        cards.append(("南门停车", SOUTH))
        self.assertEqual((passed(old), passed(candidate)), (4, 3))


if __name__ == "__main__":
    unittest.main()
