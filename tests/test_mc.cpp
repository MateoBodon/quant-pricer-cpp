#include "quant/black_scholes.hpp"
#include "quant/mc.hpp"
#include "quant/pde.hpp"
#include "quant/qmc/sobol.hpp"
#include <array>
#include <gtest/gtest.h>
#include <limits>
#include <stdexcept>

using namespace quant;

TEST(MonteCarloFast, PriceCloseToBS) {
    mc::McParams mp{.spot = 100.0,
                    .strike = 100.0,
                    .rate = 0.03,
                    .dividend = 0.0,
                    .vol = 0.2,
                    .time = 1.0,
                    .num_paths = 8000,
                    .seed = 42,
                    .antithetic = true,
                    .control_variate = true};
    auto res = mc::price_european_call(mp);
    double bs_price = bs::call_price(mp.spot, mp.strike, mp.rate, mp.dividend, mp.vol, mp.time);
    // Allow ~3 standard errors
    EXPECT_NEAR(res.estimate.value, bs_price, 6.0 * res.estimate.std_error);
}

TEST(MonteCarloSlow, PriceCloseToBS) {
    mc::McParams mp{.spot = 100.0,
                    .strike = 100.0,
                    .rate = 0.03,
                    .dividend = 0.0,
                    .vol = 0.2,
                    .time = 1.0,
                    .num_paths = 250000,
                    .seed = 42,
                    .antithetic = true,
                    .control_variate = true};
    auto res = mc::price_european_call(mp);
    double bs_price = bs::call_price(mp.spot, mp.strike, mp.rate, mp.dividend, mp.vol, mp.time);
    EXPECT_NEAR(res.estimate.value, bs_price, 3.0 * res.estimate.std_error);
}

TEST(MonteCarloFast, VarianceReductionWorks) {
    mc::McParams base{.spot = 100.0,
                      .strike = 105.0,
                      .rate = 0.03,
                      .dividend = 0.01,
                      .vol = 0.25,
                      .time = 0.75,
                      .num_paths = 8000,
                      .seed = 12345,
                      .antithetic = false,
                      .control_variate = false};

    auto naive = mc::price_european_call(base);

    auto anti = base;
    anti.antithetic = true;
    auto res_anti = mc::price_european_call(anti);
    auto cv = base;
    cv.control_variate = true;
    auto res_cv = mc::price_european_call(cv);
    auto both = base;
    both.antithetic = true;
    both.control_variate = true;
    auto res_both = mc::price_european_call(both);

    EXPECT_LT(res_anti.estimate.std_error, naive.estimate.std_error);
    EXPECT_LT(res_cv.estimate.std_error, naive.estimate.std_error);
    EXPECT_LT(res_both.estimate.std_error, res_anti.estimate.std_error);
    EXPECT_LT(res_both.estimate.std_error, res_cv.estimate.std_error);
}

TEST(MonteCarloSlow, GreeksCloseToAnalytic) {
    mc::McParams mp{
        .spot = 100.0,
        .strike = 100.0,
        .rate = 0.03,
        .dividend = 0.01,
        .vol = 0.2,
        .time = 1.0,
        .num_paths = 320000,
        .seed = 987654321ULL,
        .antithetic = true,
        .control_variate = false // control variate not used for Greeks here
    };
    auto g = mc::greeks_european_call(mp);
    double dc = bs::delta_call(mp.spot, mp.strike, mp.rate, mp.dividend, mp.vol, mp.time);
    double vg = bs::vega(mp.spot, mp.strike, mp.rate, mp.dividend, mp.vol, mp.time);
    double gm = bs::gamma(mp.spot, mp.strike, mp.rate, mp.dividend, mp.vol, mp.time);
    EXPECT_NEAR(g.delta.value, dc, 3.0 * g.delta.std_error);
    EXPECT_NEAR(g.vega.value, vg, 3.0 * g.vega.std_error);
    EXPECT_NEAR(g.gamma_lrm.value, gm, 3.0 * g.gamma_lrm.std_error);
}

