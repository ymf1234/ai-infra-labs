"""Run with python3 -B -m unittest -v test_lab."""
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import stdev
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import lab


ROOT = Path(os.environ.get('DESK_RUN',lab.HERE)).resolve()


def get(name):
    return lab.read(ROOT/name)


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


class Desk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = get('results.json')
        cls.rows = get('data.json')
        cls.valid = [r for r in cls.rows if r['split'] == 'valid']
        cls.test = [r for r in cls.rows if r['split'] == 'test']
        cls.train = [r for r in cls.rows if r['split'] == 'train']
        cls.student = lab.load(ROOT/'student.json')
        cls.teacher = lab.load(ROOT/'teacher.json')

    def test_cli(self):
        def command(*args):
            text = subprocess.check_output([sys.executable,'-B',lab.HERE/'lab.py',
                                            *args,'--dir',str(ROOT)])
            return json.loads(text)
        self.assertEqual(list(self.results),list(map(str,range(661,681))))
        for n,r in self.results.items():
            self.assertEqual(command('show',n),r)
        self.assertTrue(command('check')['reproduced'])
        self.assertEqual(command('predict','未知输入')['route'],'人工')
        misses = command('mistakes')
        self.assertEqual([r['id'] for r in misses if r['routed']!='人工'],
                         self.results['680']['routing']['error_ids'])

    def test_data(self):
        self.assertEqual(self.rows, lab.dataset())
        self.assertEqual(len({r['id'] for r in self.rows}),600)
        self.assertEqual(len({tuple(lab.features(r['text'])) for r in self.rows}),600)
        groups = {}
        for r in self.rows:
            key = tuple(sorted(r['text'].split()[1:]))
            groups.setdefault(key,[]).append((r['id'][:-1],r['split'],r['y']))
        self.assertEqual(len(groups),300)
        self.assertTrue(all(len(g)==2 and len(set(g))==1 for g in groups.values()))
        for part in ['train','valid','test']:
            self.assertEqual([sum(r['split']==part and r['y']==i for r in self.rows)
                              for i in range(4)], self.results['662'][part])

    def test_reject_bad_input(self):
        for bad in ['', '上午 地铁 门票 改签', '上午 地铁 门票 改签 改签',
                    '地铁 门票 改签 加热 停车', '上午 周末 地铁 门票 改签',
                    '上午 地铁 门票 改签 寄存']:
            self.assertEqual(lab.route(self.student,bad),('人工',None))

    def test_boundary(self):
        for p, expected in [([.8,.1,.05,.05],'票务'),([.799,.101,.05,.05],'人工'),
                            ([0,0,0,1],'人工')]:
            with patch.object(lab,'predict',return_value=p):
                self.assertEqual(lab.route(None,'')[0],expected)
        self.assertIsNone(lab.audit(self.student,self.valid,2)['precision'])

    def test_wrong_order_or_length(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'bad.json'
            for key in ['labels','features','layers','format']:
                m = get('student.json')
                if key=='layers':
                    m[key][0][0].pop()
                else:
                    m[key] = m[key][::-1]
                lab.write(path,m)
                with self.assertRaises(ValueError):
                    lab.load(path)

    def test_valid(self):
        evidence = get('valid.json')
        self.assertEqual([r['id'] for r in evidence],[r['id'] for r in self.valid])
        for key, file_no in [('teacher','663'), ('hard','664'), ('distilled','670')]:
            pp = [r[key] for r in evidence]
            expected = self.results[file_no]['distilled' if key=='distilled' else 'valid']
            self.assertEqual(lab.score(self.valid,pp),expected)
        mistakes = [r for r in evidence if r['y']!=lab.choice(r['teacher'])]
        self.assertEqual(mistakes,get('mistakes.json'))
        self.assertEqual([r['id'] for r in mistakes],self.results['665']['ids'])
        self.assertEqual([r['id'] for r in mistakes if max(r['teacher']) >= .9],
                         [r['id'] for r in self.results['671']])
        self.assertEqual([r['id'] for r in evidence if lab.choice(r['hard'])!=lab.choice(r['distilled'])],
                         self.results['670']['changed_ids'])

    def test_cache_and_temperature(self):
        cache = get('cache.json')
        self.assertEqual(cache['key']['teacher'],fingerprint(get('teacher.json')))
        self.assertEqual(cache['key']['data'],fingerprint(self.train))
        self.assertEqual(cache['checksum'],fingerprint(cache['scores']))
        self.assertNotEqual(self.results['675']['new'],cache['key']['teacher'])
        self.assertTrue(self.results['675']['rejected'])
        self.assertTrue(self.results['674']['identical'])
        self.assertEqual((ROOT/'cache.json').stat().st_size,self.results['674']['cache_bytes'])
        z=cache['scores'][0]
        self.assertEqual(z,self.results['666']['logits'])
        for t,p in self.results['667'].items():
            for a,b in zip(lab.probs(z,int(t)),p):
                self.assertAlmostEqual(a,b,12)
        with self.assertRaises(ValueError):
            lab.probs(z,0)
        self.assertEqual(lab.probs([1002,1000]),lab.probs([2,0]))

    def test_losses(self):
        k = self.results['668']
        kl = sum(a*math.log(a/b) for a,b in zip(k['teacher'],k['student']))
        self.assertAlmostEqual(k['kl'],kl,5)
        record = self.results['669']
        for row in [record['single'],*record['batch_trace']]:
            a,t = record['alpha'],record['temperature']
            self.assertAlmostEqual(row['loss'],(1-a)*row['ce']+a*t*t*row['kl'],5)

    def test_replay(self):
        arms = self.results['673']
        ids = {r['id']:r['y'] for r in self.train}
        for key in ['hard_only','random','mixed']:
            rows = arms[key]['ids']
            self.assertEqual(len(rows),40)
            self.assertEqual(len(set(rows)),40)
            self.assertEqual([sum(ids[i]==j for i in rows) for j in range(4)],arms[key]['labels'])
        self.assertEqual(len(set(arms['mixed']['ids']) & set(arms['hard_only']['ids'])),20)

    def test_pairs(self):
        record = self.results['676']
        for j,pair in enumerate(self.results['672']):
            self.assertEqual(pair['seed'],record['seeds'][j])
            for k in ['hard','distilled']:
                self.assertEqual(sum(pair[k]),record[k][j])
        d = [b-a for a,b in zip(record['hard'],record['distilled'])]
        self.assertEqual(d,record['diffs'])
        self.assertAlmostEqual(sum(d)/len(d),record['mean_diff'])
        self.assertAlmostEqual(stdev(d),record['sample_sd_diff'])

    def test_export_parity(self):
        evidence = get('valid.json')
        for name,model,field in [('teacher',self.teacher,'teacher'),
                                 ('student',self.student,'distilled')]:
            ref = self.results['678'][name]
            self.assertEqual(ref['bytes'],(ROOT/f'{name}.json').stat().st_size)
            self.assertLess(ref['max_abs_prob_error'],1e-5)
            self.assertEqual(ref['changed'],0)
            for r in evidence:
                p=lab.predict(model,r['text'])
                self.assertAlmostEqual(sum(p),1)
                self.assertEqual(lab.choice(p),lab.choice(r[field]))
                self.assertLess(max(abs(a-b) for a,b in zip(p,r[field])),1e-5)

    def test_routing_and_gates(self):
        for v in self.results['677']:
            self.assertEqual(lab.audit(self.student,self.valid,v['threshold']),v)
        test = self.results['680']
        for name,model in [('teacher',self.teacher), ('student',self.student)]:
            p = [lab.predict(model,r['text']) for r in self.test]
            self.assertEqual(lab.score(self.test,p),test[name])
        self.assertEqual(lab.audit(self.student,self.test),test['routing'])
        gate = self.results['679']['student']
        self.assertEqual(lab.decide(test['routing'],gate),test['checks'])
        for field,val,flag in [('auto',59,'coverage'),('errors',6,'errors'),('lost_auto',1,'lost')]:
            self.assertFalse(lab.decide({**test['routing'],field:val},gate)[flag])
        for field,val,flag in [('p95_us',151,'latency'),('file_bytes',5121,'size')]:
            self.assertFalse(lab.decide(test['routing'],{**gate,field:val})[flag])

    def check_timings(self,results,samples):
        for k in ('teacher','student'):
            rec=results['679'][k]
            self.assertEqual(len(samples[k]),1000)
            self.assertEqual(rec['calls'],len(samples[k]))
            self.assertEqual(rec['warmup'],100)
            self.assertGreaterEqual(rec['peak_bytes'],rec['traced_bytes'])
            for f in (50,95):
                self.assertEqual(rec[f'p{f}_us'],lab.percentile(samples[k],f/100))

    def test_timing(self):
        self.check_timings(self.results,get('latency_ns.json'))

    @unittest.skipUnless(ROOT==lab.HERE,'second run covers the bundled results')
    def test_repeat(self):
        repeat=get('repeat.json')
        for filename,expected in repeat['sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT/filename).read_bytes()).hexdigest(),expected)
        self.assertEqual(repeat['680'],self.results['680'])
        self.check_timings(repeat,repeat['latency_ns'])


if __name__ == '__main__':
    unittest.main()
