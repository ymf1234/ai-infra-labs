"""在 lab 目录运行 python3 -B -m unittest -v test_lab.py。"""
from pathlib import Path
from contextlib import closing
import importlib.util
import json
import math
import sqlite3
import statistics
import tempfile
import unittest

import lab

HERE = Path(__file__).resolve().parent
REC = json.loads((HERE / 'results.json').read_text(encoding='utf8'))
REPLAY = json.loads((HERE / 'repeat.json').read_text(encoding='utf8'))


class Basics(unittest.TestCase):
    def test_dataset(self):
        self.assertEqual(len(lab.DOCS), 12)
        self.assertEqual(len(lab.BASE), 12)
        self.assertEqual(REC['581']['announcements'], lab.DOCS)
        self.assertEqual(REC['581']['questions'], lab.QUESTIONS)
        self.assertEqual(REC['581']['group_sizes'], {'编号':3,'改写':3,'时间':3})
        for q in lab.QUESTIONS:
            self.assertTrue(q['allow'])
            self.assertTrue(all(lab.BASE[k]['branch']==q['branch'] for k in q['allow']))

    def test_scoring(self):
        rows=REC['582']
        self.assertEqual([lab.ranking(rows['ranked'], rows['allow'], i) for i in (1,2,3)], rows['metrics'])
        self.assertEqual(rows['metrics'][1]['hit'],1)
        self.assertEqual(rows['metrics'][1]['recall'],.5)
        self.assertEqual(rows['metrics'][2]['precision'],2/3)
        self.assertEqual(lab.ranking(['N02','N02'],rows['allow'],2)['recall'],.5)

    def test_normalization(self):
        for q in ['B 区 17 号柜','b017','Ｂ０１７','B17','b 17']:
            self.assertEqual(lab.cabinet(q),'B017')
        for q in ['B000','B1000','B-1','B1177','17号柜','B1 7','B017 B117','B017A']:
            self.assertIsNone(lab.cabinet(q))
        self.assertEqual(lab.cabinet("B117"),"B117")

    def test_fts(self):
        self.assertEqual(lab.bounds()['matches'],[2])
        docs=lab.weights()['scores']
        self.assertEqual(docs['关门'],[])
        self.assertEqual([k for k,s in docs['闭馆']],[1,2])
        self.assertAlmostEqual(docs['闭馆'][0][1],-math.log(3.5/2.5)*2.2/(1+1.2*(.25+.75*2/1.8)))
        self.assertAlmostEqual(docs['闭馆'][1][1],-math.log(3.5/2.5)*2.2/(1+1.2*(.25+.75*4/1.8)))

    def test_concepts(self):
        self.assertEqual(lab.concept('周末几时关门'),lab.concept('周六打烊'))
        self.assertEqual(lab.concept('周末闭馆'),[1,0,1]+[0]*9)
        self.assertEqual(lab.unit([0]*12),[0]*12)
        for d in lab.DOCS:
            self.assertAlmostEqual(math.hypot(*lab.unit(lab.concept(d['text']))),1.)

    def test_benchmark_math(self):
        for rec in (REC,REPLAY):
            a,b,c=[rec[str(n)] for n in range(588,591)]
            self.assertEqual(len(a['neighbors']),64)
            self.assertTrue(all(len(set(x))==5 for x in a['neighbors']))
            self.assertEqual(len(b['bucket_sizes']),16)
            self.assertEqual(sum(b['bucket_sizes']),1024)
            self.assertEqual([t['nprobe'] for t in c['trials']],[1,2,4,8,16])
            for t in c['trials']:
                self.assertEqual(t['hits']/320,t['recall'])
                self.assertEqual(len(t['ns']),30)
                self.assertEqual(statistics.median(t['ns'])/1000,t['median_us'])
                self.assertEqual(sorted(t['ns'])[28]/1000,t['p95_us'])
            self.assertEqual(c['trials'][-1]['hits'],320)

    def test_rank_fusion(self):
        self.assertEqual(lab.rrf(['N02','N02','N03']),{'N02':1/61,'N03':1/62})
        d=REC['592']['example']
        self.assertEqual(lab.rrf(d['lexical'],d['semantic']),d['scores'])
        self.assertEqual(list(d['scores']),['N02','N01','N06','N08'])
        self.assertEqual(list(lab.rrf(['N02','N01'],['N01','N02'])),['N01','N02'])

    def test_report(self):
        self.assertEqual(set(REC),set(str(n) for n in range(581,601)))
        self.assertEqual(REC['595']['summary']['改写']['lexical'],1)
        self.assertEqual(REC['596']['reencoded'],['N01','N02'])
        self.assertEqual(REC['596']['reused'],10)
        self.assertTrue(REC['596']['same_vector'])
        self.assertEqual(REC['600']['passed'],13)
        for k in (set(REC)-{'590'}):
            self.assertEqual(REC[k],REPLAY[k])


