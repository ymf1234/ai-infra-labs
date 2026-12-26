import unittest,json
from lab import *
from split_task import combine

def read(name):return json.loads((ROOT/name).read_text())

class Checks(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(price(9,0,1),('S',9,270,0,270))
        self.assertEqual(price(10,0,0),('G',10,300,30,270))
        self.assertEqual(price(5,5,0),('G',10,225,30,195))
        self.assertEqual(price(0,0,3),('S',0,0,0,0))
        self.assertEqual(price(7,4,2),('G',11,270,33,237))
        for x in [-1,False,2.1,'3']:
            with self.assertRaises(ValueError):price(1,x,0)
    def test_independent(self):
        for a in range(16):
            for s in range(16):
                for f in range(4):
                    # 按每张票逐项累加作第二份对照。
                    tickets=[30]*a+[15]*s
                    paid=len(tickets)
                    total=sum(v-3 if paid>=10 else v for v in tickets)
                    actual=price(a,s,f)
                    self.assertEqual(actual[-1],total)
                    self.assertEqual(verify(('',a,s,f,''),','.join(map(str,actual))),'通过')
    def test_parser(self):
        for fail in ['270元','S,09,270,0,270','G,10,300,30,270,','S,九,270,0,270','S,9,270,-3,273']:
            self.assertIsNone(parse(fail))
        self.assertEqual(verify(CASES[6],'G,9,270,0,270'),'票种')
        self.assertEqual(verify(CASES[6],'S,9,270,0,270','length'),'截断')
    def test_roundtrip(self):
        r=replay(read('raw.json'),read('split.json'))
        self.assertEqual(json.loads(json.dumps(r)),read('results.json'))
        self.assertEqual(set(r),set(range(641,661)))
    def test_split(self):
        split=read('split.json')
        for q in CASES:
            for row in (x for x in split if x['q']==q[0]):
                self.assertEqual(row['answer'],combine(q,row['kind_raw'].strip()))
        self.assertEqual(len(split),48)
    def test_vote(self):
        rows=[dict(answer=x,finish='stop') for x in ('S,9,270,0,270','G,9,270,0,270','G,9,270,0,270')]
        self.assertEqual(vote(rows[:2]),0)
        self.assertEqual(vote(rows),1)
        self.assertIsNone(vote([dict(answer='invalid',finish='stop')]))
    def test_deadline(self):
        rows=[dict(answer=x,finish='stop',ms=t) for x,t in [('G,9,270,0,270',250),('S,9,270,0,270',300)]]
        self.assertEqual(deadline(CASES[6],rows,550)['state'],'通过')
        self.assertEqual(deadline(CASES[6],rows,549)['state'],'转人工')
    def test_raw_integrity(self):
        raw=read('raw.json')
        self.assertEqual(len(raw['rows']),48)
        self.assertTrue(all(r['input_n']>0 and r['output_n']>0 and r['ms']>0 for r in raw['rows']))
        self.assertEqual(len(raw['batch']),4)
        self.assertEqual(len(raw['temperatures']),2)
if __name__=='__main__':unittest.main()
