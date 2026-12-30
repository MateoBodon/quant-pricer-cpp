#include <cmath>
#include <gtest/gtest.h>
#include <limits>
#include <stdexcept>

#include "quant/barrier.hpp"
#include "quant/black_scholes.hpp"
#include "quant/bs_barrier.hpp"
#include "quant/mc.hpp"
#include "quant/mc_barrier.hpp"
#include "quant/pde_barrier.hpp"

using namespace quant;

TEST(Barrier, ReinerRubinsteinParity) {
    BarrierSpec down_out{BarrierType::DownOut, 90.0, 0.0};
    BarrierSpec down_in{BarrierType::DownIn, 90.0, 0.0};

    const double S = 100.0;
    const double K = 95.0;
    const double r = 0.02;
    const double q = 0.0;
    const double sigma = 0.20;
    const double T = 1.0;

    const double vanilla = bs::call_price(S, K, r, q, sigma, T);
    const double out_price = bs::reiner_rubinstein_price(OptionType::Call, down_out, S, K, r, q, sigma, T);
    const double in_price = bs::reiner_rubinstein_price(OptionType::Call, down_in, S, K, r, q, sigma, T);

    EXPECT_NEAR(in_price + out_price, vanilla, 1e-8);
}

TEST(Barrier, MonteCarloMatchesAnalyticWithinError) {
    BarrierSpec spec{BarrierType::DownOut, 90.0, 0.0};

    mc::McParams params{
        .spot = 100.0,
        .strike = 95.0,
        .rate = 0.02,
        .dividend = 0.0,
        .vol = 0.20,
        .time = 1.0,
        .num_paths = 120000,
        .seed = 123456789ULL,
        .antithetic = true,
        .control_variate = false,
        .qmc = mc::McParams::Qmc::None,
        .bridge = mc::McParams::Bridge::BrownianBridge,
        .num_steps = 32,
    };

    const double analytic =
        bs::reiner_rubinstein_price(OptionType::Call, spec, params.spot, params.strike, params.rate,
                                    params.dividend, params.vol, params.time);
    auto res = mc::price_barrier_option(params, params.strike, OptionType::Call, spec);
    EXPECT_LE(std::abs(res.estimate.value - analytic), 3.0 * res.estimate.std_error);
}

TEST(Barrier, PdeMatchesAnalytic) {
    BarrierSpec spec{BarrierType::UpOut, 120.0, 0.0};
    quant::pde::BarrierPdeParams params{};
    params.spot = 100.0;
    params.strike = 105.0;
    params.rate = 0.02;
    params.dividend = 0.0;
    params.vol = 0.25;
    params.time = 1.0;
    params.barrier = spec;
    params.grid = quant::pde::GridSpec{201, 200, 4.0};

    const double analytic =
        bs::reiner_rubinstein_price(OptionType::Put, spec, params.spot, params.strike, params.rate,
                                    params.dividend, params.vol, params.time);
    const double pde_price = quant::pde::price_barrier_crank_nicolson(params, OptionType::Put);
    EXPECT_NEAR(pde_price, analytic, 1e-3);
}

namespace {

using pde::BarrierPdeParams;
using pde::price_barrier_crank_nicolson;
using pde::price_barrier_crank_nicolson_greeks;

double quote(const BarrierPdeParams& p, OptionType side, double bump = 0.) {
    return bs::reiner_rubinstein_price(side, p.barrier, p.spot + bump, p.strike, p.rate, p.dividend, p.vol,
                                       p.time);
}

} // namespace

