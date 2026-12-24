"""标准库单元测试、交叉对照和故障注入。"""
import copy
import itertools
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import pipeline as p


def row(i, text, family=None):
    return {"id":i, "family":family or i, "text":text, "use":["train"]}


class IngestTests(unittest.TestCase):
    def setUp(self):
        self.raw,self.held = p.inputs()

    def test_baseline(self):
        key, files, stats = p.compile_corpus(self.raw,self.held)
        self.assertEqual(stats["counts"], dict(train=4,repeat=1,holdout=3,review=1,invalid=1,purpose=1,short=1))
        self.assertEqual((stats["active"],stats["targets"],stats["blocks"]),(12,8,2))
        self.assertEqual(p.digest(files["manifest.json"]),key)
        self.assertNotIn(b"example.org", b"".join(files.values()))
        self.assertEqual(p.compile_corpus(self.raw,self.held),(key,files,stats))

    def test_raw_offsets(self):
        raw = b"\xff\r\n\n" + p.wire(row("ok","松月")).rstrip(b"\n")
        entries = list(p.read_rows(raw))
        self.assertEqual([r["offset"] for r,_ in entries],[0,3,4])
        self.assertEqual(entries[2][1]["id"],"ok")
        for r,_ in entries:
            i = r["offset"]
            self.assertEqual(p.digest(raw[i:i+r["size"]]),r["sha256"])

    def test_contract(self):
        bad = [b'{"id":"a","id":"b"}', b'{"id":NaN}', b'{"id":3}', b"null",
               b'{"id":"a","family":"a","use":["train"],"text":"\\ud800"}',
               p.wire(row("UP","湖光")), p.wire(row("a",False)),
               p.wire(row("a","湖\t光")), p.wire(dict(row("a","湖光"),use="train")),
               p.wire(dict(row("a","湖光"),extra="未知"))]
        for data in bad:
            with self.subTest(data=data):
                self.assertEqual(next(p.read_rows(data))[0]["status"],"invalid")
        with self.assertRaisesRegex(ValueError,"重复字段"):
            p.parse(b'{"id":"a","id":"a"}')

    def test_priority_and_isolation(self):
        raw = p.wire(dict(row("letter","name@example.org"),use=["display"]))
        rec,_ = next(p.read_rows(raw))
        self.assertEqual(rec["status"],"purpose")
        self.assertNotIn("text",rec)

    def test_malformed_holdout(self):
        for data in (b"", b"{}\n", b"\xff", self.held*2,
                     p.wire(dict(id="test",family="exam",text="短"))):
            with self.subTest(data=data), self.assertRaises(ValueError):
                p.shortlist(self.raw,data)

    def test_identifier_conflict(self):
        with self.assertRaisesRegex(ValueError,"重复"):
            p.shortlist(self.raw*2, self.held)
        with self.assertRaisesRegex(ValueError,"重叠"):
            p.shortlist(self.raw+p.wire(row("q01","冲突")), self.held)

    def test_empty_batch(self):
        for data in (b"",b"{}\n",p.wire(row("x","春风又来"))):
            with self.assertRaisesRegex(ValueError,"无可用"):
                p.compile_corpus(data,self.held)

    def test_nfc_and_order(self):
        pages = [row("z","e\u0301茶"),row("a","é茶")]
        _, one = p.shortlist(p.jsonl(pages),self.held)
        _, two = p.shortlist(p.jsonl(reversed(pages)),self.held)
        self.assertEqual([d["id"] for d in one],["a"])
        self.assertEqual(one[0]["sources"],[2,1])
        self.assertEqual(two[0]["sources"],[1,2])
        self.assertEqual(p.encode(one),p.encode(two))

    def test_block_paths(self):
        ledger,docs = p.shortlist(self.raw,self.held)
        self.assertEqual([r["via"] for r in ledger[5:8]],["family","exact","near"])
        self.assertEqual([r["text"] for r in docs],["海风","茶香","松月","山路"])

    def test_chain(self):
        a,b,c = row("a","山水"),row("b","山水月"),row("c","水月")
        self.assertFalse(p.grams(a["text"]) & p.grams(c["text"]))
        graph = p.containment([b,c],[a])
        self.assertEqual(graph["c"],dict(via="near",parent="b",root="a"))
        self.assertEqual(p.containment([c,b],[a]),graph)

    def test_index_against_brute_force(self):
        # 独立枚举小词表，用全部配对核查倒排候选是否漏边。
        words = ["".join(t) for t in itertools.product("甲乙丙",repeat=3)]
        for i,a in enumerate(words):
            for j,b in enumerate(words):
                y,z = p.grams(a),p.grams(b)
                expected = len(y&z)/len(y|z)>=.5
                actual = p.containment([row("x",a)],[row("q",b)])
                self.assertEqual("x" in actual,expected,(i,j,a,b))


