"""All tests run offline with the Python standard library."""
import json
import subprocess
import sys
import unittest

import lab


class Review(unittest.TestCase):
    def setUp(self):
        self.raw = lab.read(lab.ROOT / 'cpu.json')

    def test_20_replays(self):
        rows = lab.records(self.raw)
        self.assertEqual(set(rows), {str(i) for i in range(821,841)})
        for n,row in rows.items():
            out=subprocess.check_output([sys.executable,'-BI',str(lab.ROOT/'lab.py'),'show',n])
            self.assertEqual(json.loads(out),row)

    def test_weights(self):
        raw=(lab.ROOT/'weights.f32').read_bytes()
        self.assertEqual(len(raw),148096)
        self.assertEqual(lab.sha256(raw).hexdigest(),lab.WEIGHTS)

    def test_two_bad_results(self):
        for key in ('mean_fault','qkv_fault'):
            self.assertGreater(self.raw[key]['grad_error'],0.09)
            self.assertGreater(self.raw[key]['update_error'],0.01)

    def test_cannot_pass_bad_case(self):
        self.raw['mean_fault']['grad_error']=0
        for r in self.raw['mean_fault']['ranks']:
            r['grad_error']=0
        with self.assertRaisesRegex(ValueError, 'mean_fault'):
            lab.checked_rows(self.raw)

    def test_bad_axis(self):
        self.raw['both']['ranks'][2]['coords']=[0,0,1]
        with self.assertRaisesRegex(ValueError,'coords'):
            lab.checked_rows(self.raw)

    def test_nonfinite(self):
        self.raw['triple']['ranks'][7]['grad_error']=float('nan')
        with self.assertRaisesRegex(ValueError,'finite'):
            lab.checked_rows(self.raw)

    def test_missing_send(self):
        self.raw['pp']['ranks'][1]['stage_send_bytes']=4096
        with self.assertRaisesRegex(ValueError,'send'):
            lab.checked_rows(self.raw)

    def test_missing_timing(self):
        self.raw['dp']['ranks'][1]['times_ns'].pop()
        with self.assertRaisesRegex(ValueError,'time'):
            lab.checked_rows(self.raw)

    def test_plan(self):
        plan=lab.group_plan([20512,8256,8256],[True,False,False])
        self.assertEqual(plan['extra_rx'],33024)
        self.assertEqual(plan['total_rx'],107072)
        with self.assertRaises(ValueError):
            lab.group_plan([20512,8256,8256,32],[True]*4)

    def test_schedule(self):
        row=lab.records(self.raw)['835']
        self.assertEqual(row['flush']['max_live'],[4,4])
        self.assertEqual(row['alternating']['max_live'],[2,1])
        self.assertEqual(row['flush']['idle_slots'],row['alternating']['idle_slots'])
        broken=row['alternating']['stages']
        broken[1][:2]=['F0','.']
        with self.assertRaisesRegex(ValueError,'dependency'):
            lab.schedule(broken)

    def test_efficiency(self):
        self.assertAlmostEqual(lab.weak(6258,5645)['efficiency'],0.90204538)
        self.assertAlmostEqual(lab.strong(10,7,2)['efficiency'],5/7)
        with self.assertRaises(ValueError):
            lab.strong(12,0,2)

    def test_replay_partial(self):
        self.raw.pop('both')
        self.raw.pop('triple')
        self.assertEqual(len(lab.checked_rows(self.raw,False)),10)
        with self.assertRaises(KeyError):
            lab.records(self.raw)


if __name__=='__main__':
    unittest.main()
