/// Analytic Black–Scholes European option pricing and Greeks
#pragma once

#include <cmath>

namespace quant::bs {

/// Standard normal probability density.
///
/// \param x input real value
/// \return The density at x, exp(−x² / 2) / √(2π).
inline double normal_pdf(double x) {
    static constexpr double INV_SQRT_2PI = 0.39894228040143267794; // 1/sqrt(2*pi)
    return INV_SQRT_2PI * std::exp(-0.5 * x * x);
}

/// Standard normal cumulative probability, evaluated with erfc for tail stability.
///
/// \param x input real value
/// \return The probability that a standard normal variable is at most x, the area to the left of x.
inline double normal_cdf(double x) { return 0.5 * std::erfc(-x / std::sqrt(2.0)); }

/// Black–Scholes input parameters.
///
/// Convenience aggregate used by inline overloads.
/// Express rates and volatility as annual decimals and time in years.
struct Params {
    double spot;     // S
    double strike;   // K
    double rate;     // r (risk-free rate)
    double dividend; // q (continuous dividend yield)
    double vol;      // sigma
    double time;     // T (years)
};

/// Standardized log forward moneyness plus half the volatility over the term.
/// Requires positive spot, strike, volatility and time.
///
/// \param S spot price
/// \param K strike
/// \param r risk-free rate (cont.)
/// \param q dividend yield (cont.)
/// \param sigma volatility (per annum)
/// \param T time to expiry (years)
inline double d1(double S, double K, double r, double q, double sigma, double T) {
    const double vol_sqrt_t = sigma * std::sqrt(T);
    if (vol_sqrt_t <= 1e-4 && std::abs(S - K) < .5 * K) {
        // Dividing adjacent prices can round before the logarithm sees their distance.
        const double m = std::log1p((S - K) / K) + (r - q) * T;
        return m / vol_sqrt_t + .5 * vol_sqrt_t;
    }
    return (std::log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / vol_sqrt_t;
}

/// Subtract the volatility over the term from d1.
///
/// \param d1_value the value of d1
/// \param sigma volatility (per annum)
/// \param T time to expiry (years)
inline double d2(double d1_value, double sigma, double T) { return d1_value - sigma * std::sqrt(T); }

/// Price a European call option under Black–Scholes (present value).
/**
 * \param S spot price
 * \param K strike
 * \param r risk-free rate (cont.)
 * \param q dividend yield (cont.)
 * \param sigma volatility (per annum)
 * \param T time to expiry (years)
 * \return call option price
 */
double call_price(double S, double K, double r, double q, double sigma, double T);

/// Price a European put option under Black–Scholes (present value).
/**
 * \param S spot price
 * \param K strike
 * \param r risk-free rate (cont.)
 * \param q dividend yield (cont.)
 * \param sigma volatility (per annum)
 * \param T time to expiry (years)
 * \return put option price
 */
double put_price(double S, double K, double r, double q, double sigma, double T);

inline double call_price(const Params& p) {
    return call_price(p.spot, p.strike, p.rate, p.dividend, p.vol, p.time);
}

inline double put_price(const Params& p) {
    return put_price(p.spot, p.strike, p.rate, p.dividend, p.vol, p.time);
}

/// Change in call price per unit of spot.
/// All Greeks returned are present-value sensitivities. Theta is calendar
/// decay (minus the derivative in remaining time). At zero volatility and
/// positive time, exercise is determined by the forward. At exact forward
/// equality delta, theta and rho use midpoint slopes, vega is the right
/// derivative and gamma returns zero by convention (no finite derivative).
/// At expiry only intrinsic delta survives, with midpoint slopes at S=K.
double delta_call(double S, double K, double r, double q, double sigma, double T);
/// Change in put price per unit of spot. The lower normal tail is evaluated directly.
double delta_put(double S, double K, double r, double q, double sigma, double T);
/// Second derivative in spot for a call or put. At a zero-volatility kink the function
/// returns zero by convention because no finite second derivative exists.
double gamma(double S, double K, double r, double q, double sigma, double T);
/// Change in call or put price per unit of annual volatility. At zero volatility
/// and a positive term the function uses the right derivative.
double vega(double S, double K, double r, double q, double sigma, double T);
/// Call price change per elapsed year at fixed spot. Returns zero at expiry.
double theta_call(double S, double K, double r, double q, double sigma, double T);
/// Put price change per elapsed year at fixed spot. Returns zero at expiry.
double theta_put(double S, double K, double r, double q, double sigma, double T);
/// Change in call price per unit of continuous annual interest rate.
double rho_call(double S, double K, double r, double q, double sigma, double T);
/// Change in put price per unit of continuous annual interest rate.
double rho_put(double S, double K, double r, double q, double sigma, double T);

/// Infer annual volatility from an exact call price before expiry.
/// The price at zero volatility maps to zero if it is below the discounted
/// spot. The discounted spot itself has no finite inverse. Returns NaN for
/// invalid inputs, prices outside these bounds or unresolved numerical roots.
/// Rounding a quote to the lower bound can erase positive time value.
double implied_vol_call(double S, double K, double r, double q, double T, double price);
/// Infer annual volatility from a put price under the same conventions as
/// implied_vol_call. The upper bound for a put is the discounted strike.
double implied_vol_put(double S, double K, double r, double q, double T, double price);

} // namespace quant::bs
