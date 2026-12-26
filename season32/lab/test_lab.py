"""Offline regression checks including fresh workers. No network or model download."""
import json
import statistics
import tempfile
import unittest
from pathlib import Path

import lab


class CacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=lab.prefill()
        cls.frames=[lab.frame(lab.MANUAL,cls.rows,i) for i in range(8)]
        cls.data=json.loads((lab.ROOT/'results.json').read_text(encoding='utf8'))

    def test_recorded_runs(self):
        second=json.loads((lab.ROOT/'repeat.json').read_text(encoding='utf8'))
        for r in [self.data,second]:
            lab.validate(r)
            self.assertEqual(r['632']['payload_with_envelopes'],r['631']['framed_bytes']+8)
            self.assertEqual(r['634']['reader']['missing'],[3])
            self.assertEqual(r['639']['changed_payloads'],8)
            self.assertEqual(r['639']['other_tenant']['reused'],0)
        for k in [621,622,623,624,625,626,628,629,630,631,633,638,639,640]:
            self.assertEqual(self.data[str(k)],second[str(k)])

    def test_manual(self):
        self.assertEqual([x['sent'] for x in self.data['621']['rounds']],[67,74,79])
        self.assertEqual(lab.manual_tests(self.rows),{str(i):self.data[str(i)] for i in range(621,626)})
        self.assertEqual(len(lab.payload(self.rows)),8192)
        self.assertEqual(lab.ROW.size,128)

    def test_raw_roundtrip(self):
        restored=[]
        for i,frame in enumerate(self.frames):
            restored.extend(lab.restore(frame,lab.MANUAL,i))
        self.assertEqual(self.rows,restored)
        for q in lab.QUESTIONS:
            self.assertEqual(lab.predict(restored,q),lab.predict([],lab.MANUAL+q))

    def test_identity(self):
        for index in range(8):
            frame=self.frames[index]
            with self.assertRaises(ValueError):
                lab.restore(frame,lab.MANUAL,(index+1)%8)
            with self.assertRaises(ValueError):
                lab.restore(frame,lab.MANUAL,index,"fixture-v2")
            with self.assertRaises(ValueError):
                lab.restore(frame,lab.MANUAL,index,tenant="other")
            with self.assertRaises(ValueError):
                lab.restore(frame,lab.MANUAL.replace("东","西"),index)

    def test_corruption(self):
        for b in (b"",b"9",self.frames[0][:-1],self.frames[0]+b"bad",
                  self.frames[0][:-1]+bytes([self.frames[0][-1]^1])):
            with self.assertRaises(ValueError):lab.restore(b,lab.MANUAL,0)

    def test_edit_boundaries(self):
        self.assertEqual(lab.matched('东','东门'),1)
        self.assertEqual(lab.matched('东门','东'),1)
        for i in [0,5,7,8,9,20,50,63,64]:
            text=lab.MANUAL[:i]+"西"+lab.MANUAL[i+1:]
            result=lab.choose(self.frames,lab.MANUAL,text)
            self.assertEqual(result['reused'],i//8*8)
            self.assertEqual(result['max_abs'],0)
            self.assertEqual(result['reused']+result['rebuilt'],len(text))

    def test_storage(self):
        d={}
        with tempfile.TemporaryDirectory() as temp:
            frames=lab.storage_tests(d,self.rows,Path(temp))
        self.assertEqual(frames,self.frames)
        self.assertEqual(d['628']['replay_hits'],{"1":1,"2":5,"3":8,"4":8})
        self.assertEqual(d['630']['rebuilt'],48)
        self.assertEqual(d['630']['max_abs'],0)

    def test_fresh_processes(self):
        ref=lab.predict([],lab.MANUAL+lab.QUESTIONS[1])
        for missing in [None,0,3,7]:
            result=lab.transfer(missing)
            self.assertTrue(result['different_processes'])
            record=result['reader']
            self.assertEqual(record['answer'],ref)
            self.assertEqual(record['missing'],[missing] if missing is not None else [])
            self.assertEqual(record['reused'],64 if missing is None else missing*8)
            self.assertEqual(record['reused']+record['rebuilt'],64)

    def test_moments(self):
        for k,items in {'627':['read','write'],'636':['copy','checked_restore','recalculate']}.items():
            for key in items:
                row=self.data[k][key]
                self.assertEqual(lab.moments(row['ns']),row)
        for row in self.data['635']:
            self.assertEqual(len(row['put_wait_ns']),6)
            self.assertEqual(round(sum(row['put_wait_ns'])/1e6,3),row['total_put_ms'])
        time=self.data['637']
        samples=time['times_ns']
        self.assertEqual(len(samples),5)
        self.assertEqual(sorted(samples),samples)
        self.assertEqual(time['first_ms'],round(samples[0]/1e6,5))
        self.assertEqual(time['mean_gap_ms'],round((samples[4]-samples[0])/4e6,5))

    def test_costs(self):
        self.assertEqual(lab.wire_ms(8,2,.5),4.40625)
        self.assertAlmostEqual(lab.wire_ms(8,self.data['638']['break_even_gibps'],.5),6)
        for args in [(8,0,1),(8,-1,.5),(-1,2,.5),(8,2,-1)]:
            with self.assertRaises(ValueError):lab.wire_ms(*args)
        self.assertEqual(self.data['640']['slow_link']['reused'],0)

if __name__=='__main__':unittest.main()
