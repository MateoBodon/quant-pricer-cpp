#include "../src/mc_inputs.hpp"
#include <gtest/gtest.h>

#include "quant/mc.hpp"

#ifdef QUANT_HAS_OPENMP
#include <omp.h>
#endif

namespace {

quant::mc::McParams make_params() {
    quant::mc::McParams p{};
    p.spot = 100.0;
    p.strike = 100.0;
    p.rate = 0.02;
    p.dividend = 0.01;
    p.vol = 0.25;
    p.time = 1.0;
    p.num_paths = 20000;
    p.seed = 42;
    p.antithetic = true;
    p.control_variate = true;
    p.num_steps = 64;
    p.rng = quant::rng::Mode::Counter;
    return p;
}

quant::mc::McResult run_with_threads(const quant::mc::McParams& base, int threads) {
#ifdef QUANT_HAS_OPENMP
    int previous = omp_get_max_threads();
    omp_set_num_threads(threads);
#endif
    auto params = base;
    auto result = quant::mc::price_european_call(params);
#ifdef QUANT_HAS_OPENMP
    omp_set_num_threads(previous);
#endif
    return result;
}

} // namespace

TEST(RngDeterminism, PcgWorkerSeeds) {
    using quant::mc::detail::worker_seed;
    auto p = make_params();
    p.rng = quant::rng::Mode::Mt19937; // legacy name for PCG64
    for (const auto stride : {0x9E3779B97F4A7C15ULL, 0x517cc1b727220a95ULL}) {
        p.seed = 17;
        EXPECT_EQ(worker_seed(p, stride, 0, 1), 17u);
        EXPECT_EQ(worker_seed(p, stride, 0, 2), 17u + stride);
        EXPECT_EQ(worker_seed(p, stride, 1, 2), 17u + 2 * stride);
        p.seed = 0;
        EXPECT_EQ(worker_seed(p, stride, 0, 1), stride);
        EXPECT_EQ(worker_seed(p, stride, 0, 2), stride);
        EXPECT_EQ(worker_seed(p, stride, 1, 2), 2 * stride);
    }
}

TEST(RngDeterminism, CounterRngThreadInvariant) {
    const auto params = make_params();
#ifdef QUANT_HAS_OPENMP
    const auto r1 = run_with_threads(params, 1);
    const auto r4 = run_with_threads(params, 4);
    const auto r8 = run_with_threads(params, 8);
    const double tol = 1e-12;
    EXPECT_NEAR(r1.estimate.value, r4.estimate.value, tol);
    EXPECT_NEAR(r1.estimate.std_error, r4.estimate.std_error, tol);
    EXPECT_NEAR(r1.estimate.value, r8.estimate.value, tol);
    EXPECT_NEAR(r1.estimate.std_error, r8.estimate.std_error, tol);
#else
    GTEST_SKIP() << "OpenMP not enabled; single-thread check only";
#endif
}
