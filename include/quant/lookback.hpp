/// Lookback options on a discrete observation grid.
#pragma once

#include "quant/barrier.hpp"
#include <cstdint>

namespace quant::lookback {

enum class Type { FixedStrike, FloatingStrike };

/// Observe the starting spot and the end of every equal time step, including expiry.
/// The bridge orders the draws. It does not sample extrema between observations.
/// Both counts must be positive. Time, volatility, spot and any fixed strike must be nonnegative.
struct McParams {
    double spot;
    double strike; // used for fixed-strike
    double rate;
    double dividend;
    double vol;
    double time;
    std::uint64_t num_paths; ///< Number of independent observations, one per pair if enabled.
    std::uint64_t seed;
    int num_steps;         ///< Number of intervals after the initial observation.
    bool antithetic{true}; ///< Reuse each shock with the opposite sign and the same drift.
    bool use_bridge{true};
    ::quant::OptionType opt; // call/put
    Type type{Type::FixedStrike};
};

struct McStatistic {
    double value;
    double std_error;
    double ci_low;
    double ci_high;
};

/// A fixed call uses the maximum and a fixed put uses the minimum. Floating calls pay
/// the final price minus the minimum. Floating puts pay the maximum minus the final price.
/// With antithetics enabled, the standard error uses discounted pair averages. The 95%
/// interval is a normal approximation. With a single stochastic observation the
/// standard error and both endpoints are NaN.
McStatistic price_mc(const McParams& p);

} // namespace quant::lookback
