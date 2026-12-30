/// Continuous barrier options under Black–Scholes.
#pragma once

#include "quant/barrier.hpp"

namespace quant::bs {

/// Value a continuously monitored European barrier under Black–Scholes.
/// The Reiner–Rubinstein terms give the price. On a short surviving interval
/// integrate the reflected density directly to avoid cancellation.
/// For a positive knock-out rebate with no real first-passage tilt the
/// function throws std::domain_error. Use the barrier PDE in that case.
double reiner_rubinstein_price(OptionType opt, const BarrierSpec& barrier, double S, double K, double r,
                               double q, double sigma, double T);

} // namespace quant::bs
