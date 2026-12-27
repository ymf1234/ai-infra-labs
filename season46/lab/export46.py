"""Run with --host-only on PyTorch 2.2.2, or use ExecuTorch 1.0 on a supported host."""
import argparse
from pathlib import Path
import torch
from assistant46 import WORDS, KEYS, WEIGHTS, CASES, encode, choose, score, EVENT
def main():
    args=argparse.ArgumentParser()
    args.add_argument("--host-only",action="store_true")
    args.add_argument("--portable",action="store_true")
    args.add_argument("--out",type=Path,default=Path("lake.pte"))
    opt=args.parse_args()
    torch.set_num_threads(1)
    model=torch.nn.Linear(len(WORDS),len(KEYS),bias=False).eval()
    model.weight.requires_grad_(False)
    model.weight.copy_(torch.tensor(WEIGHTS,dtype=torch.float32))
    inputs=(torch.zeros((1,12),dtype=torch.float32),)
    def verify(fn):
        for q,expect in CASES:
            x=torch.tensor([encode(q)],dtype=torch.float32)
            y=fn(x)
            assert y.dtype==torch.float32 and tuple(y.shape)==(1,4)
            torch.testing.assert_close(y,torch.tensor([score(encode(q),WEIGHTS)],dtype=torch.float32))
            field=choose(y[0].tolist())
            assert (EVENT[field] if field else None)==expect, q
    verify(model)
    if opt.host_only:
        verify(torch.jit.trace(model,inputs))
        print(torch.__version__, "eager + traced CPU:",len(CASES),"passed each")
        return
    exported=torch.export.export(model,inputs)
    verify(exported.module())
    print(torch.__version__, "eager + exported CPU:",len(CASES),"passed each")
    from executorch.exir import to_edge_transform_and_lower
    from executorch.backends.xnnpack.partition.xnnpack_partitioner import XnnpackPartitioner
    from executorch.runtime import Runtime
    edge=to_edge_transform_and_lower(exported,partitioner=[] if opt.portable else [XnnpackPartitioner()])
    print(edge.exported_program().graph)
    program=edge.to_executorch()
    opt.out.write_bytes(program.buffer)
    runtime=Runtime.get().load_program(str(opt.out))
    method=runtime.load_method("forward")
    verify(lambda x:method.execute([x])[0])
    print("ExecuTorch host:", len(CASES),"passed",opt.out)
if __name__=="__main__":
    main()