TEST(Barrier, OppositeHedgesOnTheSamePut) {
    BarrierPdeParams p{100, 105, .02, 0, .25, 1, {BarrierType::UpIn, 120}, {201, 200, 4}};
    // For S < B and K < B the knock-in put is (B/S)^m P(B²/S),
    // where m = 2(r-q)/sigma² - 1. Differentiate with B fixed.
    const double m = 2. * (p.rate - p.dividend) / (p.vol * p.vol) - 1.;
    const double H = p.barrier.B * p.barrier.B / p.spot;
    const double w = std::pow(p.barrier.B / p.spot, m);
    const double P = bs::put_price(H, p.strike, p.rate, p.dividend, p.vol, p.time);
    const double D = bs::delta_put(H, p.strike, p.rate, p.dividend, p.vol, p.time);
    const double G = bs::gamma(H, p.strike, p.rate, p.dividend, p.vol, p.time);
    const double target_delta = -w * (m * P + H * D) / p.spot;
    const double target_gamma =
        w * (m * (m + 1.) * P + 2. * (m + 1.) * H * D + H * H * G) / (p.spot * p.spot);
    const auto put = OptionType::Put;
    for (bool focus : {true, false}) {
        p.concentrate = focus;
        p.barrier.type = BarrierType::UpIn;
        const auto in = price_barrier_crank_nicolson_greeks(p, put);
        EXPECT_EQ(in.price, price_barrier_crank_nicolson(p, put));
        EXPECT_NEAR(in.price, w * P, .001);
        EXPECT_NEAR(in.delta, target_delta, 2e-5);
        EXPECT_NEAR(in.gamma, target_gamma, 5e-6);
        p.barrier.type = BarrierType::UpOut;
        const auto out = price_barrier_crank_nicolson_greeks(p, put);
        EXPECT_EQ(out.price, price_barrier_crank_nicolson(p, put));
        EXPECT_GT(in.delta, 0.);
        EXPECT_LT(out.delta, 0.);
        EXPECT_NEAR(in.price + out.price, bs::put_price(100, 105, .02, 0, .25, 1), 1e-12);
        EXPECT_NEAR(in.delta + out.delta, bs::delta_put(100, 105, .02, 0, .25, 1), 1e-12);
        EXPECT_NEAR(in.gamma + out.gamma, bs::gamma(100, 105, .02, 0, .25, 1), 1e-12);
    }
}

TEST(Barrier, OneSidedStencilsAndRebateTiming) {
    // The centered bumps below move spot only in the analytic reference.
    // The grid itself estimates the derivatives in a single solve per leg.
    for (auto p :
         {BarrierPdeParams{100, 100, 0, 0, .2, 1, {BarrierType::UpOut, 100.1, 3}, {401, 400, 4}},
          BarrierPdeParams{100, 100, 0, 0, .2, 1, {BarrierType::DownOut, 99.9, 3}, {401, 400, 4}},
          BarrierPdeParams{97.3, 101, .035, .012, .32, .65, {BarrierType::UpOut, 112.75, 3}, {401, 400, 4}},
          BarrierPdeParams{103.4, 99, .01, .035, .18, .25, {BarrierType::DownOut, 89.4, 3}, {401, 400, 4}}}) {
        const bool upper = p.barrier.B > p.spot;
        for (const auto side : {OptionType::Call, OptionType::Put}) {
            for (const bool in : {false, true}) {
                p.barrier.type = upper ? (in ? BarrierType::UpIn : BarrierType::UpOut)
                                       : (in ? BarrierType::DownIn : BarrierType::DownOut);
                SCOPED_TRACE(::testing::Message() << p.barrier.B << " " << int(side) << " " << in);
                const auto z = price_barrier_crank_nicolson_greeks(p, side);
                EXPECT_EQ(z.price, price_barrier_crank_nicolson(p, side));
                const double h = .01;
                const double a = quote(p, side, -2 * h), b = quote(p, side, -h), c = quote(p, side),
                             d = quote(p, side, h), e = quote(p, side, 2 * h);
                EXPECT_NEAR(z.price, c, .001);
                EXPECT_NEAR(z.delta, (a - 8 * b + 8 * d - e) / (12 * h), 3e-5);
                EXPECT_NEAR(z.gamma, (-a + 16 * b - 30 * c + 16 * d - e) / (12 * h * h), 1e-5);
            }
        }
    }
}

