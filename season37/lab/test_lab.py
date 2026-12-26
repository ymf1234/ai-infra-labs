"""python3 -B -m unittest -v"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import lab
from voice import read_wav

PACK = lab.load(lab.HERE/'v7.json')
SAMPLE = lab.load(lab.HERE/'results.json')
REPEAT = lab.load(lab.HERE/'repeat.json')


class TestDesk(unittest.TestCase):
    def test_standard_replay(self):
        fresh = lab.exercises()
        self.assertEqual(len(fresh),11)
        for n, row in fresh.items():
            self.assertEqual(SAMPLE[n], row, n)
            self.assertEqual(REPEAT[n], row, n)

    def test_show(self):
        self.assertEqual(sorted(map(int,SAMPLE)),list(range(721,741)))
        for n in SAMPLE:
            got=subprocess.check_output([sys.executable,'-B',lab.HERE/'lab.py','show',n],timeout=10)
            self.assertEqual(json.loads(got),SAMPLE[n])

    def test_grammar(self):
        self.assertEqual(lab.decide('请问 东馆周六几点打烊？'),'周末闭馆')
        self.assertEqual(lab.decide('工作日几点闭馆'),'工作日闭馆')
        for q in ('西馆周末几点关门','几点关门','十七号场地在哪里','周末几点开门','年卡'):
            self.assertEqual(lab.decide(q),'人工')
        self.assertEqual(lab.decide(lab.HOURS,'票务'),'人工')
        self.assertEqual(lab.decide(lab.HOURS+'顺便帮我预约场地'),'实时')

    def test_http(self):
        with lab.service(PACK) as port:
            self.assertEqual(lab.ask(port, lab.HOURS)['source'],'N01')
            self.assertEqual(lab.ask(port,'平日几点关门')['source'],'N06')
            self.assertEqual(lab.ask(port,'失物招领在哪里')['source'],'N07')
            self.assertEqual(lab.ask(port,lab.SECOND)['source'],'C70')
            for q in ['余位','还有空场吗','团体票报价并支付','请订场','退票','下单']:
                r=lab.ask(port,q)
                self.assertEqual((r['writes'],r['text']),(0,lab.WAIT))
                self.assertNotIn('quote',r)
            for data in ({},{'text':'', 'minute':0},{'text':2},{'text':'x'*4097}):
                with self.assertRaisesRegex(RuntimeError,'400'):
                    lab.exchange(port,'/ask',data)
            with self.assertRaisesRegex(RuntimeError,'404'):
                lab.exchange(port,'/book',{})

    def test_time(self):
        for n,ok in [(-1,False),(0,True),(59,True),(60,False),(True,False),(1.0,False)]:
            self.assertEqual(lab.valid(PACK,n),ok)
        self.assertEqual(lab.answer('团体票',PACK,60,counts=[5,5,0])['state'],'资料失效')

    def test_quotes(self):
        for counts,amount in (([9,0,1],270),([10,0,0],270),([5,5,0],195),([7,4,2],237)):
            r=lab.answer('团体票',PACK,40,counts=counts)
            self.assertEqual(r['quote'][-1],amount)
            self.assertEqual(r['writes'],0)
        for counts in (None,[],[0,0,0],[True,0,0],[0,2,-1],[10,1.0,0],[1,1,1000],[4,5],['五',0,0]):
            self.assertEqual(lab.answer('团体票',PACK,40,counts=counts)['state'],'核实人数')

    def test_conflict(self):
        for ids in (['N12'],['N01','N06','N12']):
            pack=dict(PACK,index={'周末闭馆':ids})
            self.assertEqual(lab.answer(lab.HOURS,pack,30)['state'],'出处不唯一')

    def test_bad_materials(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            for k in lab.load(lab.HERE/'manifest.json')['core']:
                shutil.copy(lab.HERE/k,folder/k)
            lab.verify(folder,'core')
            file=folder/'v7.json'
            file.write_bytes(file.read_bytes().replace('十点'.encode(),'九点'.encode()))
            with self.assertRaises(ValueError):
                lab.verify(folder,'core')
            file.unlink()
            with self.assertRaises(FileNotFoundError):
                lab.verify(folder,'core')

    def test_versions(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'old.json'
            shutil.copy(lab.HERE/'v7.json',dest)
            blob=(lab.HERE/'v8.json').read_bytes()
            for content,t in ((blob,49),(blob,120),(blob[:-1],55),(blob+b' ',55)):
                with self.assertRaises(ValueError):
                    lab.install(dest,content,t)
                self.assertEqual(lab.load(dest),PACK)
            lab.install(dest,blob,55)
            with self.assertRaises(ValueError):
                lab.install(dest,blob,55)
            self.assertEqual(lab.load(dest)['version'],8)

    def test_generation(self):
        def never(*_):
            self.fail('不应调用模型')
        for text,minute,room in [(lab.HOURS,30,767),('余位',30,800),(lab.HOURS,60,900)]:
            lab.answer(text,PACK,minute,room=room,generate=never)
        for end,expected in [('stop','模型核对通过'),('length','原文')]:
            row=lab.answer(lab.HOURS,PACK,30,generate=lambda q,d:(d,end))
            self.assertEqual(row['state'],expected)

    def test_isolate_sessions(self):
        t=lab.Turns()
        a,b=t.begin('A'),t.begin('B')
        self.assertTrue(t.accept(a,'N01',b'1'))
        new=t.begin('A')
        self.assertFalse(t.accept(a,'N01',b'2'))
        self.assertTrue(t.accept(b,'N07',b'3'))
        self.assertTrue(t.accept(new,'C70',b'4'))

    def test_neural_records(self):
        for run in [SAMPLE,REPEAT]:
            self.assertEqual(run['726']['files']['hours.wav']['final'],lab.HOURS)
            self.assertEqual(run['726']['files']['court70.wav']['final'],lab.SECOND)
            self.assertEqual(run['735']['voice']['exit'],35)
            self.assertEqual(run['735']['text']['source'],'N07')
            rows=run['727']
            self.assertEqual(len(rows['requests']),3)
            self.assertEqual([a['text'] for a in rows['answers']],[r['doc'] for r in rows['requests']])
            self.assertEqual([r['raw']==r['doc'] for r in rows['requests']],[False,True,True])
            self.assertTrue(all(run['740']['checks'].values()))
        self.assertTrue(SAMPLE['731']['isolated'])
        self.assertFalse(REPEAT['731']['isolated'])

    def test_demo_versions(self):
        with tempfile.TemporaryDirectory() as d:
            for ver,minute,expected,audio in [(7,30,'十点',2),(7,60,'人工核实',0),(8,60,'八点',0)]:
                out=Path(d)/f'v{ver} m{minute}'
                subprocess.check_output([sys.executable,'-B',lab.HERE/'desk.py',out,
                    '--version',str(ver),'--minute',str(minute)],timeout=10)
                report=lab.load(out/'report.json')
                self.assertEqual([q['input'] for q in report[:2]],[lab.HOURS,lab.SECOND])
                self.assertIn(expected,report[0]['answer']['text'])
                self.assertEqual(sum(r['audio'] is not None for r in report),audio)
                self.assertEqual(len(list(out.glob('*.wav'))),audio)

    def test_audio(self):
        data=[read_wav(lab.HERE/n) for n in ('hours-answer.wav','court70-answer.wav','switch.wav')]
        self.assertEqual([lab.sha(x) for x in data[:2]],[d['pcm_sha256'] for d in SAMPLE['729']['tts']])
        self.assertEqual(data[2],data[0][:12800]+data[1])
        self.assertEqual(len(data[2]),SAMPLE['729']['output_bytes'])


if __name__=='__main__':
    unittest.main()
