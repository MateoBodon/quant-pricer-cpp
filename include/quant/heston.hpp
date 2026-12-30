/// Analytic Heston prices and experimental simulation.
#pragma once

#include <complex>
#include <cstdint>

#include "quant/rng.hpp"

namespace quant::heston {

/// Variance process. Both theta and v0 are variances. Sigma is volatility of variance.
struct Params {
    double kappa; // mean reversion speed
    double theta; // long-run variance
    double sigma; // vol of vol
    double rho;   // correlation
    double v0;    // initial variance
};

/// European option terms with continuous annual rates and time in years.
struct MarketParams {
    double spot;
    double strike;
    double rate;
    double dividend;
    double time;
};

/// European call by Fourier inversion with a Black–Scholes control.
/// The solver compares 8- and 16-point Gauss-Legendre rules to estimate
/// the error on each panel. It bounds the remaining tail separately.
/// It raises std::domain_error if it reaches either work limit.
double call_analytic(const MarketParams& mkt, const Params& h);

/// European put from the analytic call and discounted put–call parity.
double put_analytic(const MarketParams& mkt, const Params& h);

/// Risk-neutral characteristic function φ(u) = E[e^{iu ln S_T}]
std::complex<double> characteristic_function(double u, const MarketParams& mkt, const Params& h);

/// A single integration supplies both the price and the volatility.
struct CallMetrics {
    double price;
    double implied_vol;
};

/// Throws std::domain_error when the price is too close to either
/// discounted bound to determine an implied volatility reliably.
CallMetrics call_metrics(const MarketParams& mkt, const Params& h);

/// Black–Scholes volatility inferred from the same checked price as call_metrics.
double implied_vol_call(const MarketParams& mkt, const Params& h);

/// Estimated price and sampling error. Discretization and model bias are excluded.
struct McResult {
    double price;
    double std_error;
};

/// Each sample is one path or, with antithetics enabled, the mean of a pair.
struct McParams {
    MarketParams mkt;
    Params h;
    std::uint64_t num_paths;
    std::uint64_t seed;
    int num_steps;
    bool antithetic{true};
    quant::rng::Mode rng{quant::rng::Mode::Counter};
    /// Euler clips each variance proposal at zero. FullTruncation retains
    /// the proposal and clips only the variance entering the coefficients.
    /// QE uses the quadratic-exponential law with martingale correction.
    enum class Scheme { Euler, QE, FullTruncation };
    Scheme scheme{Scheme::QE};
};

/// Experimental simulation of a European call.
/// Use at least two samples and one step. Expiry and deterministic variance
/// use a closed form with zero sampling error. QE averages the start and end
/// variances and applies Andersen's martingale correction. Under continuous draws
/// this preserves the step forward. Option prices can still have time-step bias.
/// The backward check bounds rounding under IEEE arithmetic. It rejects a
/// grid if it cannot establish finite payoff variance for this discretization.
/// Near a boundary this can exclude safe grids. Check the horizon or try finer
/// steps. The standard error covers sampling alone. A zero sample spread
/// can also mean that no rare payoffs were observed.
McResult call_qe_mc(const McParams& p);

} // namespace quant::heston
