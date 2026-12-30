/// Monte Carlo GBM pricer with antithetic variates and optional control variate
#pragma once

#include <cstdint>
#include <limits>
#include <optional>
#include <random>
#include <vector>

#include "quant/rng.hpp"
#include "quant/term_structures.hpp"

namespace quant::mc {

/// Monte Carlo parameters for European option pricing.
///
/// Configure the simulation engine, variance reduction, and RNG sampler.
struct McParams {
    double spot;     // S0
    double strike;   // K
    double rate;     // r
    double dividend; // q
    double vol;      // sigma
    double time;     // T
    /// Number of primary paths. With antithetics each pair gives one observation.
    std::uint64_t num_paths;
    std::uint64_t seed; // RNG seed
    bool antithetic{true};
    /// Use the discounted terminal stock control for vanilla pricing. Barrier solvers ignore it.
    bool control_variate{true};
    quant::rng::Mode rng{quant::rng::Mode::Counter};
    /// Sobol uses a fixed digital shift. SobolScrambled uses a seed-selected shift.
    enum class Qmc { None, Sobol, SobolScrambled };
    enum class Bridge { None, BrownianBridge };
    Qmc qmc{Qmc::None};
    Bridge bridge{Bridge::None};
    int num_steps{1};
    // Optional piecewise-constant schedules; when set, override scalar rate/div/vol
    std::optional<quant::PiecewiseConstant> rate_schedule{};
    std::optional<quant::PiecewiseConstant> dividend_schedule{};
    std::optional<quant::PiecewiseConstant> vol_schedule{};
};

/// Mean, standard error and normal interval for independent sampling units.
/// A single draw or a price from one Sobol run has no sampling error estimate.
/// Its uncertainty fields are NaN. An exact payoff can have zero sampling error.
/// Estimate sampling error across independently shifted runs.
struct McStatistic {
    double value;     // sample mean
    double std_error; // standard error of the estimate
    double ci_low;    // 95% confidence interval lower bound
    double ci_high;   // 95% confidence interval upper bound

    static McStatistic point_estimate(double price) {
        const double unavailable = std::numeric_limits<double>::quiet_NaN();
        return {price, unavailable, unavailable, unavailable};
    }
};

/// Monte Carlo pricing result
struct McResult {
    McStatistic estimate; // price estimate and uncertainty
};

/// Price a European call from its discounted terminal payoff.
///
/// Uses GBM analytic terminal distribution, optional antithetic and control variates.
/// Integrates piecewise rates, dividends and variance over each observation interval.
/// Supports digitally shifted Sobol sampling and Brownian bridge ordering when
/// there is more than one step. Strike is nonnegative. Both counts must be positive.
McResult price_european_call(const McParams& p);

/// Greeks always use pseudorandom draws, even for a Sobol price. Variance must
/// be positive. With schedules, the Greeks refer to equivalent constant parameters.
struct GreeksResult {
    McStatistic delta;       // pathwise
    McStatistic vega;        // likelihood-ratio
    McStatistic gamma_lrm;   // likelihood-ratio
    McStatistic gamma_mixed; // mixed (pathwise × LR)
    McStatistic theta;       // pathwise calendar theta, per year
};

/// Sensitivities of a European call at positive integrated variance.
/// - Delta: pathwise estimator
/// - Vega: likelihood-ratio estimator at positive volatility
/// - Gamma: likelihood-ratio and mixed estimators
/// - Theta: negative pathwise maturity derivative at fixed equivalent inputs
GreeksResult greeks_european_call(const McParams& p);

} // namespace quant::mc
