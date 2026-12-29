/// Monte Carlo pricing for barrier options
#pragma once

#include "quant/barrier.hpp"
#include "quant/mc.hpp"

namespace quant::mc {

/// Price a continuously monitored barrier option by Monte Carlo.
/// The barrier engine ignores McParams::control_variate for both knock-ins
/// and knock-outs. Applying the vanilla adjustment only on surviving paths
/// would change the expected payoff.
/// The engine samples any schedules at step midpoints. A knock-in active
/// at inception uses the resulting average rates and mean variance. An
/// initial knock-out pays its rebate immediately. Later knock-outs pay
/// at the end of the crossing step.
McResult price_barrier_option(const McParams& base, double strike, OptionType opt,
                              const BarrierSpec& barrier);

} // namespace quant::mc
