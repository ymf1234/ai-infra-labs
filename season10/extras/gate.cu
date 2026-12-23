// AI Infra 181–200. Host-only mode tests the reference, not the CUDA kernel.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>
#ifndef TICKET_HOST_ONLY
#include <cuda_runtime.h>
#endif

using Money = long long;
constexpr int B = 128;
static_assert(B > 0 && (B & (B - 1)) == 0, "binary reduction requires power of two");
using Row = std::vector<Money>;

struct Result {
    Row receipts;
    Row partials;
};

Money expected(int n) {
    const Money r = n % 5;
    return 115LL * (n / 5) + r * 21 + r * (r - 1) / 2;
}

void verify(const Result &got, int n, int blocks) {
    if (got.receipts.size() != static_cast<size_t>(n) ||
        got.partials.size() != static_cast<size_t>(blocks)) {
        throw std::runtime_error("incorrect output shape");
    }
    Row partials(blocks, 0);
    for (int i = 0; i < n; ++i) {
        const Money want = 21 + i % 5;
        if (got.receipts[i] != want) {
            throw std::runtime_error("incorrect receipt at index " + std::to_string(i));
        }
        partials[(i/B) % blocks] += want;
    }
    if (got.partials != partials ||
        std::accumulate(partials.begin(), partials.end(), 0LL) != expected(n)) {
        throw std::runtime_error("incorrect block totals");
    }
}

Result cpu_schedule(const Row &price, const Row &fee, int blocks) {
    Result answer{Row(price.size(), -1), Row(blocks, 0)};
    for (int g = 0; g < blocks; ++g) {
        std::array<Money, B> scratch{};
        for (int t = 0; t < B; ++t) {
            for (size_t i = g*B+t; i < price.size(); i += blocks*B) {
                if (answer.receipts[i] != -1) {
                    throw std::runtime_error("duplicate CPU index");
                }
                answer.receipts[i] = price[i] + fee[i];
                scratch[t] += answer.receipts[i];
            }
        }
        for (int d = B/2; d > 0; d /= 2) {
            for (int t = 0; t < d; ++t) scratch[t] += scratch[t+d];
        }
        answer.partials[g] = scratch[0];
    }
    return answer;
}

#ifndef TICKET_HOST_ONLY
void check(cudaError_t status, const char *where) {
    if (status != cudaSuccess) {
        throw std::runtime_error(std::string(where) + " " + cudaGetErrorString(status));
    }
}
#define CHECK(expr) check((expr), #expr)

struct DeviceRow {
    Money *p = nullptr;
    explicit DeviceRow(size_t n) { CHECK(cudaMalloc(&p, n*sizeof(Money))); }
    DeviceRow(const DeviceRow&) = delete;
    DeviceRow &operator=(const DeviceRow&) = delete;
    ~DeviceRow() { if (p) cudaFree(p); }
};

__global__ void collect(const Money *price, const Money *fee, Money *out,
                        Money *partials, int n) {
    __shared__ Money scratch[B];
    const int t = threadIdx.x;
    Money local = 0;
    for (int i = blockIdx.x * B + t; i < n; i += B * gridDim.x) {
        const Money value = price[i] + fee[i];
        out[i] = value;
        local += value;
    }
    // Inactive lanes contribute zero. All block threads reach every barrier.
    scratch[t] = local;
    __syncthreads();
    for (int d = B/2; d > 0; d /= 2) {
        if (t < d) scratch[t] += scratch[t+d];
        __syncthreads();
    }
    if (t == 0) partials[blockIdx.x] = scratch[0];
}

Result gpu_run(const Row &price, const Row &fee, int blocks) {
    const int n = static_cast<int>(price.size());
    if (!n) return {};
    DeviceRow a(n), b(n), out(n), parts(blocks);
    Result got{Row(n), Row(blocks)};
    const size_t bytes = n*sizeof(Money);
    CHECK(cudaMemcpy(a.p, price.data(), bytes, cudaMemcpyHostToDevice));
    CHECK(cudaMemcpy(b.p, fee.data(), bytes, cudaMemcpyHostToDevice));
    CHECK(cudaMemset(out.p, 0xff, bytes));
    CHECK(cudaMemset(parts.p, 0xff, blocks*sizeof(Money)));
    collect<<<blocks, B>>>(a.p, b.p, out.p, parts.p, n);
    CHECK(cudaGetLastError());
    CHECK(cudaDeviceSynchronize());
    CHECK(cudaMemcpy(got.receipts.data(), out.p, bytes, cudaMemcpyDeviceToHost));
    CHECK(cudaMemcpy(got.partials.data(), parts.p, blocks*sizeof(Money), cudaMemcpyDeviceToHost));
    return got;
}
#endif

int main() {
    try {
#ifndef TICKET_HOST_ONLY
        int device = 0;
        cudaDeviceProp props{};
        CHECK(cudaGetDevice(&device));
        CHECK(cudaGetDeviceProperties(&props, device));
        std::cout << "CUDA " << props.name << '\n';
#else
        std::cout << "CPU schedule only. No CUDA test.\n";
#endif
        for (int n : {0, 1, 7, 127, 128, 129, 257, 1000, 65537}) {
            Row price(n), fee(n, 1);
            for (int i = 0; i < n; ++i) price[i] = 20 + i % 5;
            for (int cap : {1, 2, 32}) {
                const int blocks = std::min(cap, (n+B-1)/B);
                auto ref = cpu_schedule(price, fee, blocks);
                verify(ref, n, blocks);
#ifndef TICKET_HOST_ONLY
                verify(gpu_run(price, fee, blocks), n, blocks);
#endif
                if (n > 1) {
                    std::swap(ref.receipts[0], ref.receipts[1]);
                    bool caught = false;
                    try { verify(ref, n, blocks); }
                    catch (const std::runtime_error&) { caught = true; }
                    if (!caught) throw std::runtime_error("checker missed an injected swap");
                }
                std::cout << "n=" << n << " grid=" << blocks
                          << " total=" << expected(n) << " OK\n";
            }
        }
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
