#include "quant/asian.hpp"
#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <stdexcept>

using namespace quant::asian;

TEST(Asian, MC_GeometricCV_ReducesSE) {
    McParams base{100.0,
                  100.0,
                  0.03,
                  0.0,
                  0.2,
                  1.0,
                  60000,
                  42,
                  64,
                  true,
                  true,
                  Payoff::FixedStrike,
                  Average::Arithmetic};
    auto with_cv = price_mc(base);
    base.use_geometric_cv = false;
    auto no_cv = price_mc(base);
    EXPECT_LT(with_cv.std_error, no_cv.std_error);
}

TEST(Asian, AntitheticReducesSE) {
    McParams base{100.0,
                  100.0,
                  0.03,
                  0.0,
                  0.2,
                  1.0,
                  80000,
                  2025,
                  64,
                  false,
                  false,
                  Payoff::FixedStrike,
                  Average::Arithmetic};
    auto plain = price_mc(base);
    base.antithetic = true;
    auto anti = price_mc(base);
    EXPECT_GT(plain.std_error, 0.0);
    EXPECT_GT(anti.std_error, 0.0);
    EXPECT_LT(anti.std_error, plain.std_error);
}

TEST(Asian, SingleObservationMatchesEuropeanCall) {
    McParams p{100, 100, 0, 0, .2, 1, 64, 17, 1};
    // At the money with no carry, Black-Scholes gives S [2 Phi(sigma sqrt(T)/2) - 1].
    const auto controlled = price_mc(p);
    EXPECT_NEAR(controlled.value, 100 * std::erf(.1 / std::sqrt(2.0)), 1e-12);
    EXPECT_DOUBLE_EQ(controlled.std_error, 0.0);

    p.use_geometric_cv = false;
    const auto arithmetic = price_mc(p);
    p.avg = Average::Geometric;
    EXPECT_DOUBLE_EQ(price_mc(p).value, arithmetic.value);
    for (auto avg : {Average::Arithmetic, Average::Geometric}) {
        p.avg = avg;
        p.payoff = Payoff::FloatingStrike;
        EXPECT_DOUBLE_EQ(price_mc(p).value, 0.0);
    }
}

TEST(Asian, ControlUsesEveryFixingDate) {
    McParams p{106, 103, .04, .015, .32, 1.7, 64, 123, 7};
    // Build the covariance matrix sum instead of using a closed sum of squares.
    const double n = p.num_steps;
    double mean = 0, variance = 0;
    for (int i = 1; i <= p.num_steps; ++i) {
        const double ti = i * p.time / n;
        mean += (std::log(p.spot) + (p.rate - p.dividend - .5 * p.vol * p.vol) * ti) / n;
        for (int j = 1; j <= p.num_steps; ++j)
            variance += p.vol * p.vol * std::min(ti, j * p.time / n) / (n * n);
    }
    auto cdf = [](double x) { return .5 * std::erfc(-x / std::sqrt(2.0)); };
    const double z = (mean - std::log(p.strike)) / std::sqrt(variance);
    const double exact = std::exp(-p.rate * p.time) *
                         (std::exp(mean + .5 * variance) * cdf(z + std::sqrt(variance)) - p.strike * cdf(z));

    for (bool paired : {false, true}) {
        p.antithetic = paired;
        p.avg = Average::Arithmetic;
        p.use_geometric_cv = true;
        const auto controlled = price_mc(p);
        p.use_geometric_cv = false;
        const auto arithmetic = price_mc(p);
        p.avg = Average::Geometric;
        const auto geometric = price_mc(p);
        EXPECT_GT(arithmetic.value, geometric.value);
        // Identical random paths eliminate sampling uncertainty from this identity.
        EXPECT_NEAR(controlled.value - arithmetic.value + geometric.value, exact, 2e-12);
    }
}

TEST(Asian, TwoFixingsOnTheSameRandomPath) {
    // The half-year run shares its first draw with the two-step run. A zero
    // strike and no discount let us recover both fixings from their mean.
    for (auto seed : {17u, 42u, 131u}) {
        McParams p{100, 0, 0, 0, .24, .5, 1, seed, 1, false, false};
        const double first = price_mc(p).value;
        p.num_steps = 2;
        p.time = 1;
        const double arithmetic = price_mc(p).value;
        const double last = 2 * arithmetic - first;
        const double geometric = std::sqrt(first * last);

        p.avg = Average::Geometric;
        EXPECT_NEAR(price_mc(p).value, geometric, 1e-12);
        p.payoff = Payoff::FloatingStrike;
        EXPECT_NEAR(price_mc(p).value, std::max(last - geometric, 0.0), 1e-12);
        p.avg = Average::Arithmetic;
        EXPECT_NEAR(price_mc(p).value, std::max(last - arithmetic, 0.0), 1e-12);
    }
}

