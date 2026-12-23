"""AI Infra 201–220. Default: CPU semantics. Pass --gpu for real Triton kernels."""
import argparse
import math
import sys


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def validate(rows, lengths):
    if len(rows) != len(lengths):
        raise ValueError("one length per row required")
    n = len(rows[0]) if rows else 0
    if n > 1024 or any(len(x) != n for x in rows):
        raise ValueError("expected rectangular rows of at most 1024 entries")
    if any(type(k) is not int or k < 0 or k > n for k in lengths):
        raise ValueError("invalid prefix length")
    if any(not math.isfinite(v) or abs(v) > 10000 for row in rows for v in row):
        raise ValueError("this exercise requires bounded finite inputs")
    return n


def reference(rows, lengths):
    """Slice first. Do not share any block offsets with the implementation."""
    n = validate(rows, lengths)
    result = []
    for row, count in zip(rows, lengths):
        if count == 0:
            result.append([0.0]*n)
            continue
        prefix = row[:count]
        m = max(prefix)
        w = [math.exp(v-m) for v in prefix]
        z = math.fsum(w)
        result.append([v/z for v in w] + [0.0]*(n-count))
    return result


def block_cpu(rows, lengths):
    n = validate(rows, lengths)
    if n == 0:
        return [[] for _ in rows]
    block = max(32, 1 << (n-1).bit_length())
    result = []
    for row, count in zip(rows, lengths):
        x = [row[i] if i < count else -math.inf for i in range(block)]
        m = max(x) if count else 0.0
        w = [math.exp(v-m) for v in x]
        z = sum(w) if count else 1.0
        # Write all valid output columns, including zeros in padded positions.
        result.append([w[i]/z for i in range(n)])
    return result


if __name__ == "__main__" and "--gpu" in sys.argv:
    import torch
    import triton
    import triton.language as tl

    @triton.jit
    def add_kernel(A, B, Out, N, BLOCK: tl.constexpr):
        offsets = tl.program_id(0)*BLOCK + tl.arange(0, BLOCK)
        live = offsets < N
        a = tl.load(A+offsets, mask=live, other=0.0)
        b = tl.load(B+offsets, mask=live, other=0.0)
        tl.store(Out+offsets, a+b, mask=live)

    @triton.jit
    def prefix_kernel(X, Counts, Out, N, BLOCK: tl.constexpr):
        r = tl.program_id(axis=0)
        c = tl.arange(0, BLOCK)
        k = tl.load(Counts+r)
        # The host checked 0 <= k <= N. Rows are contiguous.
        offsets = r*N+c
        x = tl.load(X+offsets, mask=c < k, other=-float("inf"))
        m = tl.where(k > 0, tl.max(x, axis=0), 0.0)
        w = tl.exp(x-m)
        z = tl.where(k > 0, tl.sum(w, axis=0), 1.0)
        tl.store(Out+offsets, w/z, mask=c < N)

    def add_gpu(n):
        if not n:
            return []
        a = torch.arange(n, device="cuda", dtype=torch.float32) + 20.0
        b = torch.ones_like(a)
        out = torch.full_like(a, float("nan"))
        add_kernel[(triton.cdiv(n, 128),)](a, b, out, n, BLOCK=128)
        torch.cuda.synchronize()
        return out.cpu().tolist()

    def prefix_gpu(rows, lengths):
        n = validate(rows, lengths)
        if n == 0:
            return [[] for _ in rows]
        x = torch.tensor(rows, dtype=torch.float32, device="cuda").contiguous()
        counts = torch.tensor(lengths, dtype=torch.int32, device="cuda")
        out = torch.full_like(x, float("nan"))
        block = max(32, triton.next_power_of_2(n))
        prefix_kernel[(len(rows),)](
            x, counts, out, n, BLOCK=block, num_warps=1 if block <= 128 else 4
        )
        torch.cuda.synchronize()
        return out.cpu().tolist()


def check(result, expected, lengths):
    require(len(result) == len(expected), "row count")
    for i, (got, ref, k) in enumerate(zip(result, expected, lengths)):
        require(len(got) == len(ref), f"width row {i}")
        require(all(math.isfinite(x) and x >= 0 for x in got), f"invalid result row {i}")
        require(all(x == 0.0 for x in got[k:]), f"nonzero tail row {i}")
        require(abs(math.fsum(got)-int(k > 0)) <= 2e-5, f"sum row {i}")
        for j, (x, y) in enumerate(zip(got, ref)):
            require(math.isclose(x, y, rel_tol=2e-5, abs_tol=2e-6),
                    f"row {i}, col {j}, got {x}, expected {y}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpu", action="store_true", help="also test both Triton kernels")
    args = parser.parse_args()
    if args.gpu:
        require(torch.cuda.is_available(), "CUDA unavailable")
        print("GPU", torch.cuda.get_device_name(), "torch", torch.__version__,
              "Triton", triton.__version__)
    else:
        print("CPU reference and block simulation only. No GPU execution.")

    widths = [0, 1, 2, 5, 7, 10, 31, 32, 33, 127, 128, 129, 1024]
    count = 0
    for n in widths:
        expected = [21+i for i in range(n)]
        grouped = [20+i+1 for start in range(0, n, 128)
                   for i in range(start, start+128) if i < n]
        require(grouped == expected, "CPU add")
        if args.gpu:
            require(add_gpu(n) == expected, "GPU add")
        lengths = [n, min(2, n), 0, n//2, max(n-1, 0)]
        base = None
        for shift in [0, 100, 1000]:
            rows = [[float(j % 5+shift) if j < k else 2000.0
                     for j in range(n)] for k in lengths]
            ref = reference(rows, lengths)
            got = block_cpu(rows, lengths)
            check(got, ref, lengths)
            if base is None:
                base = ref
            check(got, base, lengths)
            if args.gpu:
                device_result = prefix_gpu(rows, lengths)
                check(device_result, ref, lengths)
                check(device_result, base, lengths)
            count += 1

    bad_cases = [([[1]], [2]), ([[1]], [-1]), ([[1]], [1.0]),
                 ([[1], [2, 3]], [1, 1]), ([[math.inf]], [1]), ([[0]], [])]
    for x, k in bad_cases:
        try:
            validate(x, k)
        except ValueError:
            continue
        raise AssertionError("invalid case accepted")
    print("OK", len(widths), "add sizes,", count, "normalization cases,",
          len(bad_cases), "host rejection tests")


if __name__ == "__main__":
    main()
