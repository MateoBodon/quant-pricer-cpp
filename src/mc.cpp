#include "quant/mc.hpp"
#include "mc_inputs.hpp"

#include "quant/math.hpp"
#include "quant/qmc/brownian_bridge.hpp"
#include "quant/qmc/sobol.hpp"
#include "quant/stats.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <memory>
#include <numbers>
#include <random>
#include <stdexcept>
#include <vector>

#include <pcg_random.hpp>

#ifdef QUANT_HAS_OPENMP
#include <omp.h>
#endif

namespace quant::mc {

namespace {

// Integrate every covered interval. At a knot, start with the value to its right.
// Continue the last value beyond the last end date, as PiecewiseConstant::value does.
double integrate(const std::optional<PiecewiseConstant>& term, double flat, double a, double b,
                 bool squared = false) {
    const auto f = [squared](double value) { return squared ? value * value : value; };
    if (!term)
        return f(flat) * (b - a);
    const auto& times = term->times;
    auto i = static_cast<std::size_t>(std::upper_bound(times.begin(), times.end(), a) - times.begin());
    double total = 0;
    while (i + 1 < times.size() && times[i] < b) {
        total += f(term->values[i]) * (times[i] - a);
        a = times[i++];
    }
    return total + f(term->values[std::min(i, times.size() - 1)]) * (b - a);
}

struct GreekAccumulators {
    quant::stats::Welford delta;
    quant::stats::Welford vega;
    quant::stats::Welford gamma_lrm;
    quant::stats::Welford gamma_mixed;
    quant::stats::Welford theta;

    void merge(const GreekAccumulators& other) {
        delta.merge(other.delta);
        vega.merge(other.vega);
        gamma_lrm.merge(other.gamma_lrm);
        gamma_mixed.merge(other.gamma_mixed);
        theta.merge(other.theta);
    }
};

// Work in present values and compare log moneyness. Near the strike even
// positive variance can round every terminal price to the strike.
struct DiscountedCall {
    double stock;
    double strike;
    double log_forward;

    bool exercised(double growth) const { return log_forward + growth > 0; }

    double payoff(double growth) const {
        const double x = log_forward + growth;
        if (x <= 0)
            return 0;
        return x < .5 ? strike * std::expm1(x) : stock * std::exp(growth) - strike;
    }