@unittest.skipUnless(importlib.util.find_spec('faiss') and importlib.util.find_spec('numpy'),
                     '需要安装 requirements.txt 才能复测实际索引')
class Live(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'run'
        self.record=lab.experiment(self.root)

    def test_end_to_end(self):
        self.assertEqual(self.record['600']['passed'],13)
        self.assertEqual(self.record['590']['trials'][-1]['recall'],1.)
        self.assertEqual(self.record['595']['summary'],REC['595']['summary'])
        self.assertEqual(self.record['597'],REC['597'])
        self.assertEqual(self.record['598'],REC['598'])
        self.assertEqual(self.record['599'],REC['599'])
        for k in (1,2,3):
            self.assertEqual(len(self.record['594']['trials'][k-1]['ranked']),k)
        with self.assertRaises(FileExistsError):lab.experiment(self.root)

    def test_rollback_tombstone(self):
        for v in ['v2','v3']:
            lab.publish_local(self.root,v,{'N03'})
            self.assertEqual(lab.active(self.root,'Ｂ０１７','东馆')['ranked'],[])
            self.assertEqual(lab.active(self.root,'B017','西馆')['ranked'],['N05'])
            self.assertEqual(lab.active(self.root,'B117','东馆')['ranked'],['N04'])
            self.assertNotIn('N03',lab.active(self.root,'位置','东馆')['ranked'])
            self.assertIn('21:00',lab.active(self.root,'周末几时关门','东馆')['notices'][0])
        with self.assertRaises(ValueError):lab.publish_local(self.root,'v1',{'N03'})
        with self.assertRaises(ValueError):lab.publish_local(self.root,'v2',set())

    def test_bad_copy_does_not_switch(self):
        pointer=self.root/'active.json'
        saved=pointer.read_bytes()
        target=self.root/'v2/ids.json'
        orig=target.read_bytes()
        target.write_text('{}')
        with self.assertRaises(ValueError):lab.publish_local(self.root,'v2',{'N03'})
        self.assertEqual(saved,pointer.read_bytes())
        target.write_bytes(orig)
        lab.publish_local(self.root,'v2',{'N03'})
        self.assertEqual(json.loads(pointer.read_text())['version'],'v2')

    def test_strict_branch_and_empty(self):
        for q in ['B000','B1000','B017 B117','🪁','', '17号柜']:
            self.assertFalse(lab.active(self.root,q,'东馆')['ranked'])
        with self.assertRaises(ValueError):lab.active(self.root,'B017','其他馆')
        for v, count in [('v1',12),('v2',12),('v3',11)]:
            with closing(sqlite3.connect(self.root/v/'index.db')) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM doc").fetchone()[0],count)
                self.assertEqual(sum(db.execute(f"SELECT count(*) FROM f{i}").fetchone()[0] for i in (0,1)),count)


if __name__=='__main__':unittest.main()
