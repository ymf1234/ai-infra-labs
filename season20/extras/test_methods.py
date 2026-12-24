from fractions import Fraction as Q
from itertools import product,permutations
from unittest import TestCase
from methods import compensate,dot,exhaustive,gram,loss,quantize,scaled,search,solve


class MethodTests(TestCase):
    def test_two_columns(self):
        w = [Q(3,8)]*2
        x = [(2,1),(2,0)]
        self.assertEqual(gram(x),[[8,2],[2,1]])
        qa,path = compensate(w,x)
        qb,_ = compensate(w,x,[1,0])
        self.assertEqual(path[1][1],Q(9,8))
        self.assertEqual((qa,qb),((0,1),(0,0)))
        self.assertEqual((loss(w,qa,x),loss(w,qb,x)),(Q(37,64),Q(117,64)))
        self.assertEqual(exhaustive(w,x)[0],Q(37,64))
        self.assertEqual(compensate(w,x,damp=7)[1][1][1],Q(15,32))

    def test_conditional_optimum(self):
        # At every prefix, the free coordinates have zero gradient.
        x = [(2,1,0),(2,0,1),(1,0,3)]
        for raw in product([-3,1,3],repeat=3):
            w = [Q(z,8) for z in raw]
            for order in permutations(range(3)):
                for damp in (0,Q(1,8)):
                    q,path = compensate(w,x,list(order),damp=damp)
                    self.assertTrue(all(quantize(v)==v for v in q))
                    h = gram(x,damp)
                    for k,(_,_,state) in enumerate(path):
                        for j in order[k+1:]:
                            self.assertEqual(dot(h[j],[u-v for u,v in zip(w,state)]),0)

    def test_singular_and_invalid(self):
        with self.assertRaises(ValueError):
            solve([[0]],[1])
        with self.assertRaises(ValueError):
            compensate([1,1],[(1,0)])
        self.assertEqual(compensate([1,1],[(1,0)],damp=1)[0],(1,1))
        with self.assertRaises(ValueError):
            compensate([1,1],[(1,1)],[0,0])
        with self.assertRaises(ValueError):
            quantize(1,0)

    def test_activation_sweep(self):
        w = [1,14]
        cal = [(16,1),(16,-1)]
        self.assertEqual(scaled(w,3),(Q(4,3),14))
        self.assertEqual(scaled(w,15),(1,15))
        result = search(w,cal,[1,3,15],[15,Q(29,2),14])
        self.assertEqual(result,(15,Q(29,2),Q(481,900)))
        q = scaled(w,*result[:2])
        self.assertEqual(abs(dot(q,(1,20))-dot(w,(1,20))),Q(299,30))