TEST(MonteCarloSlow, GreeksAcrossMoneynessAndAntithetic) {
    mc::McParams base{.spot = 100.0,
                      .strike = 100.0,
                      .rate = 0.025,
                      .dividend = 0.01,
                      .vol = 0.22,
                      .time = 1.0,
                      .num_paths = 320000,
                      .seed = 246813579ULL,
                      .antithetic = true,
                      .control_variate = false};

    struct Scenario {
        const char* name;
        double spot;
        double strike;
        bool antithetic;
    };

    const std::array<Scenario, 3> scenarios{{
        {"ATM", 100.0, 100.0, true},
        {"ITM", 125.0, 100.0, false},
        {"OTM", 85.0, 100.0, true},
    }};

    constexpr double kSigmaFactor = 4.0;

    for (const auto& sc : scenarios) {
        SCOPED_TRACE(sc.name);
        auto params = base;
        params.spot = sc.spot;
        params.strike = sc.strike;
        params.antithetic = sc.antithetic;
        auto g = mc::greeks_european_call(params);
        const double delta_ref =
            bs::delta_call(params.spot, params.strike, params.rate, params.dividend, params.vol, params.time);
        const double vega_ref =
            bs::vega(params.spot, params.strike, params.rate, params.dividend, params.vol, params.time);
        const double gamma_ref =
            bs::gamma(params.spot, params.strike, params.rate, params.dividend, params.vol, params.time);

        EXPECT_NEAR(g.delta.value, delta_ref, kSigmaFactor * g.delta.std_error);
        EXPECT_NEAR(g.vega.value, vega_ref, kSigmaFactor * g.vega.std_error);
        EXPECT_NEAR(g.gamma_lrm.value, gamma_ref, kSigmaFactor * g.gamma_lrm.std_error);
        EXPECT_NEAR(g.gamma_mixed.value, gamma_ref, kSigmaFactor * g.gamma_mixed.std_error);
    }
}

TEST(MonteCarloSlow, ThetaCloseToPDE) {
    mc::McParams mp{.spot = 100.0,
                    .strike = 100.0,
                    .rate = 0.02,
                    .dividend = 0.01,
                    .vol = 0.2,
                    .time = 1.0,
                    .num_paths = 320000,
                    .seed = 13579ULL,
                    .antithetic = true,
                    .control_variate = false};
    auto g = mc::greeks_european_call(mp);

    // PDE theta reference (backward difference from price)
    quant::pde::PdeParams pp{.spot = mp.spot,
                             .strike = mp.strike,
                             .rate = mp.rate,
                             .dividend = mp.dividend,
                             .vol = mp.vol,
                             .time = mp.time,
                             .type = quant::OptionType::Call,
                             .grid = quant::pde::GridSpec{321, 320, 4.0, 2.0},
                             .log_space = true,
                             .upper_boundary = quant::pde::PdeParams::UpperBoundary::Neumann,
                             .compute_theta = true,
                             .use_rannacher = true};
    auto res = quant::pde::price_crank_nicolson(pp);
    ASSERT_TRUE(res.theta.has_value());
    double theta_ref = *res.theta;
    EXPECT_NEAR(g.theta.value, theta_ref, 5.0 * g.theta.std_error + std::abs(theta_ref) * 0.05);
}

TEST(MonteCarloSlow, GammaMixedVarianceLowerThanLR) {
    mc::McParams params{.spot = 100.0,
                        .strike = 100.0,
                        .rate = 0.03,
                        .dividend = 0.005,
                        .vol = 0.2,
                        .time = 1.0,
                        .num_paths = 320000,
                        .seed = 424242ULL,
                        .antithetic = true,
                        .control_variate = false};

    const auto g = mc::greeks_european_call(params);
    EXPECT_GT(g.gamma_lrm.std_error, 0.0);
    EXPECT_GT(g.gamma_mixed.std_error, 0.0);
    EXPECT_LT(g.gamma_mixed.std_error, g.gamma_lrm.std_error);
}

TEST(MonteCarloSlow, QmcReducesErrorVsAnalytic) {
    // Compare absolute error vs analytic for PRNG vs QMC
    mc::McParams base{.spot = 100.0,
                      .strike = 110.0,
                      .rate = 0.02,
                      .dividend = 0.00,
                      .vol = 0.25,
                      .time = 1.0,
                      .num_paths = 240000,
                      .seed = 2025,
                      .antithetic = false,
                      .control_variate = false};
    base.num_steps = 64;
    auto prng = base;
    prng.qmc = mc::McParams::Qmc::None;
    auto r1 = mc::price_european_call(prng);
    auto qmc = base;
    qmc.qmc = mc::McParams::Qmc::Sobol;
    qmc.bridge = mc::McParams::Bridge::BrownianBridge;
    auto r2 = mc::price_european_call(qmc);
    double bs_price = bs::call_price(base.spot, base.strike, base.rate, base.dividend, base.vol, base.time);
    double e1 = std::abs(r1.estimate.value - bs_price);
    double e2 = std::abs(r2.estimate.value - bs_price);
    // QMC should typically reduce absolute error
    EXPECT_LT(e2, e1 * 0.95);
}

