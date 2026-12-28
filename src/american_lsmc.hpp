#pragma once

#include "quant/american.hpp"
#include <array>
#include <span>

namespace quant::american::detail {

// Private seam for testing the fitted stopping rule on a supplied finite tree.
// A forward decision takes only today's state, never a later exercise flag.
struct Policy {
    Params contract;
    std::vector<std::array<double, 4>> coefficients;
    LsmcDiagnostics diagnostics;
    bool exercise(std::size_t date, double spot) const;
};

// Date-major training states at dates 1 through N, excluding the known root.
Policy fit_policy(const LsmcParams& params, std::span<const double> states);

} // namespace quant::american::detail
