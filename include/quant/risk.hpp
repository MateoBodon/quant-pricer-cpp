/// Loss quantiles, expected shortfall and experimental exception statistics.
#pragma once

#include <vector>

namespace quant::risk {

/// Loss at the selected quantile and average loss up to that entry in sorted P&L.
struct VarEs {
    double var;
    double cvar;
};

/// Supply finite P&L samples and confidence strictly between zero and one.
/// The index is floor((1 − alpha) times the sample count), starting from zero.
/// The caller must ensure the index lies inside the sample. Empty input returns zeros.
VarEs var_cvar_from_pnl(const std::vector<double>& pnl, double alpha);

/// Simulate horizon P&L for one position under geometric Brownian motion.
/// Positive quantity denotes a long position.
VarEs var_cvar_gbm(double spot, double mu, double sigma, double horizon_years, double position,
                   unsigned long num_sims, unsigned long seed, double alpha);

/// Simulate portfolio losses from correlated normal draws. Supply one drift,
/// volatility and weight per asset and a row-major correlation matrix.
VarEs var_cvar_portfolio(const std::vector<double>& mu, const std::vector<double>& sigma,
                         const std::vector<double>& corr, const std::vector<double>& weights,
                         double horizon_years, unsigned long num_sims, unsigned long seed, double alpha);

/// Experimental exception counts and likelihood ratios. See kupiec_christoffersen for limitations.
struct BacktestStats {
    double alpha;    // Input passed to the exception likelihood.
    unsigned long T; // total trials
    unsigned long N; // number of exceptions
    double lr_pof;   // Kupiec POF LR statistic (df=1)
    double p_pof;    // p-value for POF
    double lr_ind;   // Christoffersen independence LR (df=1)
    double p_ind;    // p-value for independence
    double lr_cc;    // Combined conditional coverage LR (df=2)
    double p_cc;     // p-value for combined
};

/// Experimental exception statistics. The frequency calculation currently treats alpha
/// as an exception probability, unlike the VaR functions. The independence likelihood
/// miscounts transitions and can return a negative likelihood ratio statistic.
/// Do not use the reported tests to assess coverage.
BacktestStats kupiec_christoffersen(const std::vector<int>& exceptions, double alpha);

/// Simulate linear P&L with Student t shocks. Degrees of freedom must exceed two.
VarEs var_cvar_t(double mu, double sigma, double nu, double horizon_years, double position,
                 unsigned long num_sims, unsigned long seed, double alpha);

} // namespace quant::risk
