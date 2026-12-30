#pragma once

#include "quant/barrier.hpp"
#include "quant/pde.hpp"

namespace quant::pde {

struct BarrierPdeParams {
    double spot;
    double strike;
    double rate;
    double dividend;
    double vol;
    double time;
    BarrierSpec barrier;
    GridSpec grid;
    bool log_space{true};
    /// Focus the log grid on the drift path or a narrow payoff interval.
    /// Set false for a uniform log grid. A positive grid.stretch instead
    /// requests the GridSpec tanh map centered at the strike.
    bool concentrate{true};
};

/// Price a continuously monitored European barrier. Use at least three log
/// spot nodes, one step and a far-boundary multiple greater than one.
/// The first two time intervals use implicit half steps. Subsequent
/// intervals use Crank–Nicolson. Refine the grid and vary its extent to
/// check sensitivity to the terminal payoff and the far boundary.
double price_barrier_crank_nicolson(const BarrierPdeParams& params, ::quant::OptionType opt);

struct BarrierPdeGreeksResult {
    double price;
    double delta;
    double gamma;
};

/// Estimate price, delta and gamma with the barrier held fixed. At an
/// initial hit these are the sensitivities after activation or cancellation.
/// At deterministic exercise and crossing thresholds they describe the
/// selected branch, where two-sided derivatives need not exist.
BarrierPdeGreeksResult price_barrier_crank_nicolson_greeks(const BarrierPdeParams& params,
                                                           ::quant::OptionType opt);

} // namespace quant::pde