TEST(MonteCarloFast, SobolCoordinatesAndOpenCells) {
    using Net = qmc::SobolSequence;
    EXPECT_THROW(Net(0), std::invalid_argument);
    EXPECT_THROW(Net(65), std::invalid_argument);
    EXPECT_THROW((void)Net{std::numeric_limits<std::size_t>::max()}, std::invalid_argument);
    for (bool shifted : {false, true}) {
        Net net(64, shifted, 2025);
        std::array<int, 4> quadrant{};
        std::array<double, 64> point{};
        for (int i = 0; i < 4096; ++i) {
            net.generate(i, point.data());
            ++quadrant[2 * (point[0] >= .5) + (point[1] >= .5)];
        }
        for (int n : quadrant)
            EXPECT_EQ(n, 1024);
    }
    Net unshifted(2);
    // Binary order. The first direction of each coordinate is 1/2.
    EXPECT_DOUBLE_EQ(unshifted.generate(0)[0], 0x1p-53);
    EXPECT_DOUBLE_EQ(unshifted.generate(2)[0], .25 + 0x1p-53);
    EXPECT_DOUBLE_EQ(unshifted.generate(2)[1], .75 + 0x1p-53);
    EXPECT_DOUBLE_EQ(unshifted.generate(std::numeric_limits<std::uint64_t>::max())[0], 1 - 0x1p-53);
}

TEST(MonteCarloFast, OneSobolNetIsOneEstimate) {
    mc::McParams p{100, 100, 0, 0, .2, 1, 4096, 123, true, false};
    p.num_steps = 64;
    const double exact = bs::call_price(100, 100, 0, 0, .2, 1);
    p.qmc = mc::McParams::Qmc::Sobol;
    const auto fixed = mc::price_european_call(p).estimate;
    EXPECT_NEAR(fixed.value, exact, .25);
    EXPECT_TRUE(std::isnan(fixed.std_error) && std::isnan(fixed.ci_low) && std::isnan(fixed.ci_high));
    p.seed = 456;
    EXPECT_DOUBLE_EQ(mc::price_european_call(p).estimate.value, fixed.value);
    p.qmc = mc::McParams::Qmc::SobolScrambled;
    const auto shifted = mc::price_european_call(p).estimate;
    EXPECT_NE(fixed.value, shifted.value);
    EXPECT_TRUE(std::isnan(shifted.std_error));
    p.seed = 0;
    EXPECT_DOUBLE_EQ(mc::price_european_call(p).estimate.value, fixed.value);
    p.qmc = mc::McParams::Qmc::None;
    p.num_paths = 1;
    EXPECT_TRUE(std::isnan(mc::price_european_call(p).estimate.std_error));
    p.num_paths = 0;
    EXPECT_THROW(mc::price_european_call(p), std::invalid_argument);
    p.num_paths = 128;
    p.num_steps = 0;
    EXPECT_THROW(mc::price_european_call(p), std::invalid_argument);
}

TEST(MonteCarloFast, ScheduleKnotsInsideOneStep) {
    mc::McParams p{100, 100, 0, 0, 0, 1, 512, 13, true, false};
    p.rate_schedule = PiecewiseConstant{{.5, 1}, {0, .2}};
    const double exact = 100 * (1 - std::exp(-.1));
    EXPECT_NEAR(mc::price_european_call(p).estimate.value, exact, 1e-12);
    p.dividend_schedule = PiecewiseConstant{{.25, .50, .75}, {.02, .04, .01}};
    p.vol_schedule = PiecewiseConstant{{.25, .7, 1}, {.3, .1, .2}};
    // Same terminal law and same draws when all the knots are inside one step.
    auto flat = p;
    flat.rate_schedule.reset();
    flat.dividend_schedule.reset();
    flat.vol_schedule.reset();
    flat.rate = .1;
    flat.dividend = .25 * .02 + .25 * .04 + .5 * .01;
    flat.vol = std::sqrt(.25 * .09 + .45 * .01 + .30 * .04);
    const auto scheduled = mc::price_european_call(p).estimate;
    EXPECT_NEAR(scheduled.value, mc::price_european_call(flat).estimate.value, 1e-11);
    EXPECT_NEAR(mc::greeks_european_call(p).delta.value, mc::greeks_european_call(flat).delta.value, 1e-11);
    p.vol_schedule->values[0] = -.1;
    EXPECT_THROW(mc::price_european_call(p), std::invalid_argument);
    p.vol_schedule->values[0] = .3;
    p.rate_schedule->times.back() = .5;
    EXPECT_THROW(mc::price_european_call(p), std::invalid_argument);
}