TEST(Barrier, HitAndMissAtZeroVolatilityAndExpiry) {
    BarrierPdeParams p{100, 90, .1, 0, 0, 1, {BarrierType::UpOut, 105, 3}, {3, 1, 4}};
    const auto call = OptionType::Call;
    auto check = [&](double price, double delta, double gamma) {
        const auto z = price_barrier_crank_nicolson_greeks(p, call);
        EXPECT_NEAR(quote(p, call), price, 1e-12);
        EXPECT_NEAR(z.price, price, 1e-12);
        EXPECT_NEAR(z.delta, delta, 1e-12);
        EXPECT_NEAR(z.gamma, gamma, 1e-12);
    };
    check(3. * 100 / 105, 3. / 105, 0);
    p.dividend = .05;
    check(3. * 10000 / (105 * 105), 600. / (105 * 105), 6. / (105 * 105));
    p.barrier.type = BarrierType::UpIn;
    check(100 * std::exp(-.05) - 90 * std::exp(-.1), std::exp(-.05), 0);
    p.barrier.B = 120;
    check(3 * std::exp(-.1), 0, 0);
    p.time = 0;
    check(3, 0, 0);
    p.barrier.B = 100;
    check(10, 1, 0);
    p.barrier.type = BarrierType::UpOut;
    check(3, 0, 0);
    p.vol = .2;
    p.time = 1;
    check(3, 0, 0);
    p.barrier.type = BarrierType::UpIn;
    check(bs::call_price(100, 90, .1, .05, .2, 1), bs::delta_call(100, 90, .1, .05, .2, 1),
          bs::gamma(100, 90, .1, .05, .2, 1));
}

TEST(Barrier, RebateIsIndependentOfStrike) {
    // The unit hit rebate integrates to 0.423647... even though one
    // factor in its closed form is exp(712.58), outside double range.
    BarrierPdeParams p{100, 120, .05, 0, .005, 3.56, {BarrierType::UpOut, 119.5, 1}, {801, 800, 4}};
    const auto call = OptionType::Call;
    EXPECT_NEAR(quote(p, call), .4236471230307787, 1e-13);
    for (const auto type : {BarrierType::UpIn, BarrierType::UpOut}) {
        p.barrier.type = type;
        const auto difference = [&](double strike) {
            p.strike = strike;
            p.barrier.rebate = 1.;
            const auto paid = price_barrier_crank_nicolson_greeks(p, call);
            p.barrier.rebate = 0.;
            const auto plain = price_barrier_crank_nicolson_greeks(p, call);
            return pde::BarrierPdeGreeksResult{paid.price - plain.price, paid.delta - plain.delta,
                                               paid.gamma - plain.gamma};
        };
        const auto cash = difference(120.);
        const auto thin = difference(119.4999);
        EXPECT_NEAR(thin.price, cash.price, 1e-11);
        EXPECT_NEAR(thin.delta, cash.delta, 1e-11);
        EXPECT_NEAR(thin.gamma, cash.gamma, 1e-11);
    }
}

TEST(Barrier, ShortExpiryHasANonemptyPayoff) {
    BarrierPdeParams p{100, 100, .02, 0, .2, 1e-5, {BarrierType::UpOut, 100.1}, {801, 800, 4}};
    const auto z = price_barrier_crank_nicolson_greeks(p, OptionType::Call);
    EXPECT_NEAR(quote(p, OptionType::Call), .013824338576, 1e-12);
    EXPECT_NEAR(z.price, .013824338576, 3e-6);
    EXPECT_NEAR(z.delta, .13753828, 1e-5);
    EXPECT_NEAR(z.gamma, -2.77528002, .002);
}