class PackingTests(unittest.TestCase):
    def setUp(self):
        self.ledger,self.docs = p.shortlist(*p.inputs())
        self.vocab,self.blocks = p.encode(self.docs)

    def test_boundaries_and_loss(self):
        for b in self.blocks:
            self.assertEqual(b["boundaries"],[0,3,6])
            self.assertEqual(b["position"],[0,1,2,0,1,2])
            self.assertEqual(b["loss"],[1,1,0,1,1,0])
            self.assertEqual(b["tokens"][2::3],[1,1])

    def test_padding(self):
        _,blocks = p.encode(self.docs[:3])
        last = blocks[-1]
        self.assertEqual(last["boundaries"],[0,3])
        self.assertEqual(last["tokens"][3:],[0]*3)
        self.assertEqual(last["loss"],[1,1,0,0,0,0])

    def test_oversize(self):
        _,blocks = p.encode([row("fit","一二三四五")])
        self.assertEqual(blocks[0]["boundaries"],[0,6])
        with self.assertRaisesRegex(ValueError,"超长"):
            p.encode([row("long","一二三四五六")])

    def test_broken_lanes(self):
        for key,index,value in [("position",3,3),("loss",2,1),("boundaries",1,4),("tokens",5,0)]:
            blocks = copy.deepcopy(self.blocks)
            blocks[0][key][index] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.validate(self.ledger,self.docs,self.vocab,blocks)

    def test_missing_lineage(self):
        self.docs[0]["sources"].pop()
        with self.assertRaisesRegex(ValueError,"来源"):
            p.validate(self.ledger,self.docs,self.vocab,self.blocks)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.raw,self.held = p.inputs()
        self.new = self.raw.replace("春风又来".encode(),"碧潭".encode())
        self.key = p.install(self.root,self.raw,self.held)["version"]

    def test_repeat(self):
        p.install(self.root,self.raw,self.held)
        self.assertEqual(len(list((self.root/"versions").iterdir())),1)
        self.assertEqual(self.key,p.current(self.root)[0])

    def test_lineage(self):
        self.assertEqual(p.trace(self.root,5)["blocks"],[0])
        self.assertEqual(p.trace(self.root,5)["representatives"],["b01"])
        self.assertEqual(p.trace(self.root,8)["blocks"],[])
        self.assertEqual(p.trace(self.root,8)["entry"]["root"],"q01")
        with self.assertRaises(ValueError):
            p.trace(self.root,0)

    def test_inactive_version(self):
        newer = p.install(self.root,self.new,self.held)
        self.assertEqual((newer["active"],newer["targets"],newer["blocks"]),(15,10,3))
        self.assertNotEqual(self.key,newer["version"])
        p.check_version(self.root/"versions"/self.key,self.key)
        self.assertEqual(p.install(self.root,self.raw,self.held)["version"],self.key)

    def test_faults_before_switch(self):
        for mode,typ in [("corrupt",ValueError),("stop",RuntimeError)]:
            with self.assertRaises(typ):
                p.install(self.root,self.new,self.held,mode)
            self.assertEqual(p.current(self.root)[0],self.key)
        self.assertFalse(list(self.root.glob("candidate-*")))

    def test_replace_error(self):
        with patch.object(p.os,"replace",side_effect=OSError("写入故障")),self.assertRaises(OSError):
            p.install(self.root,self.new,self.held)
        self.assertEqual(p.current(self.root)[0],self.key)

    def test_corruption_each_file(self):
        for name in (*p.FILES,"manifest.json"):
            file = self.root/"versions"/self.key/name
            raw = file.read_bytes()
            file.write_bytes(raw[:-1]+b"!")
            with self.assertRaisesRegex(ValueError,"摘要不符"):
                p.current(self.root)
            with self.assertRaises(ValueError):
                p.install(self.root,self.raw,self.held)
            file.write_bytes(raw)

    def test_bad_pointer(self):
        (self.root/"CURRENT").write_text("../other",encoding="ascii")
        with self.assertRaises(ValueError):
            p.current(self.root)

    def test_resume(self):
        with self.assertRaises(RuntimeError):
            p.consume(self.root,1)
        db = sqlite3.connect(self.root/"progress.sqlite")
        try:
            self.assertEqual(db.execute("SELECT b,n FROM done").fetchall(),[(0,4)])
            self.assertEqual(db.execute("SELECT n FROM totals").fetchall(),[(4,)])
        finally:
            db.close()
        result = p.consume(self.root)
        self.assertEqual((result["added"],result["targets"]),(1,8))
        self.assertEqual(p.consume(self.root)["added"],0)

    def test_new_version_separate(self):
        self.assertEqual(p.consume(self.root)["added"],2)
        p.install(self.root,self.new,self.held)
        result = p.consume(self.root)
        self.assertEqual((result["added"],result["targets"]),(3,10))

    def test_demo(self):
        self.assertTrue(p.demo()["old_readable"])


if __name__ == "__main__":
    unittest.main()
