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

/// European call by Gauss–Laguerre integration of the characteristic function.
double call_analytic(const MarketParams& mkt, const Params& h);

/// European put from the analytic call and discounted put–call parity.
double put_analytic(const MarketParams& mkt, const Params& h);

/// Risk-neutral characteristic function φ(u) = E[e^{iu ln S_T}]
std::complex<double> characteristic_function(double u, const MarketParams& mkt, const Params& h);

/// Black–Scholes volatility that recovers the analytic Heston call price.
double implied_vol_call(const MarketParams& mkt, const Params& h);

/// Estimated price and sampling error. Discretization and model bias are excluded.
struct McResult {
    double price;
    double std_error;
};

/// Simulation settings. The default QE scheme has a known variance update error.
struct McParams {
    MarketParams mkt;
    Params h;
    std::uint64_t num_paths;
    std::uint64_t seed;
    int num_steps; // QE time steps
    bool antithetic{true};
    quant::rng::Mode rng{quant::rng::Mode::Counter};
    enum class Scheme { Euler, QE };
    Scheme scheme{Scheme::QE};
};

/// Experimental simulation of a European call.
/// The QE variance update can turn positive draws into zero. Use call_analytic
/// as the reference for a European call.
McResult call_qe_mc(const McParams& p);

} // namespace quant::heston