TEST(Barrier, PayoffVanishesAtTheBarrier) {
    // Independent integrals over the surviving interval. Decreasing
    // the strike gap by 100 should reduce the value by about 10^6.
    auto check = [](double barrier, double strike, double reference) {
        const bool up = barrier > 100;
        const auto side = up ? OptionType::Call : OptionType::Put;
        BarrierPdeParams p{
            100,          strike, .02, 0, .8, 5, {up ? BarrierType::UpOut : BarrierType::DownOut, barrier},
            {801, 800, 4}};
        EXPECT_NEAR(quote(p, side) / reference, 1., 1e-8);
        for (double width : {4., 8.}) {
            p.grid.s_max_mult = width;
            EXPECT_NEAR(price_barrier_crank_nicolson(p, side) / reference, 1., .001);
        }
    };
    check(110, 109.99, 1.11256726053349e-13);
    check(110, 109.9999, 1.11246869533348e-19);
    check(90, 90.01, 2.01740758061970e-13);
    check(90, 90.0001, 2.01762603157092e-19);
    // The lower put reaches its strike exactly at the barrier.
    BarrierPdeParams p{100, 90, .02, 0, .8, 5, {BarrierType::DownOut, 90}, {201, 200, 4}};
    EXPECT_EQ(quote(p, OptionType::Put), 0.);
    EXPECT_EQ(price_barrier_crank_nicolson(p, OptionType::Put), 0.);
    p.barrier.type = BarrierType::DownIn;
    EXPECT_EQ(quote(p, OptionType::Put), bs::put_price(100, 90, .02, 0, .8, 5));
}

