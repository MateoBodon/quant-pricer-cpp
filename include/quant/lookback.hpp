/// Lookback options on a discrete observation grid.
#pragma once

#include "quant/barrier.hpp"
#include <cstdint>

namespace quant::lookback {

enum class Type { FixedStrike, FloatingStrike };

/// The grid includes the starting spot. Bridge ordering changes the increments,
/// without sampling extrema between dates. The paired path uses fresh draws.
struct McParams {
    double spot;
    double strike; // used for fixed-strike
    double rate;
    double dividend;
    double vol;
    double time;
    std::uint64_t num_paths;
    std::uint64_t seed;
    int num_steps; // discretization steps
    bool antithetic{true};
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

/// Estimate a fixed or floating strike payoff using the minimum or maximum observed on the grid.
McStatistic price_mc(const McParams& p);

} // namespace quant::lookback
