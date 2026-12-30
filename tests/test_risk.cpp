#include <gtest/gtest.h>

#include "quant/math.hpp"
#include "quant/risk.hpp"

#include <cmath>
#include <limits>
#include <stdexcept>
#include <vector>

namespace {

double chi_square_tail_df1(double x) {
    // Closed form tail for Chi-square(df=1)
    return std::erfc(std::sqrt(std::max(0.0, x)) / std::sqrt(2.0));
}

double chi_square_tail_df2(double x) { return std::exp(-0.5 * x); }

} // namespace

TEST(RiskBacktest, KupiecPValuesBoundedAndAccurate) {
    // Construct exception sequence with alpha = 0.95, T = 100, N = 5 (on target)
    const double alpha = 0.95;
    std::vector<int> exceptions(100, 0);
    for (int idx : {10, 30, 50, 70, 90}) {
        exceptions[idx] = 1;
    }

    auto stats = quant::risk::kupiec_christoffersen(exceptions, alpha);

    // Five hits in 100 trials at 95% confidence exactly match the null hit rate.
    EXPECT_EQ(stats.T, 100u);
    EXPECT_EQ(stats.N, 5u);
    EXPECT_NEAR(stats.lr_pof, 0.0, 1e-13);
    EXPECT_NEAR(stats.p_pof, 1.0, 1e-13);

    // All p-values must lie inside [0,1]
    EXPECT_GE(stats.p_pof, 0.0);
    EXPECT_LE(stats.p_pof, 1.0);
    EXPECT_GE(stats.p_ind, 0.0);
    EXPECT_LE(stats.p_ind, 1.0);
    EXPECT_GE(stats.p_cc, 0.0);
    EXPECT_LE(stats.p_cc, 1.0);
}

TEST(RiskBacktest, LikelihoodsUseActualCounts) {
    const std::vector<int> hits{0, 0, 1, 0, 1, 1, 0, 1, 0, 1};
    const auto stats = quant::risk::kupiec_christoffersen(hits, .95);
    // Five hits and five misses. Among the nine transitions, 00, 01, 10, 11 occur 1, 4, 3, 1 times.
    const double coverage = 2 * (10 * std::log(.5) - 5 * std::log(.95) - 5 * std::log(.05));
    const double separate = std::log(.2) + 4 * std::log(.8) + 3 * std::log(.75) + std::log(.25);
    const double pooled = 4 * std::log(4. / 9) + 5 * std::log(5. / 9);
    const double independence = 2 * (separate - pooled);
    EXPECT_NEAR(stats.lr_pof, coverage, 1e-12);
    EXPECT_NEAR(stats.lr_ind, independence, 1e-12);
    EXPECT_NEAR(stats.lr_cc, coverage + independence, 1e-12);
    EXPECT_NEAR(stats.p_pof, chi_square_tail_df1(coverage), 1e-12);
    EXPECT_NEAR(stats.p_ind, chi_square_tail_df1(independence), 1e-12);
    EXPECT_NEAR(stats.p_cc, chi_square_tail_df2(coverage + independence), 1e-12);
}

TEST(RiskBacktest, BoundaryCountsDoNotNeedAPseudocount) {
    using quant::risk::kupiec_christoffersen;
    const auto none = kupiec_christoffersen({0, 0, 0, 0}, .95);
    EXPECT_NEAR(none.lr_pof, -8 * std::log(.95), 1e-13);
    EXPECT_DOUBLE_EQ(none.lr_ind, 0.0);
    const double alpha = std::nextafter(1.0, 0.0);
    const auto all = kupiec_christoffersen({1, 1, 1, 1}, alpha);
    EXPECT_NEAR(all.lr_pof, -8 * std::log1p(-alpha), 1e-12);
    EXPECT_DOUBLE_EQ(all.lr_ind, 0.0);
    EXPECT_NEAR(kupiec_christoffersen({0, 0, 0, 1}, .95).lr_ind, 0.0, 1e-13);
    EXPECT_NEAR(kupiec_christoffersen({1, 0, 1, 0, 1}, .95).lr_ind, 8 * std::log(2.0), 1e-13);
}

TEST(RiskBacktest, RejectsInvalidConfidenceOrExceptionHistory) {
    using quant::risk::kupiec_christoffersen;
    for (double alpha : {0.0, 1.0, std::numeric_limits<double>::quiet_NaN()})
        EXPECT_THROW(kupiec_christoffersen({0, 1}, alpha), std::invalid_argument);
    EXPECT_THROW(kupiec_christoffersen({}, .95), std::invalid_argument);
    EXPECT_THROW(kupiec_christoffersen({0}, .95), std::invalid_argument);
    EXPECT_THROW(kupiec_christoffersen({1, 2}, .95), std::invalid_argument);
}

