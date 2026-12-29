/// Monte Carlo for basket and jump-diffusion calls.
#pragma once

#include <cstdint>
#include <vector>

namespace quant::multi {

/// Supply one spot, volatility, dividend yield and weight per asset and a row-major correlation matrix.
struct BasketMcParams {
    std::vector<double> spots;     // S0 per asset
    std::vector<double> vols;      // sigma per asset
    std::vector<double> dividends; // q per asset
    std::vector<double> weights;   // basket weights (sum to 1 typical)
    std::vector<double> corr;      // row-major NxN correlation matrix
    double rate;                   // risk-free rate
    double strike;                 // K
    double time;                   // T
    std::uint64_t num_paths;       // paths
    std::uint64_t seed;            // RNG seed
    bool antithetic{true};
};

struct McStat {
    double value;
    double std_error;
};

/// Price a European call on a weighted basket using correlated normal draws.
McStat basket_european_call_mc(const BasketMcParams& p);

/// Jump intensity and normal log jump sizes accompany the diffusion inputs.
struct MertonParams {
    double spot;
    double strike;
    double rate;
    double dividend;
    double vol;
    double time;
    double lambda; // jump intensity
    double muJ;    // mean of log jump size
    double sigmaJ; // std of log jump size
    std::uint64_t num_paths;
    std::uint64_t seed;
    bool antithetic{true};
};

/// Price a European call under jump diffusion. Antithetic paths share jumps and reverse the diffusion shock.
McStat merton_call_mc(const MertonParams& p);

} // namespace quant::multi
