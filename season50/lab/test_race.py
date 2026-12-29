"""Negative controls use fresh folders and synthetic input only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import race as r
import lab


class Inputs(unittest.TestCase):
    def test_ticket(self):
        self.assertEqual(r.revise(r.EVENT,r.TICKET),dict(r.EVENT,time='20:00'))
        self.assertEqual(r.EVENT['time'],'19:30')

    def test_invalid_ticket(self):
        for name,value in [
            ('event','R2'),('role','跑友'),('approved',False),('approved',1),
            ('fields',['time','place']),('revision',3),('base',True),('base',0),
            ('at','19:31'),('old','19:29'),('new','19:60'),('new','24:00'),
            ('new','20:1'),('new','19:30'),('new','00:20')
        ]:
            with self.subTest(name=name,value=value),self.assertRaises(ValueError):
                r.revise(r.EVENT,dict(r.TICKET,**{name:value}))

    def test_repeated_request(self):
        with self.assertRaises(ValueError):
            r.revise(r.revise(r.EVENT,r.TICKET),r.TICKET,2)

    def test_public_sources(self):
        self.assertEqual(r.public_sources('S2'),['C1'])
        self.assertEqual(r.public_sources('S3'),[])

    def test_schedule(self):
        rows=r.order_tests()
        self.assertEqual(rows['旧版']['passed'],4)
        self.assertEqual(rows['补丁B'],{'passed':10,'failed':[]})

    def test_availability(self):
        for cap in range(16):
            row=r.queue(cap)
            self.assertEqual(row['run'],[k for k,m in (('查询',3),('排版',6),('剪辑',11)) if cap>=m])
            self.assertEqual(row['run']+row['wait'],['查询','排版','剪辑'])
            self.assertGreaterEqual(row['free'],0)
        for cap in (True,-1,1.5):
            with self.assertRaises(ValueError):
                r.queue(cap)

    def test_impact(self):
        self.assertEqual(set(r.impacted('time')),set(r.CHANNELS).union({'B','字幕'}))
        self.assertEqual(set(r.impacted('place')),{'C','字幕','短片','海报','语音'})
        with patch.dict(r.GRAPH,{'问答':['time','手机']}):
            self.assertEqual(len(r.impacted('time')),7)

    def test_assistant(self):
        self.assertEqual(len(r.model.CASES),16)
        for card in [r.EVENT,r.revise(r.EVENT,r.TICKET)]:
            for q,v in r.model.CASES:
                expected=card['time'] if v=='19:30' else v or '待现场确认'
                self.assertEqual(r.answer(card,q),expected)
            self.assertEqual(r.answer(card,'几时出发'),'待现场确认')

    def test_voice(self):
        self.assertTrue(r.judge_notice('20:00 星湾公园东门',2))
        self.assertFalse(r.judge_notice('19:30 20:00 星湾公园东门',2))
        self.assertFalse(r.judge_notice('20:00 东门',2))

    def test_phone_age_and_identity(self):
        c={'rev':1,'event':'R1','time':'19:30','at':30}
        for now in [29,30,149,150]:
            self.assertEqual(r.phone(c,now,True,1), '19:30' if now in (30,149) else r.WARNING)
        self.assertEqual(r.phone(c,30,False,1),r.WARNING)
        self.assertEqual(r.phone(c,30,True,2),r.WARNING)
        for cache in [{},dict(c,rev=True),dict(c,time='20:00'),dict(c,event='R2')]:
            self.assertEqual(r.phone(cache,30,True,1),r.WARNING)

    def test_missing_media(self):
        for func in (r.poster,r.select_clip):
            with self.assertRaises(ValueError):
                func(dict(r.EVENT,time='20:10'))
        with self.assertRaises(ValueError):
            r.poster(dict(r.EVENT,place='西门'))

    def test_captions_and_media(self):
        for k in ('1','2'):
            rec=r.FILMS[k]
            expected=r.subtitles(dict(r.EVENT,time=r.TARGET[int(k)]))
            self.assertEqual((r.ROOT/f'v{k}.vtt').read_text(encoding='utf8'),expected)
            self.assertEqual(r.sha(r.ROOT/f'v{k}.webm'),rec['sha256'])
            self.assertEqual(rec['frames'],288)
            self.assertEqual(rec['samples'],576000)
            self.assertEqual(len(rec['black']),0)
        self.assertEqual([s for s in 'ABC' if r.FILMS['1']['shot_sha256'][s]==r.FILMS['2']['shot_sha256'][s]],['A','C'])


class FullRun(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'replay'
        self.history=r.replay(self.root)
        self.good=self.root/'synced'

    def test_workflow(self):
        self.assertEqual(list(self.history),list(r.PHASES))
        self.assertEqual([s['passed'] for s in self.history.values()],[5,4,5,4,5])
        self.assertEqual(self.history['offline']['channels']['手机'],'待查')
        self.assertEqual(self.history['fault']['channels']['海报'],'海报错误')
        self.assertEqual(r.verify(self.root)['status'],'同步')
        self.assertNotIn('FRAMES_PLACEHOLDER',lab.board(self.root,self.history))

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            r.replay(self.root)
        self.assertEqual(r.verify(self.root)['passed'],5)

    def test_missing_each_file(self):
        for f in self.good.iterdir():
            saved=f.read_bytes()
            f.unlink()
            with self.subTest(f=f.name),self.assertRaises(ValueError):
                r.verify(self.root)
            f.write_bytes(saved)

    def test_old_content_fresh_label(self):
        for filename,channel in [('answers.json','问答'),('poster.html','海报'),('clip.webm','短片'),
                                 ('clip.vtt','短片'),('phone.json','手机'),('voice.txt','语音')]:
            p=self.good/filename
            saved=p.read_bytes()
            p.write_bytes((self.root/'base'/filename).read_bytes())
            actual=r.evidence(self.good,2)
            self.assertEqual(actual['passed'],4)
            self.assertNotEqual(actual['channels'][channel],'通过')
            with self.assertRaises(ValueError):
                r.verify(self.root)
            p.write_bytes(saved)

    def test_changed_label(self):
        f=self.good/'record.json'
        obj=r.load(f)
        obj['versions']['手机']=1
        r.write(f,obj)
        with self.assertRaises(ValueError):
            r.verify(self.root)

    def test_missing_notice(self):
        path=self.root/'offline'
        r.write(path/'phone.json',{'online':False,'visible':r.WARNING+' 19:30'})
        self.assertEqual(r.evidence(path,2,True)['status'],'拦截')

    def test_wrong_pointer(self):
        r.write(self.root/'current.json',{'stage':'rollback','path':'base','revision':1})
        with self.assertRaises(ValueError):
            r.verify(self.root)

    def test_mixed_inputs(self):
        (self.good/'phone.json').write_bytes(b'{')
        (self.good/'lake.png').write_bytes(b'')
        self.assertEqual(r.evidence(self.good,2)['passed'],3)
        with self.assertRaises(ValueError):
            r.verify(self.root)

    def test_source_gate(self):
        with patch.dict(r.ASSETS['indexes'],{'I3':['B1','C1']}):
            with self.assertRaises(ValueError):
                r.replay(self.root/'denied')
        self.assertFalse((self.root/'denied').exists())


if __name__=='__main__':
    unittest.main()