TEST(RiskBacktest, StudentTRequiresFiniteVariance) {
    const double mu = 0.0;
    const double sigma = 0.2;
    const double horizon = 1.0 / 252.0;
    const double position = 1.0;
    const unsigned long sims = 1000;
    const unsigned long seed = 42;
    const double alpha = 0.99;

    EXPECT_THROW(quant::risk::var_cvar_t(mu, sigma, 2.0, horizon, position, sims, seed, alpha),
                 std::invalid_argument);

    EXPECT_THROW(quant::risk::var_cvar_t(mu, sigma, 1.5, horizon, position, sims, seed, alpha),
                 std::invalid_argument);

    EXPECT_NO_THROW(quant::risk::var_cvar_t(mu, sigma, 5.0, horizon, position, sims, seed, alpha));
}

TEST(RiskBacktest, GbmVarMatchesAnalyticQuantile) {
    const double spot = 100.0;
    const double mu = 0.01;
    const double sigma = 0.2;
    const double horizon = 1.0 / 252.0;
    const double position = 1.0;
    const unsigned long sims = 200000;
    const unsigned long seed = 4242;
    const double alpha = 0.99;

    auto stats = quant::risk::var_cvar_gbm(spot, mu, sigma, horizon, position, sims, seed, alpha);

    const double drift = (mu - 0.5 * sigma * sigma) * horizon;
    const double vol_term = sigma * std::sqrt(horizon);
    const double u = 1.0 - alpha;
    const double z = quant::math::inverse_normal_cdf(std::max(std::numeric_limits<double>::min(), u));
    const double st_quantile = spot * std::exp(drift + vol_term * z);
    const double pnl_quantile = position * (st_quantile - spot);
    const double var_expected = -pnl_quantile;

    EXPECT_NEAR(stats.var, var_expected, 0.2);
    EXPECT_GT(stats.cvar, stats.var);
}

TEST(RiskBacktest, SortedLossIndexAndTail) {
    using quant::risk::var_cvar_from_pnl;
    const std::vector<double> pnl{1, -10, 1, 1, 1, -2, 1, 1, 1, 1};
    auto result = var_cvar_from_pnl(pnl, .9);
    EXPECT_EQ(result.var, 2);
    EXPECT_EQ(result.cvar, 10);
    // The 15% tail of ten outcomes contains one loss and half the next.
    EXPECT_DOUBLE_EQ(var_cvar_from_pnl(pnl, .85).cvar, 11.0 / 1.5);
    EXPECT_DOUBLE_EQ(var_cvar_from_pnl({-8, -4, -4, -4}, .625).cvar, 10.0 / 1.5);
    EXPECT_EQ(var_cvar_from_pnl({5}, .999).cvar, -5);
    EXPECT_EQ(var_cvar_from_pnl({-1e308, -1e308, 0, 0}, .5).cvar, 1e308);
    std::vector<double> one_loss(100);
    one_loss.back() = -100;
    const auto tail = var_cvar_from_pnl(one_loss, .99);
    EXPECT_EQ(tail.var, 0);
    EXPECT_EQ(tail.cvar, 100);
    EXPECT_EQ(var_cvar_from_pnl(pnl, std::nextafter(.9, 1.0)).var, 10);
    EXPECT_EQ(var_cvar_from_pnl(pnl, std::numeric_limits<double>::min()).var, -1);
    EXPECT_THROW(var_cvar_from_pnl({}, .99), std::invalid_argument);
    EXPECT_THROW(var_cvar_from_pnl({0, std::numeric_limits<double>::infinity()}, .99), std::invalid_argument);
    for (double alpha : {0., 1., std::numeric_limits<double>::quiet_NaN()})
        EXPECT_THROW(var_cvar_from_pnl(pnl, alpha), std::invalid_argument);
}

TEST(RiskBacktest, InvalidInputsDoNotLookLikeZeroLoss) {
    using namespace quant::risk;
    EXPECT_THROW(var_cvar_gbm(100, 0, .2, 1, 1, 0, 17, .99), std::invalid_argument);
    EXPECT_THROW(var_cvar_gbm(100, 0, .2, -1, 1, 5, 17, .99), std::invalid_argument);
    EXPECT_THROW(var_cvar_t(0, -.2, 4, 1, 1, 5, 17, .99), std::invalid_argument);
    EXPECT_THROW(var_cvar_t(0, .2, std::numeric_limits<double>::quiet_NaN(), 1, 1, 5, 17, .99),
                 std::invalid_argument);
    auto portfolio = [](const std::vector<double>& corr) {
        return var_cvar_portfolio({0, 0, 0}, {.2, .2, .2}, corr, {1, -1, 0}, 1, 128, 7, .95);
    };
    EXPECT_THROW(portfolio({1}), std::invalid_argument);
    EXPECT_THROW(portfolio({1, 0, 0, .5, 1, 0, 0, 0, 1}), std::invalid_argument);
    EXPECT_THROW(portfolio({1, 1, 0, 1, 1, .2, 0, .2, 1}), std::invalid_argument);
    EXPECT_THROW(portfolio({1, .8, .8, .8, 1, -.8, .8, -.8, 1}), std::invalid_argument);
    EXPECT_EQ(portfolio({1, 1, 0, 1, 1, 0, 0, 0, 1}).cvar, 0);
    EXPECT_GT(portfolio({1, 0, 0, 0, 1, 0, 0, 0, 1}).var, 0);
}
