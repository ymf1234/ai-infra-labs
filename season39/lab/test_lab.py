"""python3 -B -m unittest -v 。无联网、无模型、无显卡。"""
import copy
import hashlib
import tempfile
import time
from pathlib import Path
import unittest
from unittest.mock import patch
import lab
import parcel
import snapshot
import target

class TestCourse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=lab.load('cpu-sample.json')
        cls.a=cls.d['q8_0']
        cls.b=cls.d['q4_k_m']

    def test_records(self):
        self.assertEqual(lab.records(),lab.load('results.json'))
        self.assertEqual(set(lab.records()),set(map(str,range(761,781))))

    def test_official(self):
        r=lab.records()['772']
        self.assertEqual(r['long_as_percent_of_short'],29.52)
        self.assertIsNone(r['published']['observed_iteration_batch'])
        self.assertEqual(r['published']['request_counts'],{'1024/1024':3000,'8192/1024':1500})

    def test_header(self):
        t=lab.load('header.json')
        self.assertEqual(t['body']+t['header'],snapshot.SNAP['files']['model.safetensors']['size'])
        self.assertEqual(t['count'],290)
        a,b=t['k']['data_offsets']
        self.assertEqual(b-a,128*896*2)

    def test_file_tampering(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/'a'
            f.write_bytes(b'0317')
            spec=dict(size=4,sha256=hashlib.sha256(b'0317').hexdigest())
            self.assertEqual(snapshot.check_file(f,spec),spec['sha256'])
            f.write_bytes(b'0319')
            with self.assertRaises(ValueError):
                snapshot.check_file(f,spec)
            f.write_bytes(b'x')
            with self.assertRaises(ValueError):
                snapshot.check_file(f,spec)
            with self.assertRaises(ValueError):
                snapshot.check(Path(folder))
            with self.assertRaises(ValueError):
                snapshot.probe(f)

    def test_pairs(self):
        for r,s,t in zip(self.a['rows'],self.b['rows'],parcel.tasks(),strict=True):
            self.assertEqual((r['id'],r['expected']),(t['id'],t['expected']))
            self.assertEqual((s['id'],s['expected']),(t['id'],t['expected']))
            self.assertEqual(r['input'],s['input'])
            self.assertEqual(len(r['input']),77 if t['id'][0]=='S' else 211)
            self.assertEqual(lab.stop(r['output']),151645)
        self.assertEqual(lab.align(self.a['rows'][4],self.b['rows'][4])['raw'],dict(position=1,a=23,b=15))

    def test_length(self):
        self.assertEqual([lab.admit(n) for n in [0,495,496,497]],[False,True,True,False])

    def test_alignment(self):
        r=self.a['rows'][0]
        s=dict(r,output=r['output'][:-1])
        d=lab.align(r,s)
        self.assertEqual(d['raw'],dict(position=7,a=151645,b=None))
        self.assertIsNone(d['without_terminal'])
        with self.assertRaises(ValueError):
            lab.align(r,dict(s,input=[]))

    def test_score(self):
        for t,counts in [(1500,[3,5]),(1800,[5,5]),(2200,[7,5])]:
            results=[lab.summary(x['rows'],x['window_ms'],t) for x in (self.a,self.b)]
            self.assertEqual([len(x['timely']) for x in results],counts)
            self.assertEqual(results[1]['wrong_order'],['S3'])
            self.assertEqual(results[0]['failures'],{'S1':'other_mismatch'})

    def test_no_silent_success(self):
        self.assertEqual(lab.grade(dict(text='0317',expected='0317',finish='length')),'incomplete')
        self.assertEqual(lab.grade(dict(text='0317',expected='0317',prompt_tokens=None,expected_tokens=77)),
                         'input_unverified')
        with self.assertRaises(ValueError):
            lab.summary(self.a['rows']*2,10)
        with self.assertRaises(ValueError):
            lab.summary(self.a['rows'],0)
        with self.assertRaises(ValueError):
            lab.summary(self.a['rows'],1,float('nan'))

    def test_cancellation(self):
        for r in (self.a,self.b):
            self.assertTrue(r['complete']['done'] and r['idle_after_cut'])
            self.assertFalse(r['cut']['done'])
            self.assertEqual(r['cut']['text'],'甲')
            self.assertEqual(r['again']['output'],r['cold']['output'])

    def test_stream(self):
        lines=[b'data: {"choices":[{"text":""}]}',b'data: {"choices":[{"text":"0"}]}',
               b'data: {"choices":[{"text":"3","finish_reason":"stop"}]}',b'data: [DONE]']
        self.assertEqual(parcel.read_stream(lines,time.monotonic())['text'],'03')
        self.assertFalse(parcel.read_stream(lines,time.monotonic(),1)['done'])
        with self.assertRaises(RuntimeError):
            parcel.read_stream(lines[:-1],time.monotonic())

    def test_restore(self):
        for r,size in zip(lab.load('recovery.json'),[24,12],strict=True):
            self.assertEqual(int(r['context']*12288/2**20),size)
            self.assertEqual(float(r['cpu_kv'][0].split()[1]),size)
            self.assertEqual([x['text'] for x in r['rows']],['甲单0317','8005'])

    def test_missing_metrics(self):
        self.assertIsNone(lab.blocks([]))
        self.assertIsNone(lab.blocks({'unavailable':'missing'}))
        self.assertEqual(lab.blocks([{},dict(kvCacheStats=dict(usedNumBlocks=0))]),0)
        self.assertEqual(lab.blocks([dict(kvCacheStats=dict(usedNumBlocks=i)) for i in [3,5,0]]),5)

    def test_target_replay(self):
        demo=dict(revision='fixture',environment={'test':True},dataset='test only',
                  mode='http-hf',report=dict(clients=1,group='all',
                       rounds=[dict(window_ms=10000,rows=self.a['rows']) for _ in range(3)]))
        b=copy.deepcopy(demo)
        b['mode']='http-trt'
        self.assertEqual(len(lab.target_compare(demo,b,1500)['reports']),3)
        b['report']['clients']=4
        with self.assertRaises(ValueError):
            lab.target_compare(demo,b,1500)
        b['report']['clients']=1
        b['report']['rounds'][0]['rows'].pop()
        with self.assertRaises(ValueError):
            lab.target_compare(demo,b,1500)

    def test_client_contract(self):
        t=dict(next(parcel.tasks()),input=[1,2])
        response=dict(choices=[dict(text='0317',finish_reason='stop')],
                      usage=dict(prompt_tokens=2,completion_tokens=4))
        with patch.object(target,'api',return_value=response) as api:
            self.assertEqual(lab.grade(target.call('test',t)),'exact')
            self.assertEqual(api.call_args.args[2]['max_tokens'],16)
        with patch.object(target,'api',side_effect=TimeoutError('timeout')):
            self.assertEqual(lab.grade(target.call('test',t)),'error')
        cmd=target.command('trt')
        self.assertEqual(cmd[cmd.index('--host')+1],'127.0.0.1')
        self.assertEqual(cmd[cmd.index('--max_seq_len')+1],'512')

if __name__=='__main__':
    unittest.main()
