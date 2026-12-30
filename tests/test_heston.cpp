#include <gtest/gtest.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <stdexcept>

#include "quant/black_scholes.hpp"
#include "quant/heston.hpp"
#include "quant/math.hpp"

namespace {

quant::heston::McParams make_mc_params(const quant::heston::MarketParams& mkt, const quant::heston::Params& h,
                                       std::uint64_t paths, std::uint64_t seed, int steps) {
    quant::heston::McParams mc{mkt, h, paths, seed, steps, true};
    mc.rng = quant::rng::Mode::Counter;
    mc.scheme = quant::heston::McParams::Scheme::QE;
    return mc;
}

void expect_mc_within_ci(const quant::heston::McResult& mc, double reference,
                         double z_threshold = quant::math::kZ95) {
    ASSERT_TRUE(std::isfinite(mc.price));
    ASSERT_TRUE(std::isfinite(mc.std_error));
    ASSERT_GT(mc.std_error, 0.0);
    const double diff = std::abs(mc.price - reference);
    EXPECT_LE(diff, z_threshold * mc.std_error);
}

} // namespace

TEST(HestonMc, OneStepPriceAndSamplingErrorUnderBothVarianceLaws) {
    // For one year at v0 = theta the mean integrated variance equals theta.
    // Independently evaluate the ordinary noncentral-square and exponential
    // MGFs. Rebuild the discounted samples and their two-pass standard error.
    const quant::heston::MarketParams mkt{100.0, 80.0, 0.01, 0.0, 1.0};
    for (double sigma : {0.2, 0.5}) {
        const quant::heston::Params h{1.5, 0.04, sigma, -0.5, 0.04};
        auto mc = make_mc_params(mkt, h, 64, 2025, 1);
        const double s2 = h.theta * sigma * sigma * (1 - std::exp(-2 * h.kappa)) / (2 * h.kappa);
        const double psi = s2 / (h.theta * h.theta);
        const bool exponential = psi > 1.5;
        EXPECT_EQ(exponential, sigma == 0.5);
        const double k2 = h.rho / sigma + 0.5 * (h.kappa * h.rho / sigma - 0.5);
        const double weight = 0.5 * (1 - h.rho * h.rho);
        const double a = k2 + 0.5 * weight;
        const double mass = 2 / (1 + psi);
        const double beta = mass / h.theta;
        const double b2 = exponential ? 0 : 2 / psi - 1 + std::sqrt((2 / psi) * (2 / psi - 1));
        const double c = h.theta / (1 + b2);
        const double d = 1 - 2 * a * c;
        const double mgf =
            exponential ? 1 - mass + mass * beta / (beta - a) : std::exp(a * c * b2 / d) / std::sqrt(d);
        auto sample = [&](std::uint64_t path, double sign) {
            const double u0 = quant::rng::uniform(mc.seed, path, 0, 2, 0);
            const double u = sign > 0 ? u0 : 1 - u0;
            const double z = sign * quant::rng::normal(mc.seed, path, 0, 0, 0);
            const double z_perp = sign * quant::rng::normal(mc.seed, path, 0, 1, 0);
            const double v = exponential ? std::max(0.0, -std::log((1 - u) / mass) / beta)
                                         : c * std::pow(std::sqrt(b2) + z, 2);
            const double residual = weight * (h.v0 + v);
            const double forward = mkt.spot * std::exp(mkt.rate - mkt.dividend);
            const double terminal =
                forward * std::exp(a * v - residual / 2 + std::sqrt(residual) * z_perp) / mgf;
            return std::exp(-mkt.rate) * std::max(terminal - mkt.strike, 0.0);
        };
        for (bool paired : {false, true}) {
            mc.antithetic = paired;
            std::array<double, 64> values{};
            double mean = 0, sum_sq = 0;
            for (std::size_t path = 0; path < values.size(); ++path) {
                const double first = sample(path, 1);
                values[path] = paired ? (first + sample(path, -1)) / 2 : first;
                mean += values[path] / values.size();
            }
            for (double value : values)
                sum_sq += (value - mean) * (value - mean);
            const auto result = quant::heston::call_qe_mc(mc);
            EXPECT_NEAR(result.price, mean, 1e-10);
            EXPECT_NEAR(result.std_error, std::sqrt(sum_sq / (64 * 63)), 1e-11);
        }
    }
}