TEST(Asian, TwoDeterministicFixingsDistinguishBothPayoffs) {
    McParams p{100, 100, 2 * std::log(1.25), 0, 0, 1, 4, 17, 2};
    // The path starts at 100, then visits 125 and 156.25. Only these last two prices count.
    for (auto avg : {Average::Arithmetic, Average::Geometric}) {
        const double mean = avg == Average::Arithmetic ? 140.625 : std::sqrt(125.0 * 156.25);
        p.avg = avg;
        p.payoff = Payoff::FixedStrike;
        for (bool cv : {false, true}) {
            p.use_geometric_cv = cv;
            EXPECT_NEAR(price_mc(p).value, .64 * (mean - 100), 1e-12);
        }
        p.payoff = Payoff::FloatingStrike;
        EXPECT_NEAR(price_mc(p).value, .64 * (156.25 - mean), 1e-12);
    }
    p.rate = 0;
    p.dividend = .1;
    EXPECT_DOUBLE_EQ(price_mc(p).value, 0.0);
}

TEST(Asian, ExpiryAndInvalidGrids) {
    McParams p{100, 90, .03, .02, .2, 0, 4, 17, 3};
    EXPECT_DOUBLE_EQ(price_mc(p).value, 10.0);
    p.num_steps = 0;
    EXPECT_THROW(price_mc(p), std::invalid_argument);
    p.num_steps = 3;
    p.num_paths = 0;
    EXPECT_THROW(price_mc(p), std::invalid_argument);
}

TEST(Asian, SobolAndSingleSampleUncertainty) {
    McParams p{100, 100, 0, 0, .2, 1, 4096, 2025, 64};
    p.qmc = Qmc::Sobol;
    const auto first = price_mc(p);
    // Convexity bounds this call between the geometric-average price and the
    // average of European call prices, each no larger than the final call.
    const double sigma = .2 * std::sqrt(65. * 129 / (6 * 64 * 64));
    const double mu = -.02 * 65 / 128.;
    const auto cdf = [](double z) { return .5 * std::erfc(-z / std::sqrt(2.)); };
    const double geo = 100 * (std::exp(mu + .5 * sigma * sigma) * cdf(mu / sigma + sigma) - cdf(mu / sigma));
    EXPECT_GE(first.value, geo);
    EXPECT_LT(first.value, 100 * std::erf(.1 / std::sqrt(2.)));
    EXPECT_TRUE(std::isnan(first.std_error) && std::isnan(first.ci_low) && std::isnan(first.ci_high));
    p.qmc = Qmc::SobolScrambled;
    EXPECT_NE(price_mc(p).value, first.value);
    p.num_steps = 65;
    EXPECT_THROW(price_mc(p), std::invalid_argument);
    p.num_steps = 2;
    p.qmc = Qmc::None;
    p.num_paths = 1;
    EXPECT_TRUE(std::isnan(price_mc(p).std_error));
    p.num_steps = 1;
    EXPECT_EQ(price_mc(p).std_error, 0);
}

TEST(Asian, TimeValueBelowOneTick) {
    McParams p{1e16, 1e16 + 2, 0, 0, 1e-17, 1, 64, 17, 1};
    // One fixing cancels the pathwise control exactly. The earlier price was -1 with zero error.
    const auto controlled = price_mc(p);
    EXPECT_EQ(controlled.std_error, 0);
    EXPECT_NEAR(controlled.value, 1.3700124947296747e-91, 3e-103);
    p.strike = p.spot;
    const double fair = p.spot * std::erf(p.vol / std::sqrt(8.0));
    EXPECT_NEAR(price_mc(p).value, fair, 2e-15);
    p.use_geometric_cv = false;
    p.num_paths = 8192;
    for (auto avg : {Average::Arithmetic, Average::Geometric}) {
        p.avg = avg;
        const auto sample = price_mc(p);
        EXPECT_GT(sample.std_error, 0);
        EXPECT_NEAR(sample.value, fair, 5 * sample.std_error);
        // Two equally spaced fixings. To first order their volatility is sqrt(5/8) of spot's.
        p.num_steps = 2;
        const auto two = price_mc(p);
        EXPECT_GT(two.std_error, 0);
        EXPECT_NEAR(two.value, std::sqrt(.625) * fair, 5 * two.std_error);
        p.payoff = Payoff::FloatingStrike;
        const auto floating = price_mc(p);
        EXPECT_GT(floating.std_error, 0);
        EXPECT_NEAR(floating.value, fair / std::sqrt(8.), 5 * floating.std_error);
        p.num_steps = 1;
        p.payoff = Payoff::FixedStrike;
    }
}
