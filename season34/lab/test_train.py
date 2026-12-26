"""Optional PyTorch checks, run separately from test_lab."""
import copy
import unittest

import lab

try:
    import torch
except ModuleNotFoundError:
    torch = None
else:
    import train


@unittest.skipIf(torch is None,'install PyTorch to test training')
class Training(unittest.TestCase):
    def test_seed_before_initialization(self):
        a=train.network(11,4)
        b=train.network(11,4)
        c=train.network(12,4)
        self.assertEqual(train.package(a),train.package(b))
        self.assertNotEqual(train.package(a),train.package(c))
        self.assertEqual(sum(p.numel() for p in a.parameters()),136)

    def test_kl_orientation(self):
        teacher=torch.tensor([[.8,.2],[.35,.65]],dtype=torch.float64)
        student=torch.tensor([[.5,.5],[.2,.8]],dtype=torch.float64)
        expected=(teacher*(teacher.log()-student.log())).sum()/2
        total,ce,kl=train.components(student.log()*train.TEMP,torch.tensor([0,1]),
                                     teacher.log()*train.TEMP)
        self.assertAlmostEqual(kl.item(),expected.item(),12)
        self.assertAlmostEqual(total.item(),.4*ce.item()+.6*4*kl.item(),12)

    def test_cache_invalidation(self):
        cache = lab.read(lab.HERE/'cache.json')
        key = cache['key']
        self.assertEqual(tuple(train.from_cache(cache,key).shape),(400,4))
        rows = [r for r in lab.read(lab.HERE/'data.json') if r['split']=='train']
        swapped = [rows[1], rows[0], *rows[2:]]
        for field,value in [('teacher','new'),('labels',key['labels'][::-1]),
                            ('features',key['features'][::-1]),('data',train.digest(swapped))]:
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    train.from_cache(cache,dict(key,**{field:value}))
        damaged = copy.deepcopy(cache)
        damaged['scores'][0][0]+=1
        with self.assertRaises(ValueError):
            train.from_cache(damaged,key)

    def test_online_and_cached(self):
        rows=lab.dataset()[:16]
        x,y=train.batch(rows)
        teacher=train.network(101,32).eval()
        initial=train.package(teacher)
        with torch.no_grad():
            scores=teacher(x)
        a,_,_=train.fit(train.network(11,4),(x,y),3,teacher)
        b,_,_=train.fit(train.network(11,4),(x,y),3,scores)
        self.assertEqual(train.package(a),train.package(b))
        self.assertEqual(initial,train.package(teacher))
        self.assertTrue(all(p.grad is None for p in teacher.parameters()))
        self.assertNotEqual(train.package(a),train.package(train.network(11,4)))


if __name__=='__main__':
    unittest.main()