TEST(HestonMc, RejectsUnsafeTailBeforeSampling) {
    // The first grid needs an exponential MGF above its convergence limit.
    auto mc = make_mc_params({100, 100, 0.01, 0, 4}, {0.30, 0.01, 0.33, 0.90, 0.49}, 64, 2025, 1);
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::domain_error);
    const double analytic = quant::heston::call_analytic(mc.mkt, mc.h);
    EXPECT_TRUE(std::isfinite(analytic));
    EXPECT_GT(analytic, 100 - 100 * std::exp(-0.04));
    EXPECT_LT(analytic, 100);
    mc.num_steps = 64;
    EXPECT_TRUE(std::isfinite(quant::heston::call_qe_mc(mc).std_error));

    // In the quadratic branch below, A=1/4 and the second moment needs
    // 2c*(2A) < 1. Here c = 4 - sqrt(8), outside that range.
    mc = make_mc_params({100, 100, 0, 0, 1}, {0, 0, 2, 1, 4}, 64, 2025, 1);
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::domain_error);
    mc.h.sigma = 4; // At unit correlation this step would remove all stock risk.
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::domain_error);
    mc.h = {0, 0, 1, 0.75, 1};
    EXPECT_TRUE(std::isfinite(quant::heston::call_qe_mc(mc).price));

    // Every single step passes when rho=0, sigma=1 and dt=1. The next
    // step adds 7/6 to the initial MGF argument 1/2. With v0=0.2 the
    // exponential tail has mean 0.6, exactly the pole at argument 5/3.
    mc = make_mc_params({100, 100, 0, 0, 2}, {0, 0, 1, 0, 0.2}, 64, 2025, 2);
    for (double v0 : {0.2, 0.21}) {
        mc.h.v0 = v0;
        EXPECT_THROW(quant::heston::call_qe_mc(mc), std::domain_error);
    }
    mc.h.v0 = 0.19;
    EXPECT_TRUE(std::isfinite(quant::heston::call_qe_mc(mc).price));
    // A nonzero chance of an unsafe later variance is enough to reject,
    // even when the first step starts in the safe quadratic region.
    mc = make_mc_params({100, 100, 0, 0, 2}, {0, 0, 1, 0.75, 1}, 2, 17, 2);
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::domain_error);
}

TEST(HestonMc, EnclosesTheBranchSwitchAndAccumulatedMomentGrowth) {
    // The nearest binary64 value below 2/3 has a reciprocal strictly above
    // 1.5, although double division rounds it back to 1.5. The exponential
    // scale puts the second moment beyond its pole.
    auto mc = make_mc_params({100, 100, 0, 0, 1}, {0, 0, 1, 0.5, 0.6666666666666666}, 2, 2025, 1);
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::domain_error);
    mc.h.v0 = 0.67;
    EXPECT_TRUE(std::isfinite(quant::heston::call_qe_mc(mc).price));

    // Let d = sigma²/(2n²). Here t starts at d and evolves by
    // t -> 2d + t/(1-t/2). With exact binary inputs the final product
    // t*(1 + n*v0/sigma²)/2 exceeds 1 by 2.06e-13. Rounding just the
    // final comparison misses error amplified by the earlier steps.
    mc = make_mc_params({100, 100, 0, 0, 1}, {0, 0, 2.2169767523866293, 0, 0.009890668449925}, 2, 2025, 256);
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::domain_error);
    mc.h.v0 = 0.0098;
    EXPECT_TRUE(std::isfinite(quant::heston::call_qe_mc(mc).price));
}

TEST(HestonMc, DeterministicVarianceAndExpiry) {
    const quant::heston::MarketParams m{100, 100, 0.02, 0.01, 1};
    auto mc = make_mc_params(m, {1.5, 0.04, 0, 1, 0.09}, 64, 2025, 4);
    const double variance = 0.04 + 0.05 * (1 - std::exp(-1.5)) / 1.5;
    const double ref = quant::bs::call_price(100, 100, 0.02, 0.01, std::sqrt(variance), 1);
    for (double rho : {-1.0, 0.0, 1.0}) {
        mc.h.rho = rho;
        const auto result = quant::heston::call_qe_mc(mc);
        EXPECT_NEAR(result.price, ref, 1e-12);
        EXPECT_EQ(result.std_error, 0);
        mc.h.sigma = 1e-12;
        EXPECT_NEAR(quant::heston::call_analytic(m, mc.h), ref, 1e-7);
        mc.h.sigma = 0;
    }
    mc.h = {0, 0.04, 0.5, -1, 0};
    const auto zero = quant::heston::call_qe_mc(mc);
    EXPECT_NEAR(zero.price, 100 * (std::exp(-0.01) - std::exp(-0.02)), 1e-12);
    EXPECT_EQ(zero.std_error, 0);
    mc.mkt.time = 0;
    mc.mkt.strike = 95;
    EXPECT_EQ(quant::heston::call_qe_mc(mc).price, 5);
    EXPECT_EQ(quant::heston::call_analytic(mc.mkt, mc.h), 5);
}