    double controlled(double growth) const {
        // With a unit stock control the random terms cancel on exercise.
        if (exercised(growth))
            return std::abs(log_forward) < .5 ? strike * std::expm1(log_forward) : stock - strike;
        return -stock * std::expm1(growth);
    }
};

DiscountedCall discount_call(const McParams& p, double rate, double yield) {
    const double stock = p.spot * std::exp(-yield);
    const double strike = p.strike * std::exp(-rate);
    if (!std::isfinite(stock) || !std::isfinite(strike) || !std::isfinite(rate) || !std::isfinite(yield))
        throw std::overflow_error("Discounted stock or strike exceeds floating-point range");
    const double log_ratio = p.strike == 0 ? std::numeric_limits<double>::infinity()
                             : std::abs(p.spot - p.strike) < 0.5 * p.strike
                                 ? std::log1p((p.spot - p.strike) / p.strike)
                                 : std::log(p.spot) - std::log(p.strike);
    return {stock, strike, log_ratio + (rate - yield)};
}

struct GreeksContext {
    DiscountedCall call;
    double spot;
    double rate;
    double dividend;
    double vol;
    bool antithetic;
    double drift;
    double sqrt_time;
    double vol_sqrt_time;
    double inv_gamma_denom;
    double score_coeff;
    quant::rng::Mode rng_mode;
};

struct WorkerContext {
    const McParams& params;
    DiscountedCall call;
    double drift;
    int steps;
    bool use_qmc;
    bool use_bridge;
    const qmc::SobolSequence* sobol;
    std::vector<double> weights;
};

quant::stats::Welford simulate_range(std::uint64_t begin, std::uint64_t end, std::uint64_t seed_offset,
                                     const WorkerContext& ctx) {
    quant::stats::Welford acc;
    if (begin >= end) {
        return acc;
    }

    std::vector<double> normals(ctx.steps);
    std::vector<double> increments(ctx.use_bridge ? ctx.steps : 0);
    std::vector<double> uniforms(ctx.use_qmc ? ctx.steps : 0);

    std::unique_ptr<qmc::BrownianBridge> bridge;
    if (ctx.use_bridge && ctx.steps > 1) {
        bridge = std::make_unique<qmc::BrownianBridge>(ctx.steps, ctx.params.time);
    }

    pcg64 rng(seed_offset);
    std::normal_distribution<double> normal(0.0, 1.0);

    const auto sample = [&](double growth) {
        return ctx.params.control_variate ? ctx.call.controlled(growth) : ctx.call.payoff(growth);
    };
    for (std::uint64_t idx = begin; idx < end; ++idx) {
        if (ctx.use_qmc)
            ctx.sobol->generate(idx, uniforms.data());
        for (int j = 0; j < ctx.steps; ++j) {
            if (ctx.use_qmc)
                normals[j] = quant::math::inverse_normal_cdf(uniforms[j]);
            else if (ctx.params.rng == quant::rng::Mode::Counter)
                normals[j] = quant::rng::normal(seed_offset, idx, static_cast<std::uint32_t>(j), 0U, 0U);
            else
                normals[j] = normal(rng);
        }
        if (bridge)
            bridge->transform(normals.data(), increments.data());
        const auto& shocks = bridge ? increments : normals;
        double shock = 0;
        for (int j = 0; j < ctx.steps; ++j)
            shock += ctx.weights[j] * shocks[j];

        // Both the bridge and the weighted sum are linear. Reflecting the
        // terminal shock uses exactly the same pair as negating each draw.
        const double first = sample(ctx.drift + shock);
        acc.add(ctx.params.antithetic ? .5 * first + .5 * sample(ctx.drift - shock) : first);
    }

    return acc;
}

GreekAccumulators simulate_greeks_range(std::uint64_t begin, std::uint64_t end, std::uint64_t seed_offset,
                                        const GreeksContext& ctx) {
    GreekAccumulators accum;
    if (begin >= end) {
        return accum;
    }

    pcg64 rng(seed_offset);
    std::normal_distribution<double> normal(0.0, 1.0);

    struct Sample {
        double delta, vega, gamma_lrm, gamma_mixed, theta;
    };
    const auto sensitivities = [&](double z) -> Sample {
        const double growth = ctx.drift + ctx.vol_sqrt_time * z;
        if (!ctx.call.exercised(growth))
            return {};
        const double terminal = ctx.call.stock * std::exp(growth);
        const double payoff = ctx.call.payoff(growth);
        const double delta = terminal / ctx.spot;
        const double score = z * z - 1.0 - ctx.vol_sqrt_time * z;
        // Calendar theta is minus the maturity derivative with the draw fixed.
        // Under positive variance the exercise boundary has probability zero.
        const double carry = ctx.dividend + 0.5 * ctx.vol * ctx.vol - ctx.vol * z / (2 * ctx.sqrt_time);
        return {delta, payoff * (score / ctx.vol), payoff * score * ctx.inv_gamma_denom,
                delta * (ctx.score_coeff * z - 1.0 / ctx.spot),
                terminal * carry - ctx.rate * ctx.call.strike};
    };
    for (std::uint64_t idx = begin; idx < end; ++idx) {
        const double z = (ctx.rng_mode == quant::rng::Mode::Counter)
                             ? quant::rng::normal(seed_offset, idx, 0U, 0U, 1U)
                             : normal(rng);
        const auto first = sensitivities(z);
        const auto second = ctx.antithetic ? sensitivities(-z) : first;
        accum.delta.add(.5 * first.delta + .5 * second.delta);
        accum.vega.add(.5 * first.vega + .5 * second.vega);
        accum.gamma_lrm.add(.5 * first.gamma_lrm + .5 * second.gamma_lrm);
        accum.gamma_mixed.add(.5 * first.gamma_mixed + .5 * second.gamma_mixed);
        accum.theta.add(.5 * first.theta + .5 * second.theta);
    }

    return accum;
}

} // namespace

McResult price_european_call(const McParams& p) {
    int actual_threads = 0;
    return detail::price_european_call(p, actual_threads);
}

McResult detail::price_european_call(const McParams& p, int& actual_threads) {
    actual_threads = 0;
    detail::validate_inputs(p, p.strike);
    if (p.time == 0) {
        const double intrinsic = std::max(0.0, p.spot - p.strike);
        return McResult{McStatistic{intrinsic, 0.0, intrinsic, intrinsic}};
    }
    const int steps = p.num_steps;
    const bool use_qmc = p.qmc != McParams::Qmc::None;
    const bool scrambled = p.qmc == McParams::Qmc::SobolScrambled;
    const bool use_bridge = (p.bridge == McParams::Bridge::BrownianBridge);

    if (use_qmc && static_cast<std::size_t>(steps) > qmc::SobolSequence::kMaxSupportedDimension) {
        throw std::invalid_argument("Sobol sequence limited to 64 dimensions");
    }

    std::unique_ptr<qmc::SobolSequence> sobol;
    if (use_qmc) {
        sobol = std::make_unique<qmc::SobolSequence>(
            steps, true, scrambled ? p.seed : qmc::SobolSequence::kDefaultShiftSeed);
    }

    const auto call = discount_call(p, integrate(p.rate_schedule, p.rate, 0, p.time),
                                    integrate(p.dividend_schedule, p.dividend, 0, p.time));
    const double variance = integrate(p.vol_schedule, p.vol, 0, p.time, true);
    if (!std::isfinite(variance))
        throw std::overflow_error("Integrated variance exceeds floating-point range");
    if (variance == 0) {
        if (!p.vol_schedule && p.vol > 0)
            throw std::underflow_error("Integrated variance is below floating-point range");
        const double payoff = std::max(0.0, call.stock - call.strike);
        return McResult{McStatistic{payoff, 0.0, payoff, payoff}};
    }

    WorkerContext ctx{.params = p,
                      .call = call,
                      .drift = -0.5 * variance,
                      .steps = steps,
                      .use_qmc = use_qmc,
                      .use_bridge = use_bridge && steps > 1,
                      .sobol = sobol.get(),
                      .weights = std::vector<double>(steps)};
    // Split variance at every knot. Bridge outputs have variance T / steps,
    // whereas untransformed normals have unit variance.
    const double scale = ctx.use_bridge ? p.time / steps : 1.0;
    for (int i = 0; i < steps; ++i) {
        const double a = p.time * (static_cast<double>(i) / steps);
        const double b = p.time * (static_cast<double>(i + 1) / steps);
        ctx.weights[i] = std::sqrt(integrate(p.vol_schedule, p.vol, a, b, true) / scale);
        if (!std::isfinite(ctx.weights[i]))
            throw std::overflow_error("Non-finite schedule coefficient");
    }

    quant::stats::Welford total;
    constexpr std::uint64_t stride = 0x9E3779B97F4A7C15ULL;

#ifdef QUANT_HAS_OPENMP
    const std::uint64_t N = p.num_paths;
    const int max_threads = omp_get_max_threads();
    std::vector<quant::stats::Welford> partial(max_threads);

#pragma omp parallel
    {
        const int tid = omp_get_thread_num();
        const int nthreads = omp_get_num_threads();
        const std::uint64_t begin = (tid * N) / nthreads;
        const std::uint64_t end = ((tid + 1) * N) / nthreads;
        if (tid == 0)
            actual_threads = nthreads;
        const auto seed_offset = detail::worker_seed(p, stride, tid, nthreads);
        partial[tid] = simulate_range(begin, end, seed_offset, ctx);
    }

    for (const auto& part : partial) {
        total.merge(part);
    }
#else
    actual_threads = 1;
    const auto seed_offset = detail::worker_seed(p, stride, 0, 1);
    total = simulate_range(0, p.num_paths, seed_offset, ctx);
#endif

    if (!std::isfinite(total.mean))
        throw std::overflow_error("Non-finite Monte Carlo estimate");
    if (use_qmc)
        return McResult{McStatistic::point_estimate(total.mean)};
    return McResult{detail::summarize(total)};
}

GreeksResult greeks_european_call(const McParams& p) {
    int actual_threads = 0;
    return detail::greeks_european_call(p, actual_threads);
}

GreeksResult detail::greeks_european_call(const McParams& p, int& actual_threads) {
    actual_threads = 0;
    detail::validate_inputs(p, p.strike);
    GreeksResult result{};
    const double T = p.time;
    const double sqrt_time = std::sqrt(T);
    const double int_rate = integrate(p.rate_schedule, p.rate, 0.0, T);
    const double int_div = integrate(p.dividend_schedule, p.dividend, 0.0, T);
    const double integrated_var = integrate(p.vol_schedule, p.vol, 0.0, T, true);
    if (!(integrated_var > 0) || !std::isfinite(integrated_var))
        throw std::invalid_argument("Monte Carlo Greeks require positive finite integrated variance");
    const double vol_sqrt_time = std::sqrt(integrated_var);
    const double score_coeff = 1.0 / (p.spot * vol_sqrt_time);
    const double inv_gamma_denom = score_coeff * score_coeff;
    const double sigma_eff = std::sqrt(integrated_var / T);
    if (!std::isfinite(inv_gamma_denom) || inv_gamma_denom == 0 || !std::isfinite(sigma_eff) ||
        sigma_eff == 0)
        throw std::overflow_error("Greek weights exceed floating-point range");

    GreeksContext ctx{.call = discount_call(p, int_rate, int_div),
                      .spot = p.spot,
                      .rate = int_rate / T,
                      .dividend = int_div / T,
                      .vol = sigma_eff,
                      .antithetic = p.antithetic,
                      .drift = -0.5 * integrated_var,
                      .sqrt_time = sqrt_time,
                      .vol_sqrt_time = vol_sqrt_time,
                      .inv_gamma_denom = inv_gamma_denom,
                      .score_coeff = score_coeff,
                      .rng_mode = p.rng};

    GreekAccumulators totals;
    constexpr std::uint64_t stride = 0x517cc1b727220a95ULL;

#ifdef QUANT_HAS_OPENMP
    const std::uint64_t N = p.num_paths;
    const int max_threads = omp_get_max_threads();
    std::vector<GreekAccumulators> partial(max_threads);

#pragma omp parallel
    {
        const int tid = omp_get_thread_num();
        const int nthreads = omp_get_num_threads();
        const std::uint64_t begin = (tid * N) / nthreads;
        const std::uint64_t end = ((tid + 1) * N) / nthreads;
        if (tid == 0)
            actual_threads = nthreads;
        const auto seed_offset = detail::worker_seed(p, stride, tid, nthreads);
        partial[tid] = simulate_greeks_range(begin, end, seed_offset, ctx);
    }

    for (const auto& part : partial) {
        totals.merge(part);
    }
#else
    actual_threads = 1;
    const auto seed_offset = detail::worker_seed(p, stride, 0, 1);
    totals = simulate_greeks_range(0, p.num_paths, seed_offset, ctx);
#endif

    result.delta = detail::summarize(totals.delta);
    result.vega = detail::summarize(totals.vega);
    result.gamma_lrm = detail::summarize(totals.gamma_lrm);
    result.gamma_mixed = detail::summarize(totals.gamma_mixed);
    result.theta = detail::summarize(totals.theta);
    return result;
}

} // namespace quant::mc
