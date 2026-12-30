// Payoffs when the change in value can be smaller than the spacing between stock prices.
#pragma once
#include "quant/black_scholes.hpp"
#include <cmath>

namespace quant::lognormal {
inline double log_ratio(double spot, double strike) {
    if (std::abs(spot - strike) < .5 * strike)
        return std::log1p((spot - strike) / strike);
    return std::log(spot) - std::log(strike);
}

// For a narrow distribution, adding the volatility to d2 can round back to d2.
// Compute the common time value of a call and put separately from exercise.
constexpr double narrow_width = 1e-4;
inline double narrow_price(double discounted_strike, double m, double width, bool call) {
    const double intrinsic =
        ((call && m > 0) || (!call && m < 0)) ? discounted_strike * std::abs(std::expm1(m)) : 0;
    if (width == 0)
        return intrinsic;
    const double z = std::abs(m) / width;
    if (z > 64) // Even a strike near DBL_MAX cannot scale this time value into range.
        return intrinsic;
    const double half = width / 2;
    if (z >= 6) {
        // R(x) = Phi(-x)/phi(x). Use Laplace's continued fraction (DLMF 7.9.1).
        // Propagate [R(z-h) - R(z+h)] / (2h) at each level, without subtraction.
        double left = 0, right = 0, slope = 0;
        for (int n = 32; n > 0; --n) {
            left = 1 / (z - half + n * left);
            right = 1 / (z + half + n * right);
            slope = left * right * (1 - n * slope);
        }
        const double log_scale = std::log(discounted_strike) + .5 * m - .5 * (z * z + half * half);
        return intrinsic + std::exp(log_scale) * bs::normal_pdf(0) * width * slope;
    }

    // Integrate phi between z-h and z+h by expanding around z. For |z| < 6
    // and width <= 1e-4 the omitted fourth-order relative term is below 1e-16.
    const double mass = bs::normal_pdf(z) * width * (1 + (z * z - 1) * width * width / 24);
    const double tail = bs::normal_cdf(-z - half);
    const double smaller = m < 0 ? discounted_strike * std::exp(m) : discounted_strike;
    return intrinsic + smaller * std::fma(-std::expm1(std::abs(m)), tail, mass);
}
} // namespace quant::lognormal