TEST(Barrier, RejectsInvalidContractsAndGrids) {
    const auto put = OptionType::Put;
    BarrierPdeParams p{100, 105, .02, 0, .25, 1, {BarrierType::UpIn, 120}, {3, 1, 4}};
    const auto price = [&] { return price_barrier_crank_nicolson_greeks(p, put); };
    EXPECT_TRUE(std::isfinite(price().gamma));
    p.grid.num_space = 2;
    EXPECT_THROW(price(), std::invalid_argument);
    p.grid = {401, 400, 1};
    EXPECT_THROW(price(), std::invalid_argument);
    p.grid.s_max_mult = 4;
    for (double bad :
         {-1., std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
        p.barrier.rebate = bad;
        EXPECT_THROW(price(), std::invalid_argument);
        EXPECT_THROW(quote(p, put), std::invalid_argument);
    }
    p.barrier = {BarrierType::UpOut, 120, 1};
    p.rate = -.02;
    p.dividend = -.04;
    p.vol = .2;
    EXPECT_THROW(quote(p, put), std::domain_error);
    EXPECT_TRUE(std::isfinite(price().price));
    p.barrier.rebate = 0;
    EXPECT_TRUE(std::isfinite(quote(p, put)));
}

TEST(Barrier, KnockOutBeyondStrikeCannotPay) {
    // An up-and-out call must hit 110 to finish above 115. A down-and-out
    // put must hit 90 to finish below 85. Both are worthless on every path.
    mc::McParams p{.spot = 100.0,
                   .strike = 115.0,
                   .rate = 0.03,
                   .dividend = 0.01,
                   .vol = 0.20,
                   .time = 1.0,
                   .num_paths = 2048,
                   .seed = 17,
                   .num_steps = 4};
    const auto call =
        mc::price_barrier_option(p, p.strike, OptionType::Call, {BarrierType::UpOut, 110.0, 0.0});
    p.strike = 85.0;
    const auto put =
        mc::price_barrier_option(p, p.strike, OptionType::Put, {BarrierType::DownOut, 90.0, 0.0});
    EXPECT_EQ(call.estimate.value, 0.0);
    EXPECT_EQ(put.estimate.value, 0.0);
    EXPECT_EQ(call.estimate.std_error, 0.0);
    EXPECT_EQ(put.estimate.std_error, 0.0);
}

TEST(Barrier, DefaultKnockOutMatchesUnadjustedPayoff) {
    // With S0 = K and zero carry, applying K - ST on surviving paths
    // turns a call into a put. Keep this regression on the public defaults.
    const BarrierSpec spec{BarrierType::DownOut, 95.0, 0.0};
    mc::McParams p{.spot = 100.0,
                   .strike = 100.0,
                   .rate = 0.0,
                   .dividend = 0.0,
                   .vol = 0.20,
                   .time = 1.0,
                   .num_paths = 8192,
                   .seed = 17};
    const auto simulated = mc::price_barrier_option(p, p.strike, OptionType::Call, spec).estimate;
    p.control_variate = false;
    const auto plain = mc::price_barrier_option(p, p.strike, OptionType::Call, spec).estimate;
    const double analytic = bs::reiner_rubinstein_price(OptionType::Call, spec, p.spot, p.strike, p.rate,
                                                        p.dividend, p.vol, p.time);
    EXPECT_EQ(simulated.value, plain.value);
    EXPECT_EQ(simulated.std_error, plain.std_error);
    EXPECT_GT(simulated.std_error, 0.0);
    EXPECT_NEAR(simulated.value, analytic, 5.0 * simulated.std_error);
}

TEST(Barrier, InitialKnockInUsesSchedules) {
    // Once triggered, the option is vanilla. The two years have different
    // rates, yields and volatilities. Average variances, not volatilities.
    mc::McParams p{.spot = 100.0,
                   .strike = 100.0,
                   .rate = 0.0,
                   .dividend = 0.0,
                   .vol = 0.0,
                   .time = 2.0,
                   .num_paths = 128,
                   .seed = 17,
                   .num_steps = 4};
    p.rate_schedule = PiecewiseConstant{{1.0, 2.0}, {0.02, 0.08}};
    p.dividend_schedule = PiecewiseConstant{{1.0, 2.0}, {0.01, 0.03}};
    p.vol_schedule = PiecewiseConstant{{1.0, 2.0}, {0.10, 0.30}};
    const auto call =
        mc::price_barrier_option(p, p.strike, OptionType::Call, {BarrierType::UpIn, 100.0, 1.0}).estimate;
    const auto put =
        mc::price_barrier_option(p, p.strike, OptionType::Put, {BarrierType::DownIn, 100.0, 1.0}).estimate;
    EXPECT_NEAR(call.value, bs::call_price(100.0, 100.0, 0.05, 0.02, std::sqrt(0.05), 2.0), 1e-12);
    EXPECT_NEAR(put.value, bs::put_price(100.0, 100.0, 0.05, 0.02, std::sqrt(0.05), 2.0), 1e-12);
    EXPECT_EQ(call.std_error, 0.0);
    EXPECT_EQ(put.std_error, 0.0);
}

TEST(Barrier, KnockOutRebateDiscountsOnlyThroughCrossingStep) {
    mc::McParams p{.spot = 100.0,
                   .strike = 100.0,
                   .rate = -0.02,
                   .dividend = 0.0,
                   .vol = 0.0,
                   .time = 1.0,
                   .num_paths = 64,
                   .seed = 17,
                   .num_steps = 4};
    p.rate_schedule = PiecewiseConstant{{0.5, 1.0}, {0.02, 0.08}};
    // S(t) = 100 exp(integral of r). The first two steps end below
    // 102. The third ends at 100 exp(0.03), above the barrier.
    const auto rebate = [&](double level) {
        return mc::price_barrier_option(p, p.strike, OptionType::Call, {BarrierType::UpOut, level, 3.0})
            .estimate;
    };
    EXPECT_EQ(rebate(100.0).value, 3.0);
    EXPECT_NEAR(rebate(102.0).value, 3.0 * std::exp(-0.03), 1e-12);
    EXPECT_EQ(rebate(102.0).std_error, 0.0);
    EXPECT_NEAR(rebate(104.0).value, 3.0 * std::exp(-0.05), 1e-12);
}

TEST(Barrier, DeterministicTouchAndExpiry) {
    const BarrierSpec down{BarrierType::DownOut, 95, 0};
    mc::McParams p{100, 90, 0, .05129329438755054, 0, 1, 64, 2025};
    for (int n : {1, 7, 8, 32, 128}) {
        p.num_steps = n;
        p.rate_schedule.reset();
        const auto price = [&]() { return mc::price_barrier_option(p, 90, OptionType::Call, down).estimate; };
        EXPECT_EQ(price().value, 0);
        p.rate_schedule = PiecewiseConstant{{.5, 1}, {0, 0}};
        EXPECT_EQ(price().value, 0);
        EXPECT_EQ(price().std_error, 0);
    }
    p.num_steps = 32;
    p.num_paths = 1;
    p.qmc = mc::McParams::Qmc::Sobol;
    EXPECT_EQ(mc::price_barrier_option(p, 90, OptionType::Call, down).estimate.std_error, 0);
    p.dividend = .051;
    EXPECT_GT(mc::price_barrier_option(p, 90, OptionType::Call, down).estimate.value, 5);
    p.time = 0;
    p.bridge = mc::McParams::Bridge::BrownianBridge;
    EXPECT_EQ(mc::price_barrier_option(p, 90, OptionType::Call, down).estimate.value, 10);
    const BarrierSpec inactive{BarrierType::DownIn, 95, 3};
    EXPECT_EQ(mc::price_barrier_option(p, 90, OptionType::Call, inactive).estimate.value, 3);
}

TEST(Barrier, TwoSobolCoordinatesPerStep) {
    const BarrierSpec down{BarrierType::DownOut, 95, 0};
    mc::McParams p{100, 100, 0, 0, .2, 1, 4096, 2025};
    p.qmc = mc::McParams::Qmc::Sobol;
    p.bridge = mc::McParams::Bridge::BrownianBridge;
    p.num_steps = 32;
    auto run = [&]() { return mc::price_barrier_option(p, 100, OptionType::Call, down).estimate; };
    const auto v = run();
    const double analytic = bs::reiner_rubinstein_price(OptionType::Call, down, 100, 100, 0, 0, .2, 1);
    EXPECT_NEAR(v.value, analytic, .4);
    EXPECT_TRUE(std::isnan(v.std_error) && std::isnan(v.ci_low) && std::isnan(v.ci_high));
    p.num_steps = 33;
    EXPECT_THROW(run(), std::invalid_argument);
    p.num_steps = 1;
    auto invalid = down;
    invalid.B = std::numeric_limits<double>::quiet_NaN();
    EXPECT_THROW(mc::price_barrier_option(p, 100, OptionType::Call, invalid), std::invalid_argument);
    p.num_paths = 0;
    EXPECT_THROW(run(), std::invalid_argument);
}

TEST(Barrier, ActivatedCallCanHaveInfiniteForwardAndFinitePresentValue) {
    mc::McParams p{100, 100, 706, 0, 0, 1, 2, 7};
    const auto call = [&] {
        return mc::price_barrier_option(p, p.strike, OptionType::Call, {BarrierType::UpIn, p.spot}).estimate;
    };
    EXPECT_DOUBLE_EQ(call().value, 100);
    p.rate = 800;
    EXPECT_DOUBLE_EQ(call().value, 100);
    p.rate = .1;
    p.time = 10;
    p.spot = p.strike = 1e308;
    EXPECT_DOUBLE_EQ(call().value, 1e308 * (1 - std::exp(-1.0)));
    p.dividend = -1;
    EXPECT_THROW(call(), std::overflow_error);
    p.vol = .2;
    EXPECT_THROW(call(), std::overflow_error);
}

TEST(Barrier, TimeValueBelowOneTick) {
    mc::McParams p{100, 100, 0, 0, 1e-17, 1, 4096, 17, true, false};
    const auto vanilla = mc::price_european_call(p).estimate;
    // No finite shock from this stream can reach a barrier 20 units below spot.
    for (const auto side : {OptionType::Call, OptionType::Put}) {
        const auto b = mc::price_barrier_option(p, p.strike, side, {BarrierType::DownOut, 80.}).estimate;
        EXPECT_GT(b.std_error, 0);
        EXPECT_NEAR(b.value, vanilla.value, 2e-29);
        EXPECT_NEAR(b.std_error, vanilla.std_error, 2e-30);
        const auto active = mc::price_barrier_option(p, p.strike, side, {BarrierType::UpIn, 100.}).estimate;
        EXPECT_NEAR(active.value, 100 * std::erf(p.vol / std::sqrt(8.0)), 1e-29);
    }
}
