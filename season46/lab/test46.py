"""Synthetic traces exercise the analyzer, never count as device measurements."""
import hashlib, json, math, subprocess, sys, tempfile, unittest
from pathlib import Path
from xml.etree import ElementTree
from assistant46 import ROOT, WORDS, EVENT, CASES, WEIGHTS, assess, ask, choose, encode, score, quantize
from make_android import generate
from measure46 import analyze, summarize, windows, energy
from lab import records, read

def fixture(n=600):
    out=[]
    for i in range(n):
        case=i%16
        out.append(dict(group=123,sdk=35,model="synthetic",sha256="e"*64,n=i,case=case,
                        at_ms=i*1000,forward_ms=2,thermal=0,ok=True,answered=CASES[case][1] is not None,
                        predraw_ms=20 if i<540 else 26,pss_kb=0))
    return out

class Test46(unittest.TestCase):
    def test_observed(self):
        self.assertEqual(assess(),dict(ok=16,wrong=[],answers=12,refusals=4))
        self.assertEqual([q for q,_ in CASES[:12]],WORDS)
        self.assertEqual(ask("在哪集合"),"星湾公园东门")
        self.assertEqual(ask("几时"),"19:30")
    def test_refusal(self):
        for q in ["","哪里集合？","临时改期","哪天封路","几点开跑，哪里集合","取消报名"]:
            self.assertIsNone(ask(q))
        self.assertIsNone(choose([.5,.5,0,0]))
        self.assertEqual(choose([0,.5,0,0]),"time")
    def test_shape(self):
        self.assertEqual(score(encode("哪里集合"),WEIGHTS),[0,0,1.05,0])
        with self.assertRaises(ValueError):score([1],WEIGHTS)
        with self.assertRaises(ValueError):choose([1])
    def test_quantized(self):
        self.assertEqual(assess(quantize(4))["wrong"],["几时"])
        self.assertEqual(assess(quantize(8)),assess())
        with self.assertRaises(ValueError):quantize(2)
    def test_simulated_trace(self):
        v=summarize(fixture())
        self.assertEqual((v["rows"],v["cases"],v["errors"],v["useful"],v["correct_refusals"]),(600,16,0,452,148))
        self.assertEqual(v["windows"]["0"]["change_pct"],30)
        self.assertIsNone(v["peak_sampled_pss_kb"])
        self.assertIsNone(v["energy_j"])
        self.assertEqual(v["predraw_p95_ms"],26)
    def test_reject_corrupt(self):
        for k,v in [("model","wrong"),("group",1),("sha256","d"*64),("case",8),("n",1),
                    ("at_ms",0),("thermal",7),("predraw_ms",1),("predraw_ms",float("nan")),
                    ("ok","false"),("answered",False),("pss_kb",-1)]:
            a=fixture(4)
            a[2][k]=v
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):summarize(a)
    def test_missing_tail(self):
        self.assertIsNone(summarize(fixture(250))["windows"]["0"]["change_pct"])
        self.assertIsNone(windows([dict(at_ms=0,case=1,predraw_ms=0),
                                    dict(at_ms=540000,case=1,predraw_ms=15)])["1"]["change_pct"])
    def test_series_or_manual(self):
        a=fixture(3)
        a[0]["ok"]=False
        a[1]["predraw_ms"]=101
        a[2]["predraw_ms"]=100
        a[1]["pss_kb"]=3400
        a[1]["battery_raw"]=302
        a[2]["battery_raw"]=304
        v=summarize(a)
        self.assertEqual((v["errors"],v["useful"],v["peak_sampled_pss_kb"]),(1,1,3400))
        self.assertEqual(v["battery_raw_range"],[302,304])
        a[0]["n"]=-1
        self.assertEqual(summarize(a[:1])["mode"],"manual")
        with self.assertRaises(ValueError):summarize(a)
    def test_energy(self):
        self.assertEqual(energy(18,7.2,3),3.6)
        for values in [(8,2,0),(3,4,1),(None,3,1),(8,float("inf"),2)]:
            self.assertIsNone(energy(*values))
    def test_jsonl_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"runs.jsonl"
            p.write_text("\n".join(json.dumps(r) for r in fixture(600)))
            self.assertEqual(analyze(p,100),[summarize(fixture())])
            p.write_text("")
            with self.assertRaises(ValueError):analyze(p,100)
    def test_project_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"fake"
            p.write_bytes(b"TEST-ONLY: not an inference artifact")
            project=Path(tmp)/"android"
            stamp=generate(p,project)
            root=project/"app/src/main"
            self.assertEqual(hashlib.sha256((root/"assets/lake.pte").read_bytes()).hexdigest(),stamp)
            card=json.loads((root/"assets/card.json").read_text())
            self.assertEqual((card["words"],card["cases"],card["event"],card["sha256"]),(WORDS,CASES,EVENT,stamp))
            self.assertEqual((root/"java/course/lake46/MainActivity.java").read_bytes(),(ROOT/"MainActivity.java").read_bytes())
            self.assertFalse(ElementTree.parse(root/"AndroidManifest.xml").findall("uses-permission"))
            with self.assertRaises(FileExistsError):generate(p,project)
    def test_supplied_models(self):
        from replay_pte import checked
        with tempfile.TemporaryDirectory() as temp:
            for model in checked():
                dest = Path(temp) / model.stem
                sha = generate(model, dest)
                assets = dest / "app/src/main/assets"
                self.assertEqual((assets / "lake.pte").read_bytes(), model.read_bytes())
                self.assertEqual(json.loads((assets / "card.json").read_text())["sha256"], sha)
                self.assertEqual(sha, read("host-export.json")["artifacts"][model.name]["sha256"])
    def test_bad_copy(self):
        from replay_pte import checked
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            for name in ("host-export.json", "portable.pte", "lake.pte"):
                (base / name).write_bytes((ROOT / name).read_bytes())
            model = base / "portable.pte"
            raw = model.read_bytes()
            model.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "portable.pte"):
                checked(base)
    def test_replay(self):
        self.assertEqual(read("results.json"),records())
        self.assertEqual(list(records()),list(map(str,range(901,921))))
        self.assertEqual(read("public.json")["peak_RSS_GiB"]["max_sequence"],2048)
if __name__=="__main__":unittest.main()
