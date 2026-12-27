"""可选 CPU 张量测试。仅安装标准库时跳过。"""
import unittest
try:
    import torch
except ImportError:
    torch=None

from target import CASES, SIZES, Layer, check


@unittest.skipIf(torch is None, "附加的 CPU 张量检查需要 PyTorch 与 NumPy")
class Tensors(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)

    def test_sweep(self):
        for n in SIZES:
            model=Layer(torch,n,False)
            with torch.inference_mode():
                for case in CASES:
                    a=model.request(case)
                    self.assertEqual(a,model.request(case))
                    self.assertNotIn("host_us",a)

    def test_failures(self):
        ref=torch.tensor([1.,2.,3.],dtype=torch.float64)
        for values in [[1.,2.],[2.,1.,3.],[1.,2.,float("inf")],[1.,float("nan"),3.]]:
            with self.assertRaises(ValueError):
                check(torch,torch.tensor(values),ref)
        with self.assertRaises(ValueError):
            check(torch,ref,ref)

    def test_stale_input(self):
        model=Layer(torch,11,False)
        model.request("base")
        model.x[1]+=1
        with self.assertRaisesRegex(ValueError,"超差位置 1"):
            model.request("reuse")


if __name__=="__main__":
    unittest.main()
