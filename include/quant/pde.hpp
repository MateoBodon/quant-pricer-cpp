/// Finite-difference PDE pricer (Crank–Nicolson) for European options
#pragma once

#include "quant/barrier.hpp" // for ::quant::OptionType
#include "quant/term_structures.hpp"
#include <optional>
#include <vector>

namespace quant::pde {

/// Grid specification for PDE solver
struct GridSpec {
    int num_space; // number of spatial nodes (including boundaries)
    int num_time;  // number of time steps
    /// For the European solver the upper bound scales spot on a log grid
    /// and the larger of spot and strike on a linear grid.
    double s_max_mult;
    double stretch{0.0}; // Tanh stretching. Zero uses the solver's default mesh.
};

/// Solve tridiagonal system Ax = d with Thomas algorithm.
/// a: sub-diagonal (size n-1), b: main diagonal (size n), c: super-diagonal (size n-1)
/// d: RHS (size n). Returns x of size n.
std::vector<double> solve_tridiagonal(const std::vector<double>& a, const std::vector<double>& b,
                                      const std::vector<double>& c, const std::vector<double>& d);

/// PDE pricing parameters and grid configuration.
struct PdeParams {
    double spot;
    double strike;
    double rate;
    double dividend;
    double vol;
    double time;
    ::quant::OptionType type;
    GridSpec grid;
    /// Use a log spot grid with a positive lower bound.
    bool log_space{false};
    /// Prescribe a boundary value or, on a log grid, a slope.
    enum class UpperBoundary { Dirichlet, Neumann };
    UpperBoundary upper_boundary{UpperBoundary::Dirichlet};
    /// Include calendar theta from the last two time slices.
    bool compute_theta{false};
    /// Replace the first Crank–Nicolson step with two implicit Euler half steps.
    bool use_rannacher{true};
    // Optional piecewise-constant schedules; when set, override scalars
    std::optional<quant::PiecewiseConstant> rate_schedule{};
    std::optional<quant::PiecewiseConstant> dividend_schedule{};
    std::optional<quant::PiecewiseConstant> vol_schedule{};
};

/// Present value and spatial derivatives from three nearby spot nodes, with optional theta.
struct PdeResult {
    double price;
    double delta;
    double gamma;
    std::optional<double> theta;
};

/// Price European option via Crank–Nicolson (S-space or log-space).
/// The lower boundary uses a prescribed value. The upper boundary uses
/// a prescribed value or, for log grids, a specified slope.
PdeResult price_crank_nicolson(const PdeParams& p);

} // namespace quant::pde
