"""Synthetic fixtures only. No CUDA hardware is queried."""
import unittest
from compare_cuda import compare, WEIGHTS


def fixture(n,t):
    return dict(world=n, checkpoint_sha256=WEIGHTS, global_batch=8, valid_labels=60,
                fp32_checked=True,config={'bf16':False,'group':'blocks'}, torch='demo',
                cuda='demo',nccl='demo',gradient_update_error=[1e-6,1e-6],
                ranks=[dict(rank=i, local_valid=60//n, seconds=[t]*20, gpu='fixture',
                            allocated_reserved=[100,120]) for i in range(n)],
                median_max_seconds=t,effective_labels_per_second=60/t)


class CudaReport(unittest.TestCase):
    def test_scale(self):
        self.assertEqual(compare(fixture(2,10),fixture(4,8))['efficiency'],0.625)

    def test_changed_config(self):
        candidate=fixture(4,8)
        candidate['config']['group']='split'
        with self.assertRaisesRegex(ValueError,'settings'):
            compare(fixture(2,10),candidate)

    def test_no_bf16(self):
        candidate=fixture(4,8)
        candidate['fp32_checked']=False
        with self.assertRaisesRegex(ValueError,'FP32'):
            compare(fixture(2,10),candidate)

    def test_changed_step(self):
        candidate=fixture(4,8)
        candidate['ranks'][0]['seconds']=[10]*20
        with self.assertRaisesRegex(ValueError,'timing'):
            compare(fixture(2,10),candidate)
