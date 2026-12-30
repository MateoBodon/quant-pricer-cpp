#include "quant/lookback.hpp"
#include "lognormal.hpp"
#include "quant/math.hpp"
#include "quant/qmc/brownian_bridge.hpp"
#include "quant/stats.hpp"

#include <pcg_random.hpp>

#include <algorithm>
#include <cmath>
#include <limits>
#include <memory>
#include <numeric>
#include <random>
#include <stdexcept>
#include <vector>

namespace quant::lookback {
namespace {
struct GridPath {
    // Compare log returns. Rounding each observed price to spot would also make
    // the maximum and minimum coincide when moves are smaller than one tick.
    void advance(double log_return) {
        last += log_return;
        if (!std::isfinite(last))
            throw std::overflow_error("Non-finite lookback path");
        low = std::min(low, last);
        high = std::max(high, last);
    }

    double payoff(const McParams& p, double m) const {
        const bool call = p.opt == OptionType::Call;
        if (p.type == Type::FixedStrike) {
            const double growth = call ? high : low;
            const double value = std::abs(m + growth) < .5 ? p.strike * std::expm1(m + growth)
                                                           : p.spot * std::exp(growth) - p.strike;
            return std::max(0., call ? value : -value);
        }
        const double upper = call ? last : high;
        const double lower = call ? low : last;
        return upper - lower < .5 ? p.spot * std::exp(lower) * std::expm1(upper - lower)
                                  : p.spot * std::exp(upper) * (-std::expm1(lower - upper));
    }
    double last = 0, low = 0, high = 0;
};
} // namespace

McStatistic price_mc(const McParams& p) {
    using quant::stats::Welford;
    if (p.num_paths == 0 || p.num_steps <= 0)
        throw std::invalid_argument("Lookback pricing requires positive path and step counts");
    if (!std::isfinite(p.spot) || p.spot < 0 || !std::isfinite(p.vol) || p.vol < 0 ||
        !std::isfinite(p.time) || p.time < 0 || !std::isfinite(p.rate) || !std::isfinite(p.dividend) ||
        (p.type == Type::FixedStrike && (!std::isfinite(p.strike) || p.strike < 0)))
        throw std::invalid_argument("Invalid lookback option parameters");
    if (p.time == 0 || p.spot == 0) {
        const bool call = p.opt == OptionType::Call;
        const double value =
            p.type == Type::FloatingStrike
                ? 0
                : std::exp(-p.rate * p.time) * std::max(0., call ? p.spot - p.strike : p.strike - p.spot);
        if (!std::isfinite(value))
            throw std::overflow_error("Non-finite lookback payoff");
        return {value, 0.0, value, value};
    }
    const double dt = p.time / static_cast<double>(p.num_steps);
    const double drift_dt = (p.rate - p.dividend - 0.5 * p.vol * p.vol) * dt;
    const double scale = p.use_bridge ? p.vol : p.vol * std::sqrt(dt);
    const double disc = std::exp(-p.rate * p.time);

    if (!std::isfinite(drift_dt) || !std::isfinite(scale) || !std::isfinite(disc) || disc == 0)
        throw std::overflow_error("Lookback parameters exceed floating-point range");

    const double m = p.type == Type::FixedStrike && p.strike > 0 ? lognormal::log_ratio(p.spot, p.strike)
                                                                 : std::numeric_limits<double>::infinity();
    Welford acc;
    pcg64 rng(p.seed ? p.seed : 0xBADC0FFEEULL);
    std::normal_distribution<double> normal(0.0, 1.0);

    // Bridge ordering generates the same observation grid, without between-date extrema.
    std::unique_ptr<quant::qmc::BrownianBridge> bridge;
    if (p.use_bridge) {
        bridge = std::make_unique<quant::qmc::BrownianBridge>(static_cast<std::size_t>(p.num_steps), p.time);
    }

    std::vector<double> normals;
    std::vector<double> increments;
    if (bridge) {
        normals.resize(static_cast<std::size_t>(p.num_steps));
        increments.resize(static_cast<std::size_t>(p.num_steps));
    }

    for (std::uint64_t i = 0; i < p.num_paths; ++i) {
        if (bridge) {
            for (double& z : normals)
                z = normal(rng);
            bridge->transform(normals.data(), increments.data());
        }

        GridPath path, opposite;
        for (int t = 0; t < p.num_steps; ++t) {
            // The bridge is linear. Negate the same diffusion increment and keep the drift.
            const double shock = bridge ? increments[static_cast<std::size_t>(t)] : normal(rng);
            path.advance(drift_dt + scale * shock);
            if (p.antithetic)
                opposite.advance(drift_dt - scale * shock);
        }

        const double first = path.payoff(p, m);
        const double sample = p.antithetic ? std::midpoint(first, opposite.payoff(p, m)) : first;
        if (!std::isfinite(disc * sample))
            throw std::overflow_error("Non-finite lookback payoff");
        acc.add(disc * sample);
    }

    const double se = std::sqrt(acc.variance() / static_cast<double>(acc.count));
    const double half = quant::math::kZ95 * se;
    if (!std::isfinite(acc.mean - half) || !std::isfinite(acc.mean + half))
        throw std::overflow_error("Non-finite lookback estimate");
    if (acc.count == 1 && p.vol > 0 && p.spot > 0) {
        const double unavailable = std::numeric_limits<double>::quiet_NaN();
        return {acc.mean, unavailable, unavailable, unavailable};
    }
    return {acc.mean, se, acc.mean - half, acc.mean + half};
}

} // namespace quant::lookback
