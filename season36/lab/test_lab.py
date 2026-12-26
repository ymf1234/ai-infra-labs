import json
from pathlib import Path
import tempfile
import unittest

from audio_lab import (Player, blocks, ending, field, onset, queue_gaps, read_wav,
                       revised, save_wav)
from lab import BASE, decision, load, run


class ReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run()

    def test_all_records(self):
        self.assertEqual(self.r, load(BASE/'results.json'))
        self.assertEqual(sorted(self.r), list(map(str, range(701,721))))

    def test_geometry(self):
        self.assertEqual(self.r['701']['samples'],64160)
        self.assertEqual(self.r['702']['block_count'],201)
        self.assertEqual(self.r['702']['valid_last_samples'],160)
        self.assertTrue(self.r['702']['rejoined'])
        with self.assertRaises(ValueError):
            list(blocks(b'a'))

    def test_truncated(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)/'broken.wav'
            save_wav(w,bytes(320))
            w.write_bytes(w.read_bytes()[:-2])
            with self.assertRaises(ValueError):
                read_wav(w)

    def test_endpoint(self):
        self.assertIsNone(onset(bytes(640*3)))
        self.assertEqual(ending([0,0,0,350,0,400,0,0],2),160)
        self.assertIsNone(ending([0,0,350,0],2))
        self.assertEqual(self.r['703']['clean']['false_in_first_10'],0)
        self.assertEqual(self.r['703']['peak1200']['false_in_first_10'],10)

    def test_impairment(self):
        row=self.r['705']
        self.assertEqual(row['raw_bytes'],row['repaired_bytes'])
        self.assertFalse(row['repaired_matches_source'])
        self.assertEqual(len(row['missing']),1)
        self.assertEqual(row['duplicated'],1)

    def test_fields(self):
        for word,value in [('十七',17),('七十',70),('17',17),('70',70)]:
            self.assertEqual(field('请问'+word+'号场地'),value)
        self.assertIsNone(field('一百十七号场地'))
        self.assertIsNone(field('十七号还是七十号'))
        self.assertIsNone(field('十七号还是十九号'))
        self.assertIsNone(revised('七点改成'))
        self.assertIsNone(revised('七点还是八点'))
        self.assertEqual(revised('七点改成八点改成九点'),9)

    def test_hypothetical_gate(self):
        self.assertEqual(decision(True,80,True),'只读查询')
        self.assertEqual(decision(False,100,True),'等终稿')
        for case in [(True,79,True),(True,100,False)]:
            self.assertEqual(decision(*case),'复述')

    def test_queue(self):
        self.assertEqual(queue_gaps([0,20,80,100,120],0)['starvation_ms'],40)
        self.assertEqual(queue_gaps([0,20,80,100,120],40)['starvation_ms'],0)

    def test_stale_in_writer(self):
        p = Player()
        old = p.begin()
        p.offer(old,b'old')
        current=p.begin()
        p.offer(old,b'late')
        p.queue.append((old,b'previously accepted'))
        p.offer(current,b'now')
        p.tick()
        self.assertEqual(bytes(p.track),b'now')
        self.assertEqual((p.dropped,p.flushed),(2,1))

    def test_clock_and_echo(self):
        self.assertEqual(len(self.r['717']['wait_to_first_loud_write_ms']),3)
        self.assertFalse(self.r['717']['acoustic_measurement'])
        self.assertIsNotNone(self.r['718']['echo_trigger_ms'])
        self.assertIsNone(self.r['718']['aligned_ms'])
        self.assertIsNotNone(self.r['718']['off_by_one_ms'])
        self.assertIsNotNone(self.r['718']['overlap_after_subtraction_ms'])

    def test_noise_table(self):
        rows=self.r['719']['trials']
        self.assertEqual(len({(r['peak'],r['name']) for r in rows}),12)
        for row in rows:
            kind = 'date' if row['name'].startswith('date') else 'court'
            self.assertEqual(field(row['final'],kind),row['observed'])
            self.assertEqual(row['observed']==row['expected'],row['correct'])

    def test_unclear_correction(self):
        self.assertEqual(self.r['720']['noisy_last_reply'],'请再说一遍场地号码。')

    def test_interrupt_and_save(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'replay'
            r=run(out)
            self.assertTrue(r['720']['accepted'])
            self.assertEqual(r['720']['player']['stale_writes'],[])
            self.assertEqual(r['720']['unsafe_frames'],6)
            safe=read_wav(out/'protected.wav')
            self.assertEqual(safe,read_wav(BASE/'corrected.wav'))
            # Two earlier interruptions truncate at fixed times, replacing four
            # valid frames. Only the final pair can lengthen the whole file.
            bad = read_wav(out/'unguarded.wav')
            self.assertEqual(len(bad)-len(safe),2*640)
            self.assertNotEqual(bad[43*640:45*640],safe[43*640:45*640])
            with self.assertRaises(FileExistsError):
                run(out)


if __name__ == '__main__':
    unittest.main()
