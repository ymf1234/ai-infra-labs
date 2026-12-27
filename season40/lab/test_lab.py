import json
import unittest
from acceptance import trace_coverage, unique_pairs, validate
from lab import STAGES, compare, encode, golden, occupied, read, verify


class MigrationTests(unittest.TestCase):
    def test_evidence(self):
        verify()
        self.assertEqual(set(read("results.json")),set(map(str,range(781,801))))
        result=validate(read("cpu.json"),"cpu")
        self.assertEqual(result["checks"]["float16"]["changed"],["T3","T6","T9"])

    def test_edges(self):
        self.assertEqual(encode("还\n借"), [3,1,2,0,0,0,0,0])
        self.assertEqual(encode("书"*7+"还")[-1],3)
        self.assertEqual(encode("书"*8+"还"), [1]*8)
        self.assertEqual(encode(""), [0]*8)
        self.assertEqual(encode("借？"), encode("借书"))

    def test_reference_choices(self):
        self.assertEqual([r["choice"] for r in golden().values()],[0,1,1,2,0,1,1,2,1])
        self.assertEqual(sum(compare(golden())["counts"].values()),324)

    def test_unknown_case(self):
        rows=golden()
        del rows["T9"]
        with self.assertRaisesRegex(ValueError,"case id"): compare(rows)

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"duplicate"):
            json.loads('{"T1":1,"T1":2}',object_pairs_hook=unique_pairs)

    def test_changed_text(self):
        rows=golden()
        rows["T1"]["text"]="别的字"
        with self.assertRaisesRegex(ValueError,"input mismatch"): compare(rows)

    def test_missing_element(self):
        rows=golden()
        rows["T9"]["prob"].pop()
        with self.assertRaisesRegex(ValueError,"T9 prob: shape mismatch"): compare(rows)

    def test_nonfinite(self):
        for value in (float("nan"),float("inf"),None,True):
            rows=golden()
            rows["T1"]["prob"][0]=value
            with self.assertRaisesRegex(ValueError,"invalid number"): compare(rows)

    def test_choice_exact(self):
        rows=golden()
        rows["T3"]["choice"]=0
        self.assertEqual(compare(rows,"float16")["changed"],["T3"])

    def test_wrong_precision(self):
        with self.assertRaisesRegex(ValueError,"float16 failed"):
            validate(read("cpu.json"),"cpu",True)
        cpu=read("cpu.json")
        cpu["float32"]["actual_types"]["ids"]="torch.float16"
        with self.assertRaisesRegex(ValueError,"wrong type"): validate(cpu,"cpu")

    def test_skip_half(self):
        cpu=read("cpu.json")
        del cpu["float16"]
        self.assertEqual(validate(cpu,"cpu")["checks"]["float16"],"not measured")

    def test_corrupted_batch(self):
        cpu=read("cpu.json")
        cpu["bench"][0]["raw_us"][0]=0
        with self.assertRaisesRegex(ValueError,"invalid timing"): validate(cpu,"cpu")
        cpu=read("cpu.json")
        cpu["bench"][0]["p95_us"]=99
        with self.assertRaisesRegex(ValueError,"derived timing"): validate(cpu,"cpu")

    def test_broken_negative(self):
        cpu=read("cpu.json")
        cpu["swapped"]["rows"]=cpu["float32"]["rows"]
        with self.assertRaisesRegex(ValueError,"negative control"): validate(cpu,"cpu")

    def test_wrong_baseline(self):
        cpu=read("cpu.json")
        cpu["reference"]="changed"
        with self.assertRaisesRegex(ValueError,"wrong reference"): validate(cpu,"cpu")

    def test_cpu_not_target(self):
        cpu=read("cpu.json")
        with self.assertRaisesRegex(ValueError,"wrong backend"): validate(cpu,"npu")
        cpu["backend"]="npu"
        with self.assertRaisesRegex(ValueError,"invalid NPU"): validate(cpu,"npu")

    def test_union(self):
        self.assertEqual(occupied([(4,8),(0,6),(1,2)],0,10),.8)
        self.assertEqual(occupied([(-2,3),(6,12)],0,10),.7)
        with self.assertRaises(ValueError): occupied([],0,10)

    def test_classroom_trace(self):
        events=[dict(pid=2,tid=7,ts=0,dur=6,ph="X"),
                dict(pid=2,tid=8,ts=4,dur=4,ph="X"),
                dict(pid=1,tid=7,ts=0,dur=10,ph="X")]
        self.assertEqual(trace_coverage(events,"2",["7","8"],0,10)["fraction"],.8)
        with self.assertRaises(ValueError): trace_coverage(events,"2",["1"],0,10)
        with self.assertRaises(ValueError): trace_coverage(events,"2",["7"],20,30)




class RepeatTimingTests(unittest.TestCase):
    def test_repeated_benchmarks(self):
        report=read("cpu.json")
        repeats=read("repeat_timings.json")
        self.assertEqual(len(repeats),2)
        for item in repeats:
            validate(dict(report,bench=item["bench"]),"cpu")


if __name__=="__main__":
    unittest.main()
