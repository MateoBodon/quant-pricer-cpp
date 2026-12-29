/// European call and put portfolios under Black–Scholes.
#pragma once

#include <cstddef>
#include <vector>

namespace quant::portfolio {

/// The portfolio interface uses 1 for a call and −1 for a put.
enum class OptionType : int { Put = -1, Call = 1 };

/// A European option with a signed quantity, continuous annual rates and time in years.
struct VanillaPosition {
    OptionType type;
    /// Include the contract multiplier. A negative position is short.
    double quantity;
    double spot;
    double strike;
    /// Continuously compounded annual interest rate.
    double rate;
    /// Continuous annual dividend yield.
    double dividend;
    /// Annual volatility in decimal units.
    double volatility;
    /// Nonnegative time to expiry in years.
    double time;
};

/// Price is per option. Value and Greeks include the signed quantity.
struct PositionRisk {
    /// Present value of one option.
    double price;
    /// Signed quantity times unit price.
    double value;
    /// Slope of position value with respect to spot.
    double delta;
    /// Change in delta per unit of spot.
    double gamma;
    /// Change per unit of volatility. Scale by 0.01 for one percentage point.
    double vega;
    /// Change per elapsed year with spot fixed.
    double theta;
    /// Change per unit of interest rate. Scale by 0.01 for one percentage point.
    double rho;
};

/// Column sums across positions. Interpret total delta and gamma for one underlying at a time.
struct PortfolioTotals {
    double value{};
    double delta{};
    double gamma{};
    double vega{};
    double theta{};
    double rho{};
};

/// Results preserve input order. The totals exclude the unit price column.
struct RiskResult {
    std::vector<PositionRisk> positions;
    PortfolioTotals totals;
};

/// A proportional spot move, additive shifts to annual inputs and time elapsed in years.
struct MarketShock {
    /// Multiply spot by one plus this return.
    double spot_return;
    /// Add to volatility. An increase of 0.01 is one percentage point.
    double volatility_shift;
    /// Add to the interest rate.
    double rate_shift;
    /// Add to the dividend yield.
    double dividend_shift;
    /// Subtract nonnegative elapsed time. Remaining time floors at zero.
    double time_elapsed;
};

/// Changes in portfolio value by scenario. No probabilities are assigned.
struct ScenarioResult {
    std::size_t scenario_count{};
    std::size_t position_count{};
    /// Total value before any shock.
    double base_portfolio_value{};
    std::vector<double> portfolio_pnl;
    /// One row per shock in input order, stored contiguously. Empty when detail is off.
    std::vector<double> position_pnl;
};

/// Price a nonempty book and calculate all five Greeks for each position.
/// Throws std::invalid_argument for nonfinite inputs, unknown types, nonpositive
/// spot or strike, negative time or negative volatility.
RiskResult price_risk(const std::vector<VanillaPosition>& positions);

/// Reprice the original book separately for each shock and subtract starting values.
/// Pass true to store individual changes alongside the totals. Both vectors of inputs
/// must be nonempty. A spot return must exceed −1 and shocked volatility must be
/// nonnegative for every position. Invalid inputs throw std::invalid_argument.
ScenarioResult scenario_pnl(const std::vector<VanillaPosition>& positions,
                            const std::vector<MarketShock>& shocks, bool include_position_pnl = false);

} // namespace quant::portfolio
