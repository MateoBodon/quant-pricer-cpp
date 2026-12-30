/// Loss quantiles, expected shortfall and VaR coverage tests.
#pragma once

#include <vector>

namespace quant::risk {

/// Loss at the selected quantile and mean loss over the worst 1 − alpha fraction.
struct VarEs {
    double var;
    double cvar;
};

/// Supply a nonempty sample of finite P&L and confidence strictly between zero and one.
/// Sort P&L in ascending order. Choose index n − ceil(n × alpha) counting from zero.
/// Expected shortfall averages precisely n × (1 − alpha) observations, giving the last
/// loss fractional weight if needed. Invalid inputs throw std::invalid_argument.
VarEs var_cvar_from_pnl(const std::vector<double>& pnl, double alpha);

/// Simulate horizon P&L for one position under geometric Brownian motion.
/// Positive quantity denotes a long position. All risk simulations require finite inputs,
/// a positive count, nonnegative volatility and horizon, and confidence in (0,1).
VarEs var_cvar_gbm(double spot, double mu, double sigma, double horizon_years, double position,
                   unsigned long num_sims, unsigned long seed, double alpha);

/// Simulate portfolio losses from correlated normal draws. Supply one drift,
/// volatility and weight per asset and a row-major, symmetric positive semidefinite correlation matrix.
VarEs var_cvar_portfolio(const std::vector<double>& mu, const std::vector<double>& sigma,
                         const std::vector<double>& corr, const std::vector<double>& weights,
                         double horizon_years, unsigned long num_sims, unsigned long seed, double alpha);

/// Exception counts, likelihood ratios and asymptotic chi-square p-values.
struct BacktestStats {
    double alpha;    ///< VaR confidence level.
    unsigned long T; ///< Number of forecasts.
    unsigned long N; ///< Number of breaches.
    double lr_pof;   ///< Kupiec frequency statistic, with one degree of freedom.
    double p_pof;    ///< Frequency p-value.
    double lr_ind;   ///< Christoffersen independence statistic, with one degree of freedom.
    double p_ind;    ///< Independence p-value.
    double lr_cc;    ///< Combined coverage statistic, with two degrees of freedom.
    double p_cc;     ///< Combined p-value.
};

/// Supply at least two ordered indicators (1 for a VaR breach, 0 otherwise).
/// The confidence level alpha must lie in (0, 1). The expected breach rate is 1 - alpha.
/// Frequency uses all T indicators. Independence uses T - 1 adjacent pairs.
/// The combined statistic adds the two. Sparse transitions limit inference.
/// If every pair starts with the same indicator, the independence statistic is zero.
BacktestStats kupiec_christoffersen(const std::vector<int>& exceptions, double alpha);

/// Simulate linear P&L with Student t shocks. Degrees of freedom must exceed two.
VarEs var_cvar_t(double mu, double sigma, double nu, double horizon_years, double position,
                 unsigned long num_sims, unsigned long seed, double alpha);

} // namespace quant::risk
