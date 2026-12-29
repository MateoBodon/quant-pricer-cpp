/// Reiner–Rubinstein closed-form barrier option pricer
#pragma once

#include "quant/barrier.hpp"

namespace quant::bs {

/// Price a continuously monitored European barrier contract by the Reiner–Rubinstein formula.
double reiner_rubinstein_price(OptionType opt, const BarrierSpec& barrier, double S, double K, double r,
                               double q, double sigma, double T);

} // namespace quant::bs
