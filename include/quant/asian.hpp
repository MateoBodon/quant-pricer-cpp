/// Discrete arithmetic averaging under geometric Brownian motion.
#pragma once

#include <cstdint>

namespace quant::asian {

enum class Payoff { FixedStrike, FloatingStrike };
enum class Average { Arithmetic, Geometric };
enum class Qmc { None, Sobol, SobolScrambled };

/// The fixed-strike arithmetic call uses prices observed at the ends of the time steps.
/// Set use_geometric_cv to false. The control does not match this observation schedule.
struct McParams {
    double spot;
    double strike;
    double rate;
    double dividend;
    double vol;
    double time;
    std::uint64_t num_paths;
    std::uint64_t seed;
    int num_steps; // averaging steps
    bool antithetic{true};
    bool use_geometric_cv{true};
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

/// Estimate the discounted payoff. Both average settings currently use the arithmetic
/// mean. FloatingStrike uses initial spot less that mean, floored at zero.
McStatistic price_mc(const McParams& p);

} // namespace quant::asian
