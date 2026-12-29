#pragma once

#include <vector>

#include "quant/barrier.hpp"

/// Spatial grids and operators for finite-difference option pricing.
namespace quant::grid_utils {

/// Paired differencing coordinates and underlying spot levels.
struct SpaceGrid {
    std::vector<double> coordinate; // Differencing coordinate (S or log S)
    std::vector<double> spot;       // Underlying spot values corresponding to coordinate nodes
};

/// Map a unit coordinate around an anchor in [0, 1]. A nonpositive stretch leaves it unchanged.
double stretch_map(double xi, double anchor, double stretch);

/// Enter the bounds and anchor as spot prices, even for a logarithmic grid.
struct StretchedGridParams {
    int nodes;      // number of grid points (>= 1)
    double lower;   // lower bound in spot space (S-space)
    double upper;   // upper bound in spot space (S-space)
    double anchor;  // anchor spot value to focus grid density (typically strike)
    double stretch; // tanh stretch parameter (0 => uniform)
    bool log_space; // when true, coordinate is ln(S)
};

/// Build an increasing grid. Use a positive lower bound for log spot.
SpaceGrid build_space_grid(const StretchedGridParams& params);

/// Local market inputs. Set log_space to match the grid coordinate.
struct DiffusionCoefficients {
    double sigma;    // instantaneous volatility
    double rate;     // risk-free rate
    double dividend; // dividend yield
    bool log_space;  // match grid coordinate system
};

/// Tridiagonal matrix and right-hand side for a single time step.
struct OperatorWorkspace {
    std::vector<double> lower;
    std::vector<double> diag;
    std::vector<double> upper;
    std::vector<double> rhs;
};

/// Assemble the interior equations for a step of dt years.
/// Use theta = 1 for backward Euler and 0.5 for Crank–Nicolson.
void assemble_operator(const SpaceGrid& grid, const DiffusionCoefficients& coeffs, double dt, double theta,
                       const std::vector<double>& v_curr, OperatorWorkspace& op);

/// Contract terms and remaining time in years at a grid boundary.
struct PayoffBoundaryParams {
    ::quant::OptionType type;
    double strike;
    double rate;
    double dividend;
    double tau; // remaining time to maturity (years)
};

/// Approximate the European option value at the lower or upper endpoint.
double dirichlet_boundary(const PayoffBoundaryParams& params, double spot, bool is_lower);

} // namespace quant::grid_utils
