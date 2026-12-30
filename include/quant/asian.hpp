/// Discrete arithmetic and geometric averaging under geometric Brownian motion.
#pragma once

#include <cstdint>

namespace quant::asian {

enum class Payoff { FixedStrike, FloatingStrike };
enum class Average { Arithmetic, Geometric };
enum class Qmc { None, Sobol, SobolScrambled };

/// Take one observation at the end of each equal step, including expiry and excluding inception.
/// Both counts must be positive. Time, volatility, spot and any fixed strike must be nonnegative.
struct McParams {
    double spot;
    double strike;
    double rate;
    double dividend;
    double vol;
    double time;
    std::uint64_t num_paths; ///< Count antithetic pairs when pairing is enabled.
    std::uint64_t seed;
    int num_steps; ///< Number of equally spaced fixings.
    bool antithetic{true};
    bool use_geometric_cv{true}; ///< Only for the fixed-strike arithmetic call.
    Payoff payoff{Payoff::FixedStrike};
    Average avg{Average::Arithmetic};
    Qmc qmc{Qmc::None};
};

struct McStatistic {
    double value;
    double std_error;
    double ci_low;
    double ci_high;
};

/// For average A, fixed calls pay max(A - strike, 0). Floating calls pay max(S_T - A, 0)
/// and ignore strike. The geometric control uses the same discrete dates as the payoff.
/// The reported sampling error assumes independent draws or independent antithetic pairs.
/// A single stochastic sample or one Sobol run gives no sampling error estimate.
/// The uncertainty fields are then NaN. For Sobol, compare independent digital shifts.
/// Deterministic payoffs and the exact one-fixing control return zero sampling error.
McStatistic price_mc(const McParams& p);

} // namespace quant::asian
