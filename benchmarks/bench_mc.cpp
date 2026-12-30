#include "quant/asian.hpp"
#include "quant/barrier.hpp"
#include "quant/mc.hpp"
#include "quant/mc_barrier.hpp"
#include "quant/stats.hpp"

#include <benchmark/benchmark.h>
#include <cmath>
#include <cstdint>

#ifdef QUANT_HAS_OPENMP
#include <omp.h>
#endif

namespace {
using Params = quant::mc::McParams;
using quant::stats::Welford;

struct ThreadLimit {
#ifdef QUANT_HAS_OPENMP
    int prior = omp_get_max_threads();
    int dynamic = omp_get_dynamic();
    explicit ThreadLimit(int n) {
        omp_set_dynamic(0);
        omp_set_num_threads(n);
    }
    ~ThreadLimit() {
        omp_set_num_threads(prior);
        omp_set_dynamic(dynamic);
    }
#else
    explicit ThreadLimit(int) {}
#endif
};

void throughput(benchmark::State& state) {
    const int threads = static_cast<int>(state.range(0));
    const ThreadLimit scope(threads);
#ifdef QUANT_HAS_OPENMP
    int team = 0;
#pragma omp parallel
    {
#pragma omp single
        team = omp_get_num_threads();
    }
    if (team != threads) {
        state.SkipWithError("OpenMP team size differs from requested thread count");
        return;
    }
#endif
    Params p{100, 100, .02, 0, .2, 1, 1'000'000, 2024, true, true};
    for (auto _ : state) {
        auto res = quant::mc::price_european_call(p);
        benchmark::DoNotOptimize(res.estimate.value);
    }
    state.counters["pairs"] = static_cast<double>(p.num_paths);
    state.counters["pairs/s"] =
        benchmark::Counter(static_cast<double>(p.num_paths), benchmark::Counter::kIsIterationInvariantRate);
}

// A timed iteration prices one contract from 16 independent runs. Seeds are fixed
// across Google Benchmark iterations. Only runs within an iteration enter the error.
constexpr std::uint64_t pairs = 4096;
constexpr int runs = 16;

enum class Payoff { European, Asian, Barrier };

double price(Payoff contract, bool sobol, std::uint64_t seed, int steps) {
    if (contract == Payoff::Asian) {
        quant::asian::McParams asian{100, 100, .02, 0, .20, 1, pairs, seed, steps};
        asian.qmc = sobol ? quant::asian::Qmc::SobolScrambled : quant::asian::Qmc::None;
        return quant::asian::price_mc(asian).value;
    }
    const bool barrier = contract == Payoff::Barrier;
    Params p{100, 100, barrier ? .02 : .03, 0, barrier ? .25 : .20, 1, pairs, seed, true, !barrier};
    p.qmc = sobol ? Params::Qmc::SobolScrambled : Params::Qmc::None;
    p.num_steps = steps;
    if (barrier) {
        p.bridge = Params::Bridge::BrownianBridge;
        const quant::BarrierSpec spec{quant::BarrierType::DownOut, 80, 0};
        return quant::mc::price_barrier_option(p, p.strike, quant::OptionType::Call, spec).estimate.value;
    }
    return quant::mc::price_european_call(p).estimate.value;
}

void replicated(benchmark::State& state, Payoff contract, bool sobol) {
    const ThreadLimit scope(1);
    const int steps = contract == Payoff::Asian ? 64 : contract == Payoff::Barrier ? 32 : 1;
    Welford estimates;
    for (auto _ : state) {
        estimates = {};
        for (int run = 1; run <= runs; ++run) {
            double value = price(contract, sobol, static_cast<std::uint64_t>(run), steps);
            benchmark::DoNotOptimize(value);
            estimates.add(value);
        }
    }
    state.counters["price"] = estimates.mean;
    state.counters["std_error"] = std::sqrt(estimates.variance() / runs);
    state.counters["runs"] = runs;
    state.counters["pairs_per_run"] = pairs;
    state.counters["steps"] = steps;
}

BENCHMARK(throughput)
    ->Name("MC/Pairs")
    ->Arg(1)
#ifdef QUANT_HAS_OPENMP
    ->Arg(2)
    ->Arg(4)
    ->Arg(8)
#endif
    ->UseRealTime();
BENCHMARK_CAPTURE(replicated, European_PRNG, Payoff::European, false)
    ->Name("MC/European/PRNG")
    ->UseRealTime();
BENCHMARK_CAPTURE(replicated, European_Sobol, Payoff::European, true)
    ->Name("MC/European/Sobol")
    ->UseRealTime();
BENCHMARK_CAPTURE(replicated, Asian_PRNG, Payoff::Asian, false)->Name("MC/Asian/PRNG")->UseRealTime();
BENCHMARK_CAPTURE(replicated, Asian_Sobol, Payoff::Asian, true)->Name("MC/Asian/Sobol")->UseRealTime();
BENCHMARK_CAPTURE(replicated, Barrier_PRNG, Payoff::Barrier, false)->Name("MC/Barrier/PRNG")->UseRealTime();
BENCHMARK_CAPTURE(replicated, Barrier_Sobol, Payoff::Barrier, true)->Name("MC/Barrier/Sobol")->UseRealTime();
} // namespace

BENCHMARK_MAIN();
