// Checks and statistics shared by vanilla and barrier Monte Carlo.
#pragma once

#include "quant/barrier.hpp"
#include "quant/math.hpp"
#include "quant/mc.hpp"
#include "quant/stats.hpp"

#include <cmath>
#include <stdexcept>

namespace quant::mc::detail {
// Keep execution metadata out of the public result types. A direct solution uses no simulation team.
McResult price_european_call(const McParams& p, int& actual_threads);
GreeksResult greeks_european_call(const McParams& p, int& actual_threads);
McResult price_barrier_option(const McParams& p, double strike, OptionType opt, const BarrierSpec& barrier,
                              int& actual_threads);

inline std::uint64_t worker_seed(const McParams& p, std::uint64_t stride, int tid, int team_size) {
    if (p.rng == quant::rng::Mode::Counter || team_size == 1)
        return p.seed ? p.seed : stride;
    // Preserve the existing multiworker PCG64 streams. With either odd stride
    // the offsets are distinct modulo 2^64, including when the input seed is zero.
    return p.seed + stride * (static_cast<std::uint64_t>(tid) + 1);
}

inline void validate_schedule(const std::optional<PiecewiseConstant>& term, bool volatility) {
    if (!term)
        return;
    if (term->times.empty() || term->times.size() != term->values.size())
        throw std::invalid_argument("Each schedule needs one value per end date");
    for (std::size_t i = 0; i < term->times.size(); ++i) {
        if (!std::isfinite(term->times[i]) || (i && term->times[i] <= term->times[i - 1]) ||
            !std::isfinite(term->values[i]) || (volatility && term->values[i] < 0))
            throw std::invalid_argument("Check schedule dates, values and volatility signs");
    }
}

inline void validate_inputs(const McParams& p, double strike) {
    if (!p.num_paths || p.num_steps <= 0)
        throw std::invalid_argument("Monte Carlo requires positive path and step counts");
    if (!std::isfinite(p.spot) || p.spot <= 0 || !std::isfinite(strike) || strike < 0 ||
        !std::isfinite(p.time) || p.time < 0 || !std::isfinite(p.rate) || !std::isfinite(p.dividend) ||
        !std::isfinite(p.vol) || p.vol < 0)
        throw std::invalid_argument("Invalid Monte Carlo parameters");
    validate_schedule(p.rate_schedule, false);
    validate_schedule(p.dividend_schedule, false);
    validate_schedule(p.vol_schedule, true);
}

inline McStatistic summarize(const quant::stats::Welford& acc) {
    if (!acc.count || !std::isfinite(acc.mean))
        throw std::overflow_error("No finite Monte Carlo estimate");
    if (acc.count == 1)
        return McStatistic::point_estimate(acc.mean);
    const double se = std::sqrt(acc.variance() / static_cast<double>(acc.count));
    const double half = quant::math::kZ95 * se;
    if (!std::isfinite(acc.mean - half) || !std::isfinite(acc.mean + half))
        throw std::overflow_error("Non-finite Monte Carlo uncertainty");
    return {acc.mean, se, acc.mean - half, acc.mean + half};
}
} // namespace quant::mc::detail
