from itertools import product
from pathlib import Path
from struct import pack
import subprocess
import sys
import tempfile
import unittest
import json

from qlab import (nibbles,signed_values,train,TRAIN,decode,encode,gatecheck,
                  evaluate,report,HOLDOUT)

TABLE = bytes.fromhex("0100401701220010020131")
ROW = bytes.fromhex("0400409238b739db3a1701752231171272")


class LabTests(unittest.TestCase):
    def test_reference_train(self):
        self.assertEqual(train(TRAIN),[[14,2,2,1],[3,4,1,1],[1,2,5,1],[2,1,2,6]])
        self.assertEqual(encode(train(TRAIN),1), TABLE)
        self.assertEqual(encode(train(TRAIN),4), ROW)

    def test_tokens(self):
        for dataset in ({"北":"甲"}, dict(TRAIN, 北="午")):
            with self.assertRaises(ValueError):
                train(dataset)

    def test_pair_order(self):
        for a,b in product(range(-8,8),repeat=2):
            raw = nibbles([a,b])
            self.assertEqual(raw[0],(b%16)*16+a%16)
            self.assertEqual(signed_values(raw,2),[a,b])

    def test_signed_odd_and_pair(self):
        self.assertEqual(nibbles([-1,2,-8,7,0]),bytes.fromhex("2f7800"))
        self.assertEqual(signed_values(bytes.fromhex("2f7800"),5),[-1,2,-8,7,0])
        self.assertEqual(signed_values(nibbles([]),0),[])
        for seq in ([8],[-9],[1.5],[False]):
            with self.assertRaises(ValueError):
                nibbles(seq)
        for b,n in [(b"",-1),(b"",1),(b"x",1),(b"x",3),(b"xx",2)]:
            with self.assertRaises(ValueError):
                signed_values(b,n)

    def test_order_can_change_predictions(self):
        # The bytes remain structurally legal. Only the known-answer test detects this.
        broken = ROW[:-8] + bytes(16*(b%16)+b//16 for b in ROW[-8:])
        self.assertEqual(len(broken),len(ROW))
        self.assertNotEqual(decode(broken),decode(ROW))
        self.assertFalse(gatecheck(broken)["accepted"])

    def test_bad_shape(self):
        for b in [ROW,TABLE]:
            for n in range(len(b)):
                with self.assertRaises(ValueError):
                    decode(b[:n])
            with self.assertRaises(ValueError):
                decode(b+b"x")
        for z in (0,2,3,5,255):
            with self.assertRaises(ValueError):
                decode(bytes([z])+ROW[1:])

    def test_nonpositive_and_nonfinite(self):
        for bad in (0,-1,float("nan"),float("inf"),-float("inf")):
            with self.assertRaises(ValueError):
                decode(ROW[:1]+pack("<e",bad)+ROW[3:])
        for tail in (b"\xff"*8, b"\0"*8):
            with self.assertRaises(ValueError):
                decode(ROW[:-8]+tail)

    def test_bad_matrix(self):
        for w in ([[0]*4]*4, [[1]*3]*4, [[-1]*4]*4,
                  [[1e-20]*4]*4, [[float("nan")]*4]*4, [[1e9]*4]*4):
            with self.assertRaises(ValueError):
                encode(w,4)
        with self.assertRaises(ValueError):
            encode(train(TRAIN),2)
        with self.assertRaises(ValueError):
            # Every count in the first row would become zero with a table scale.
            encode([[1]*4]+[[100]*4]*3,1)

    def test_critical_tie(self):
        r = gatecheck(TABLE)
        self.assertEqual(r["grade"]["missed_sensitive"],("南",))
        self.assertTrue(r["checks"]["ppl"])
        self.assertFalse(r["accepted"])
        self.assertEqual(r["grade"]["samples"][1]["top"],["甲","乙"])

    def test_unseen_task(self):
        # A valid model can assign probability zero to a new target.
        gr = evaluate(decode(ROW),list(HOLDOUT)+[("北","丁")])
        self.assertIsNone(gr.ppl)
        self.assertEqual(gr.correct,4)
        self.assertEqual(gr.total,5)
        for samples in ([],[("门","丙")],[("北","未")]):
            with self.assertRaises(ValueError):
                evaluate(decode(ROW),samples)

    def test_reference_scores(self):
        r = report()
        self.assertAlmostEqual(r["baseline"]["grade"]["ppl"],1.781683285687363)
        self.assertAlmostEqual(r["candidates"]["table"]["grade"]["ppl"],1.592313651321733)
        self.assertAlmostEqual(r["candidates"]["row"]["grade"]["ppl"],12/7)
        self.assertEqual(r["accepted"],["row"])
        self.assertEqual(report(budget=16)["accepted"],[])
        self.assertEqual(report(ceiling=1.7)["accepted"],[])

    def test_budget_and_quality(self):
        for b,t in product(range(8,33),range(140,221)):
            self.assertEqual(gatecheck(ROW,b,t/100)["accepted"], b>=17 and t*7>=1200)
            self.assertFalse(gatecheck(TABLE,b,t/100)["accepted"])
        for b,t in [(-1,1.8),(8,-1),(17,float("nan")),(3.5,1.8)]:
            with self.assertRaises(ValueError):
                gatecheck(ROW,b,t)

    def test_cli_export_readback_no_clobber(self):
        args = [sys.executable,"-B",str(Path(__file__).with_name("qlab.py"))]
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)/"packet"
            cmd = args+["--export",str(out)]
            first = json.loads(subprocess.check_output(cmd))
            self.assertEqual(first["accepted"],["row"])
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            for name,payload in (("row",ROW),("table",TABLE)):
                binary = out/(name+".bin")
                self.assertEqual(binary.read_bytes(),payload)
                fresh = json.loads(subprocess.check_output(args+["--inspect",str(binary)]))
                self.assertEqual(fresh["accepted"],name=="row")


if __name__ == "__main__":
    unittest.main()
