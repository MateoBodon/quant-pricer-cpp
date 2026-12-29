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
};

/// Price a barrier option on a log spot grid with Crank–Nicolson time steps.
double price_barrier_crank_nicolson(const BarrierPdeParams& params, ::quant::OptionType opt);

struct BarrierPdeGreeksResult {
    double price;
    double delta;
    double gamma;
};

/// Estimate value, delta and gamma by interpolating around the starting spot.
BarrierPdeGreeksResult price_barrier_crank_nicolson_greeks(const BarrierPdeParams& params,
                                                           ::quant::OptionType opt);

} // namespace quant::pde
