"""python3 -B -m unittest -v"""
import unittest,tempfile,json,subprocess,sys,wave
from pathlib import Path
import numpy as np
from media import HERE,GRAPH,h,check,receipt,anchor_ms,subtitles,score,guard,TopologicalSorter,pos
from temporal import trial

read=lambda name:json.loads((HERE/name).read_bytes())

class TestFilm(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)

    def test_examples(self):
        for n in range(881,901):
            actual=subprocess.check_output([sys.executable,'-BI',HERE/'lab.py','show',str(n)])
            self.assertEqual(read('results.json')[str(n)],json.loads(actual))

    def test_decode(self):
        x=check(HERE/'run.webm',(HERE/'run.vtt').read_text(encoding='utf8'))
        self.assertEqual(x['sha256'],read('results.json')['900']['webm'])
        self.assertEqual(len(x['track']),288)
        self.assertEqual(x['black'],[])
        self.assertLessEqual(x['track_max_error'],2)

    def test_meter(self):
        self.assertEqual((pos(0),pos(95)),(80,880))
        self.assertTrue(all(pos(i+1)>=pos(i) for i in range(95)))

    def test_graph(self):
        order=list(TopologicalSorter(GRAPH).static_order())
        self.assertEqual(order[-3:],['mux','check','receipt'])

    def test_receipts(self):
        db=self.path/'db'
        self.assertEqual([receipt(db,'v2','abc') for _ in range(3)],[1,0,0])
        with self.assertRaises(ValueError):receipt(db,'v2','different')
        self.assertEqual(receipt(db,'v3','abc'),1)

    def test_failures(self):
        t=[500,4500,8500]
        for n,black,c in [(287,[],t),(288,[50],t),(288,[],[500,4543,8500])]:
            with self.assertRaises(ValueError):guard(n,black,t,t,c)
        with self.assertRaises(ValueError):anchor_ms(np.zeros(12*48000))

    def test_optional_pcm(self):
        # Synthetic monitor input, no synthesized speech.
        for frames in (24000,144001):
            for k in 'ABC':
                with wave.open(str(self.path/(k+'.wav')),'wb') as f:
                    f.setparams((1,2,48000,0,'NONE','NONE'))
                    f.writeframes((1000*np.sin(np.arange(frames)*2*np.pi*370/48000)).astype('<i2').tobytes())
            if frames>144000:
                with self.assertRaises(ValueError):score(self.path/'out.wav',self.path)
            else:
                score(self.path/'out.wav',self.path)
                with wave.open(str(self.path/'out.wav'),'rb') as f:
                    self.assertEqual(f.getnframes(),576000)

    def test_versions(self):
        for key,filename in [('pipeline','media.py'),('captions','run.vtt'),('event','event.json')]:
            self.assertEqual(read('manifest.json')[key],h(HERE/filename))
        x,y=[read(i+'.json') for i in ['before','manifest']]
        self.assertEqual(x['sound'],y['sound'])
        self.assertNotEqual(x['captions'],y['captions'])
        self.assertEqual([k for k in 'ABC' if x['shots'][k]!=y['shots'][k]],['B'])
        self.assertEqual([a[1] for a in y['trace'][:3]],['hit','draw','hit'])
        self.assertEqual(subtitles(read('event.json')),(HERE/'run.vtt').read_text(encoding='utf8'))

    def test_tiny_denoising(self):
        r=trial()
        self.assertLess(r['shared']['center_mse'],r['alone']['center_mse'])

if __name__=='__main__':unittest.main()
