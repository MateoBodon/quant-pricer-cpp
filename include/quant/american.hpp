#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

#include "quant/barrier.hpp"
#include "quant/pde.hpp"

namespace quant::american {

/// American option terms with annual rates, annual volatility and time in years.
struct Params {
    double spot;
    double strike;
    double rate;
    double dividend;
    double vol;
    double time;
    quant::OptionType type;
};

/// Compare exercise with discounted continuation at each node of a Cox–Ross–Rubinstein tree.
double price_binomial_crr(const Params& p, int steps);

/// Settings for projected successive over-relaxation on a finite-difference grid.
struct PsorParams {
    Params base;
    quant::pde::GridSpec grid;
    bool log_space{false};
    quant::pde::PdeParams::UpperBoundary upper_boundary{quant::pde::PdeParams::UpperBoundary::Dirichlet};
    /// Spatial stretching for the American solver. This overrides the grid setting.
    double stretch{0.0};
    double omega{1.5};
    int max_iterations{10000};
    double tolerance{1e-8};
    bool use_rannacher{true};
};

/// Check convergence at every time level before interpreting the price.
struct PsorResult {
    /// Last iterate, even on failure. Use checked_price() before reporting a value.
    double price;
    int total_iterations;
    /// Largest final complementarity residual across time steps in price units.
    /// Grid spacing, time discretization and domain error are separate.
    double max_residual;
    bool converged{true};
    int unconverged_steps{};
    /// Return the price, or throw std::runtime_error if any step failed to converge.
    double checked_price() const;
};

/// Solve the early exercise problem with the immediate payoff as a lower bound.
PsorResult price_psor(const PsorParams& params);

/// Simulation and regression settings for least-squares Monte Carlo.
struct LsmcParams {
    Params base;
    /// Independent units in each of training and evaluation. A unit is a pair
    /// with antithetics and a single trajectory otherwise. Stochastic runs need
    /// at least two units. Training stores a double per trajectory per step
    /// and one payoff per path.
    std::uint64_t num_paths;
    std::uint64_t seed;
    int num_steps;
    bool antithetic{true};
    double ridge_lambda{0.0};
    double itm_moneyness_eps{0.0};
    std::size_t min_itm{32};
};

/// Exercise decisions, regression diagnostics and the alternative of waiting today.
struct LsmcDiagnostics {
    std::vector<std::size_t> itm_counts;        // number of truly ITM paths per exercise date
    std::vector<std::size_t> regression_counts; // number of samples entering regression per date
    std::vector<double> condition_numbers;      // +infinity for an unavailable estimate (null in JSON)
    /// One entry per intermediate exercise date. Empty when no fit is needed.
    std::vector<bool> fit_used;
    std::vector<std::string> fit_status;
    /// The action selected before fresh evaluation paths are drawn.
    bool exercise_now{};
    bool deterministic{};
    std::size_t training_units{};
    std::size_t evaluation_units{};
    bool antithetic{};
    /// Counts individual stops from date zero through expiry, including worthless
    /// expiries. A deterministic run has one trajectory.
    std::vector<std::size_t> exercise_counts;
    /// Training estimate of the value of waiting at inception.
    double training_continuation{};
    /// Fresh valuation of the same fitted rule forced to wait at inception.
    double wait_value{};
    double wait_std_error{};
};

/// Value of a fitted policy on fresh paths. Its standard error excludes
/// training uncertainty, exercise date spacing and approximation error.
struct LsmcResult {
    double price;
    double std_error;
    LsmcDiagnostics diagnostics{};
};

/// Fit a stopping rule, decide whether to exercise immediately and value the rule on fresh paths.
LsmcResult price_lsmc(const LsmcParams& params);

/// Delta and gamma from repricing the American option as spot changes.
struct Greeks {
    double delta;
    double gamma;
};

/// Reprice around spot with a relative bump to estimate delta and gamma.
Greeks greeks_psor_bump(PsorParams params, double rel_bump);

} // namespace quant::american