TEST(MonteCarloFast, ScheduledBridgeUsesTheTerminalDraw) {
    mc::McParams p{100, 100, .02, .01, .2, 1, 512, 29, true, false};
    p.bridge = mc::McParams::Bridge::BrownianBridge;
    p.qmc = mc::McParams::Qmc::Sobol;
    const double first = mc::price_european_call(p).estimate.value;
    p.num_steps = 24;
    p.rate_schedule = PiecewiseConstant{{.5, 1}, {.02, .02}};
    EXPECT_NEAR(mc::price_european_call(p).estimate.value, first, 1e-11);
    p.time = 0;
    EXPECT_EQ(mc::price_european_call(p).estimate.value, 0);
    EXPECT_THROW(mc::greeks_european_call(p), std::invalid_argument);
}

TEST(MonteCarloFast, CalendarThetaNearExpiry) {
    mc::McParams p{100, 100, 0, 0, .2, .0001, 32768, 17};
    for (bool pair : {false, true}) {
        p.antithetic = pair;
        for (double time : {.000001, .0001, .00011, .25}) {
            p.time = time;
            const double analytic = bs::theta_call(p.spot, p.strike, p.rate, p.dividend, p.vol, p.time);
            const auto theta = mc::greeks_european_call(p).theta;
            EXPECT_LT(theta.value, 0);
            EXPECT_GT(theta.std_error, 0);
            EXPECT_NEAR(theta.value, analytic, 5 * theta.std_error);
        }
    }
    p.rate = .03;
    p.dividend = .015;
    p.spot = 120;
    const auto carry = mc::greeks_european_call(p).theta;
    EXPECT_NEAR(carry.value, bs::theta_call(120, 100, .03, .015, .2, .25), 5 * carry.std_error);
}

TEST(MonteCarloFast, ZeroVarianceIsAnExactPrice) {
    mc::McParams p{100, 92, .04, .01, 0, 1, 1, 7};
    p.qmc = mc::McParams::Qmc::Sobol;
    const auto v = mc::price_european_call(p).estimate;
    EXPECT_NEAR(v.value, 100 * std::exp(-.01) - 92 * std::exp(-.04), 1e-13);
    EXPECT_EQ(v.ci_low, v.value);
    EXPECT_EQ(v.ci_high, v.value);
    EXPECT_EQ(v.std_error, 0);
    EXPECT_THROW(mc::greeks_european_call(p), std::invalid_argument);
}

TEST(MonteCarloFast, ExerciseNearFloatingPointResolution) {
    // A direct comparison of S*exp(shock) to K rounds both legs of
    // almost every pair to 100, losing the entire payoff and the Greeks.
    mc::McParams p{100, 100, 0, 0, 1e-17, 1, 32768, 17, true, false};
    const double density = 1 / std::sqrt(2 * std::acos(-1.0));
    for (bool control : {false, true}) {
        p.control_variate = control;
        const auto v = mc::price_european_call(p).estimate;
        EXPECT_GT(v.std_error, 0);
        EXPECT_NEAR(v.value, 100 * p.vol * density, 5 * v.std_error);
    }
    const auto g = mc::greeks_european_call(p);
    EXPECT_NEAR(g.delta.value, .5, 1e-14);
    EXPECT_NEAR(g.vega.value, 100 * density, 5 * g.vega.std_error);
    EXPECT_NEAR(g.gamma_mixed.value, density / (100 * p.vol), 5 * g.gamma_mixed.std_error);
    EXPECT_NEAR(g.theta.value, -50 * p.vol * density, 5 * g.theta.std_error);
    p.vol = 1e-200;
    EXPECT_THROW(mc::price_european_call(p), std::underflow_error);
}