TEST(HestonMc, RejectsInvalidInputsAndNonfiniteResults) {
    const auto valid = make_mc_params({100, 100, 0.01, 0, 1}, {1.5, 0.04, 0.5, -0.5, 0.04}, 64, 2025, 1);
    auto mc = valid;
    mc.num_paths = 1;
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::invalid_argument);
    mc = valid;
    mc.num_steps = 0;
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::invalid_argument);
    mc = valid;
    mc.h.rho = 1.01;
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::invalid_argument);
    mc = valid;
    mc.h.v0 = std::numeric_limits<double>::quiet_NaN();
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::invalid_argument);
    mc = valid;
    mc.mkt.spot = 1e200;
    EXPECT_THROW(quant::heston::call_qe_mc(mc), std::overflow_error);
}

// QuantLib 1.42.1 with flat continuous curves and Actual/365 Fixed.
// Adaptive integration and exponential fitting agree to the last digit
// shown in these three short-dated prices.
TEST(HestonAnalytic, ShortMaturitiesPreserveStrikeOrder) {
    const quant::heston::Params calm{3.25, .0196, .19, -.23, .0144};
    const quant::heston::MarketParams day{100, 100, .021, .018, 1. / 365};
    EXPECT_NEAR(quant::heston::call_analytic(day, calm), .251104832464, 1e-10);

    const quant::heston::Params h{2.1, .0529, .38, -.55, .0324};
    auto m = quant::heston::MarketParams{100, 106, .0375, .0125, 7. / 365};
    const double lower = quant::heston::call_analytic(m, h);
    m.strike = 108;
    const double higher = quant::heston::call_analytic(m, h);
    EXPECT_NEAR(lower, .004485188185, 1e-10);
    EXPECT_NEAR(higher, .000202124674, 1e-10);
    EXPECT_GT(lower, higher);

    // A width-only local error allocation could subdivide indefinitely
    // near u=0 for an ordinary long-dated call.
    EXPECT_NEAR(
        quant::heston::call_analytic({100, 135, .028, .007, 357. / 365}, {.85, .0625, .72, -.78, .0484}),
        .106544558615, 1e-10);
}

TEST(HestonAnalytic, DistinguishesPriceBoundsFromImpliedVolatility) {
    const quant::heston::Params h{1.5, 0.04, 0.5, -0.5, 0.04};
    // At 10,000 the reference engines themselves disagree near zero.
    // Test the absolute price and bounds, not a relative tail precision.
    for (const auto& [strike, expected] :
         std::array<std::array<double, 2>, 3>{{{300., 1.518240245e-5}, {750., 1.63961e-10}, {10000., 0.}}}) {
        const quant::heston::MarketParams m{100, strike, 0, 0, 1};
        const double call = quant::heston::call_analytic(m, h);
        EXPECT_GE(call, 0);
        EXPECT_NEAR(call, expected, 1e-11);
        EXPECT_NEAR(quant::heston::put_analytic(m, h), strike - 100 + call, 1e-11);
        if (strike == 10000.)
            EXPECT_THROW(quant::heston::call_metrics(m, h), std::domain_error);
    }
}

TEST(HestonAnalytic, UnitCorrelationAndLimitingCases) {
    const quant::heston::MarketParams m{1, 1, 0, 0, 1};
    // If rho=1 and kappa=sigma/2 then log(S_T)=(V_T-v0)/sigma
    // for this market and theta=0. Use the CIR transform directly.
    const quant::heston::Params h{.2, 0, .4, 1, .04};
    const double u = 1e6;
    const std::complex<double> p(0, u / h.sigma);
    const double decay = std::exp(-h.kappa);
    const auto denominator = 1. - p * (.5 * h.sigma * h.sigma * (1 - decay) / h.kappa);
    const auto exact = std::exp(-p * h.v0 + p * h.v0 * decay / denominator);
    const auto cf = quant::heston::characteristic_function(u, m, h);
    EXPECT_LT(std::abs(cf - exact), 1e-9);
    // A point mass at zero variance prevents the absolute tail from
    // decaying quickly enough to finish this price within the work cap.
    EXPECT_THROW(quant::heston::call_analytic(m, h), std::domain_error);
    // Independent probability integrals on the real axis near both endpoints.
    EXPECT_NEAR(quant::heston::call_analytic({1, .95, 0, 0, 1}, {2, .04, .5, -.99999999, .04}),
                .102251344460376, 1e-10);
    EXPECT_NEAR(quant::heston::call_analytic({1, 1.05, 0, 0, 1}, {2, .04, .5, .99999999, .04}),
                .060786321710146, 1e-10);
}

