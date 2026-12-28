#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

#include "quant/barrier.hpp"
#include "quant/pde.hpp"

namespace quant::american {

struct Params {
    double spot;
    double strike;
    double rate;
    double dividend;
    double vol;
    double time;
    quant::OptionType type;
};

double price_binomial_crr(const Params& p, int steps);

struct PsorParams {
    Params base;
    quant::pde::GridSpec grid;
    bool log_space{false};
    quant::pde::PdeParams::UpperBoundary upper_boundary{quant::pde::PdeParams::UpperBoundary::Dirichlet};
    double stretch{0.0};
    double omega{1.5};
    int max_iterations{10000};
    double tolerance{1e-8};
    bool use_rannacher{true};
};

struct PsorResult {
    // Final iterate. Check converged before use or call checked_price().
    double price;
    int total_iterations;
    // Maximum terminal complementarity residual over all time steps, in price
    // units. This cannot assess domain truncation or time and grid error.
    double max_residual;
    bool converged{true};
    int unconverged_steps{};
    double checked_price() const;
};

PsorResult price_psor(const PsorParams& params);

struct LsmcParams {
    Params base;
    // Independent units in EACH of training and evaluation. One unit is a pair
    // with antithetics enabled and a single trajectory otherwise. At least
    // two units are required for a stochastic standard error. Training stores
    // one double per simulated trajectory per step, plus one payoff per path.
    std::uint64_t num_paths;
    std::uint64_t seed;
    int num_steps;
    bool antithetic{true};
    double ridge_lambda{0.0};
    double itm_moneyness_eps{0.0};
    std::size_t min_itm{32};
};

struct LsmcDiagnostics {
    std::vector<std::size_t> itm_counts;        // number of truly ITM paths per exercise date
    std::vector<std::size_t> regression_counts; // number of samples entering regression per date
    std::vector<double> condition_numbers;      // +infinity for an unavailable estimate (null in JSON)
    // Regression entries correspond to dates 1 through N-1. These arrays
    // are empty at expiry or zero volatility, when no fit is needed.
    std::vector<bool> fit_used;
    std::vector<std::string> fit_status;
    bool exercise_now{};
    bool deterministic{};
    std::size_t training_units{};
    std::size_t evaluation_units{};
    bool antithetic{};
    // First stop by date 0..N, including worthless expiries. One trajectory in
    // the deterministic case. Otherwise counts individual evaluation paths.
    std::vector<std::size_t> exercise_counts;
    double training_continuation{};
    // Same fitted policy, forced to wait at inception, on the fresh sample.
    double wait_value{};
    double wait_std_error{};
};

// Conditional value of a fitted policy. The standard error describes fresh
// valuation noise only, excluding training, exercise-grid and approximation error.
struct LsmcResult {
    double price;
    double std_error;
    LsmcDiagnostics diagnostics{};
};

LsmcResult price_lsmc(const LsmcParams& params);

struct Greeks {
    double delta;
    double gamma;
};

// Compute Greeks via bump-and-reprice around spot using PSOR as pricer.
// rel_bump is a small relative bump (e.g., 1e-3)
Greeks greeks_psor_bump(PsorParams params, double rel_bump);

} // namespace quant::american