// QuantLib 1.42.1, AnalyticHestonEngine(model, 1e-11, 100000), Actual/360.
// Use flat continuous rates and an expiry exactly 360*T days away. The
// process takes v0, kappa, theta, sigma and rho after the curves and spot.
TEST(HestonMc, StandardParametersAgainstRiccatiReference) {
    const quant::heston::Params h{1.5, 0.04, 0.5, -0.5, 0.04};
    const quant::heston::MarketParams mkt{100.0, 100.0, 0.01, 0.0, 1.0};
    const double reference = 7.6884163001;
    const auto mc_params = make_mc_params(mkt, h, 120000, 2025, 96);
    const auto mc = quant::heston::call_qe_mc(mc_params);
    EXPECT_GT(mc.price, 0.0);
    expect_mc_within_ci(mc, reference);
}

TEST(HestonMc, NearFellerBoundaryStable) {
    const quant::heston::Params h{0.5, 0.04, 0.2, -0.3, 0.04};
    const quant::heston::MarketParams mkt{120.0, 110.0, 0.015, 0.005, 2.0};
    const double reference = 19.4087676207;
    const auto mc_params = make_mc_params(mkt, h, 180000, 314159, 128);
    const auto mc = quant::heston::call_qe_mc(mc_params);
    EXPECT_GT(mc.price, 0.0);
    expect_mc_within_ci(mc, reference);
}

TEST(HestonMc, HighCorrelationScenario) {
    const quant::heston::Params h{1.2, 0.03, 0.4, 0.85, 0.05};
    const quant::heston::MarketParams mkt{90.0, 80.0, 0.02, 0.0, 1.5};
    const double reference = 14.0605519974;
    const auto mc_params = make_mc_params(mkt, h, 180000, 424242, 120);
    const auto mc = quant::heston::call_qe_mc(mc_params);
    EXPECT_GT(mc.price, 0.0);
    expect_mc_within_ci(mc, reference);
}

TEST(HestonAnalytic, CharacteristicFunctionUnitValueAtZero) {
    const quant::heston::Params h{1.1, 0.04, 0.5, -0.3, 0.035};
    const quant::heston::MarketParams mkt{100.0, 100.0, 0.01, 0.0, 1.0};
    const auto phi0 = quant::heston::characteristic_function(0.0, mkt, h);
    EXPECT_NEAR(std::real(phi0), 1.0, 1e-12);
    EXPECT_NEAR(std::imag(phi0), 0.0, 1e-12);
}

TEST(HestonAnalytic, ImpliedVolMatchesAnalyticPrice) {
    const quant::heston::Params h{1.5, 0.04, 0.6, -0.45, 0.04};
    const quant::heston::MarketParams mkt{100.0, 95.0, 0.015, 0.005, 0.75};
    const double heston_price = quant::heston::call_analytic(mkt, h);
    const double iv = quant::heston::implied_vol_call(mkt, h);
    ASSERT_GT(iv, 0.0);
    const double bs_price = quant::bs::call_price(mkt.spot, mkt.strike, mkt.rate, mkt.dividend, iv, mkt.time);
    EXPECT_NEAR(bs_price, heston_price, 1e-8);
}

TEST(HestonAnalytic, PutMatchesDiscountedParityAcrossRepresentativeMarkets) {
    const quant::heston::Params h{1.5, 0.04, 0.6, -0.45, 0.04};
    const std::array<quant::heston::MarketParams, 5> markets{{
        {100.0, 80.0, 0.015, 0.005, 0.25},
        {100.0, 100.0, 0.0, 0.0, 1.0},
        {100.0, 120.0, -0.005, 0.01, 2.0},
        {75.0, 100.0, 0.03, 0.0, 0.5},
        {125.0, 90.0, 0.01, 0.02, 1.5},
    }};
    for (const auto& market : markets) {
        const double call = quant::heston::call_analytic(market, h);
        const double put = quant::heston::put_analytic(market, h);
        const double discounted_spot = market.spot * std::exp(-market.dividend * market.time);
        const double discounted_strike = market.strike * std::exp(-market.rate * market.time);
        EXPECT_TRUE(std::isfinite(put));
        EXPECT_GE(put, std::max(discounted_strike - discounted_spot, 0.0) - 1e-12);
        EXPECT_NEAR(put, call - discounted_spot + discounted_strike, 1e-12);
    }
}
