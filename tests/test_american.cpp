#include "../src/american_lsmc.hpp"
#include <algorithm>
#include <cmath>
#include <gtest/gtest.h>
#include <limits>
#include <numeric>
#include <pcg_random.hpp>
#include <random>
#include <stdexcept>

#include "quant/american.hpp"
#include "quant/barrier.hpp"
#include "quant/black_scholes.hpp"

using namespace quant;

TEST(AmericanFast, PsorMatchesBinomial) {
    american::Params base{.spot = 100.0,
                          .strike = 100.0,
                          .rate = 0.05,
                          .dividend = 0.02,
                          .vol = 0.25,
                          .time = 1.0,
                          .type = OptionType::Put};
    double binom = american::price_binomial_crr(base, 256);

    american::PsorParams psor{.base = base,
                              .grid = quant::pde::GridSpec{161, 160, 4.0, 0.0},
                              .log_space = true,
                              .upper_boundary = quant::pde::PdeParams::UpperBoundary::Neumann,
                              .stretch = 2.0,
                              .omega = 1.5,
                              .max_iterations = 6000,
                              .tolerance = 2e-8,
                              .use_rannacher = true};
    american::PsorResult psor_res = american::price_psor(psor);
    EXPECT_NEAR(psor_res.checked_price(), binom, 5e-3);
    EXPECT_GT(psor_res.total_iterations, 0);
}

TEST(AmericanFast, LsmcConsistentWithPsorSmallGrid) {
    american::Params base{.spot = 95.0,
                          .strike = 100.0,
                          .rate = 0.035,
                          .dividend = 0.01,
                          .vol = 0.22,
                          .time = 1.0,
                          .type = OptionType::Put};

    american::PsorParams psor{.base = base,
                              .grid = quant::pde::GridSpec{121, 120, 4.0, 0.0},
                              .log_space = true,
                              .upper_boundary = quant::pde::PdeParams::UpperBoundary::Neumann,
                              .stretch = 1.8,
                              .omega = 1.45,
                              .max_iterations = 4000,
                              .tolerance = 5e-8,
                              .use_rannacher = true};
    const double psor_price = american::price_psor(psor).checked_price();

    american::LsmcParams lsmc{.base = base,
                              .num_paths = 8000,
                              .seed = 20251030ULL,
                              .num_steps = 40,
                              .antithetic = true,
                              .ridge_lambda = 0.0,
                              .itm_moneyness_eps = 0.0,
                              .min_itm = 0};
    auto lsmc_res = american::price_lsmc(lsmc);

    ASSERT_FALSE(lsmc_res.diagnostics.itm_counts.empty());
    EXPECT_EQ(lsmc_res.diagnostics.itm_counts.size(), lsmc_res.diagnostics.condition_numbers.size());
    // Smoke check only. The standard error measures fresh valuation noise
    // conditional on the fitted policy. It excludes policy and grid errors.
    double diff = std::abs(lsmc_res.price - psor_price);
    ASSERT_GT(lsmc_res.std_error, 0.0);
    double sigma = diff / lsmc_res.std_error;
    EXPECT_LT(sigma, 3.0);
    EXPECT_LT(diff, 3.0 * lsmc_res.std_error + 7e-3);
    double max_cond = 0.0;
    for (double c : lsmc_res.diagnostics.condition_numbers) {
        if (std::isfinite(c)) {
            max_cond = std::max(max_cond, c);
        }
    }
    EXPECT_GT(max_cond, 0.0);
}

TEST(AmericanSlow, LsmcMatchesPsorWithinSe) {
    american::Params base{.spot = 90.0,
                          .strike = 100.0,
                          .rate = 0.03,
                          .dividend = 0.01,
                          .vol = 0.2,
                          .time = 1.0,
                          .type = OptionType::Put};

    american::PsorParams psor{.base = base,
                              .grid = quant::pde::GridSpec{181, 180, 4.0, 0.0},
                              .log_space = true,
                              .upper_boundary = quant::pde::PdeParams::UpperBoundary::Neumann,
                              .stretch = 2.0,
                              .omega = 1.5,
                              .max_iterations = 6000,
                              .tolerance = 1e-7,
                              .use_rannacher = true};
    const double psor_price = american::price_psor(psor).checked_price();

    american::LsmcParams lsmc{.base = base,
                              .num_paths = 250000,
                              .seed = 20250217ULL,
                              .num_steps = 60,
                              .antithetic = true,
                              .ridge_lambda = 0.0,
                              .itm_moneyness_eps = 0.0,
                              .min_itm = 0};
    auto lsmc_res = american::price_lsmc(lsmc);

    // Smoke check only. The standard error measures fresh valuation noise
    // conditional on the fitted policy. It excludes policy and grid errors.
    double diff = std::abs(lsmc_res.price - psor_price);
    ASSERT_GT(lsmc_res.std_error, 0.0);
    double sigma = diff / lsmc_res.std_error;
    EXPECT_LT(sigma, 4.0);
    EXPECT_LT(diff, 3.0 * lsmc_res.std_error + 5e-3);
    EXPECT_FALSE(lsmc_res.diagnostics.itm_counts.empty());
}

TEST(AmericanFast, LaterStopsCannotExcludeAnEarlierDecision) {
    // Five first states followed by two fair binary moves. The four copies
    // give each history equal weight while exercising the actual 32-row gate.
    american::LsmcParams p{
        {82.24, 70, std::log(1.25), 0, std::log(2.0), 3, OptionType::Put}, 80, 17, 3, false};
    std::vector<double> states(240);
    std::size_t i = 0;
    for (int copy = 0; copy < 4; ++copy)
        for (double first : {36., 50., 60., 68., 300.})
            for (double x : {0.5, 2.})
                for (double y : {0.5, 2.}) {
                    states[i] = first;
                    states[80 + i] = first * x;
                    states[160 + i] = first * x * y;
                    ++i;
                }
    const auto policy = american::detail::fit_policy(p, states);
    const auto& d = policy.diagnostics;
    EXPECT_EQ(d.itm_counts, (std::vector<std::size_t>{64, 32}));
    EXPECT_EQ(d.regression_counts, d.itm_counts);
    ASSERT_EQ(d.fit_used, (std::vector<bool>{true, true}));
    EXPECT_FALSE(d.exercise_now);
    EXPECT_NEAR(d.training_continuation, 14.0032, 1e-10);
    std::array<int, 3> stops{};
    double total = 0;
    for (i = 0; i < 80; ++i) {
        EXPECT_EQ(policy.exercise(1, states[i]), states[i] == 36);
        EXPECT_EQ(policy.exercise(2, states[80 + i]), states[80 + i] < 70);
        for (int t = 1; t <= 3; ++t) {
            const double spot = states[(t - 1) * 80 + i];
            if (t == 3 || policy.exercise(t, spot)) {
                ++stops[t - 1];
                total += std::max(0., 70. - spot) * std::pow(.8, t);
                break;
            }
        }
    }
    EXPECT_EQ(stops, (std::array<int, 3>{16, 24, 40}));
    EXPECT_NEAR(total / 80., 14.0032, 1e-10);
    states.pop_back();
    EXPECT_THROW(american::detail::fit_policy(p, states), std::invalid_argument);
}

TEST(AmericanFast, ExactSmallTreesAndZeroRate) {
    american::Params put{100, 125, std::log(1.25), 0, std::log(2.), 2, OptionType::Put};
    EXPECT_NEAR(american::price_binomial_crr(put, 2), 34., 1e-12);
    put.rate = 0;
    EXPECT_NEAR(american::price_binomial_crr(put, 2), 500. / 9., 1e-12);
    put.rate = std::log(1.25);
    put.strike = 70;
    put.time = 3;
    EXPECT_NEAR(american::price_binomial_crr(put, 3), 9.76, 1e-12);
}

TEST(AmericanFast, NestedDeterministicDatesCanImproveOnBothEndpoints) {
    american::Params p{100, 125, std::log(1.25), std::log(2.), 0, 3, OptionType::Put};
    EXPECT_NEAR(american::price_binomial_crr(p, 1), 51.5, 1e-12);
    // Dates 0, 1, 2, 3 pay 25, 50, 55 and 51.5. Every refinement below includes date 2.
    for (int n : {3, 6, 12}) {
        const auto r = american::price_lsmc({p, 1, 23, n});
        EXPECT_TRUE(r.diagnostics.deterministic);
        EXPECT_FALSE(r.diagnostics.exercise_now);
        EXPECT_EQ(r.diagnostics.evaluation_units, 0u);
        EXPECT_EQ(r.diagnostics.exercise_counts[2 * n / 3], 1u);
        EXPECT_DOUBLE_EQ(r.std_error, 0);
        EXPECT_NEAR(r.price, 55., 1e-12);
        EXPECT_NEAR(american::price_binomial_crr(p, n), 55., 1e-12);
        EXPECT_NEAR(american::price_psor({p, {17, n, 3}}).checked_price(), 55., 1e-12);
    }
    p.vol = .2;
    p.time = 0;
    EXPECT_EQ(american::price_binomial_crr(p, 2), 25.);
    EXPECT_EQ(american::price_lsmc({p, 1, 23, 2}).price, 25.);
    EXPECT_EQ(american::price_psor({p, {17, 2, 3}}).checked_price(), 25.);
    p.type = OptionType::Call;
    EXPECT_EQ(american::price_lsmc({p, 1, 23, 2}).price, 0.);
}

TEST(AmericanFast, DeterministicCarryAndWorthlessExpiry) {
    american::Params p{100, 100, 1e-17, 0, 0, 1, OptionType::Call};
    EXPECT_NEAR(american::price_binomial_crr(p, 4), 1e-15, 1e-30);
    p.type = OptionType::Put;
    const auto r = american::price_lsmc({p, 2, 42, 4});
    EXPECT_EQ(r.price, 0.);
    EXPECT_FALSE(r.diagnostics.exercise_now);
    EXPECT_EQ(r.diagnostics.exercise_counts, (std::vector<std::size_t>{0, 0, 0, 0, 1}));
}

TEST(AmericanFast, InceptionUsesTrainingOnlyEvenIfValuationDisagrees) {
    american::LsmcParams p{{99, 100, 0, 0, .2, 1, OptionType::Put}, 2, 1, 1, false};
    int below = 0;
    int above = 0;
    for (; p.seed <= 128; ++p.seed) {
        auto r = american::price_lsmc(p);
        const auto& d = r.diagnostics;
        const bool exercise = 1.0 > d.training_continuation;
        EXPECT_EQ(d.exercise_now, exercise);
        EXPECT_EQ(r.price, exercise ? 1.0 : d.wait_value);
        EXPECT_EQ(r.std_error, exercise ? 0.0 : d.wait_std_error);
        EXPECT_EQ(d.exercise_counts[exercise ? 0 : 1], 2u);
        below += !exercise && d.wait_value < 1.0;
        above += exercise && d.wait_value > 1.0;
    }
    EXPECT_GT(below, 0);
    EXPECT_GT(above, 0);
}

TEST(AmericanFast, IndependentOneStepUnitsMatchDirectTwoPassError) {
    for (bool paired : {false, true}) {
        american::LsmcParams p{{100, 100, .025, 0, .25, 1, OptionType::Call}, 37, 19, 1, paired};
        const auto r = american::price_lsmc(p);
        const auto& d = r.diagnostics;
        EXPECT_FALSE(d.exercise_now);
        EXPECT_EQ(d.training_units, 37u);
        EXPECT_EQ(d.evaluation_units, 37u);
        EXPECT_EQ(d.exercise_counts[1], paired ? 74u : 37u);
        auto pv = [](double z) {
            return std::exp(-.025) * std::max(100 * std::exp(.025 - .5 * .25 * .25 + .25 * z) - 100, 0.);
        };
        auto replay = [&](pcg64 engine) {
            std::normal_distribution<double> normals;
            std::vector<long double> values;
            for (int n = 0; n < 37; ++n) {
                const double z = normals(engine);
                values.push_back(paired ? (pv(z) + pv(-z)) / 2. : pv(z));
            }
            return values;
        };
        auto mean = [](const auto& v) { return std::accumulate(v.begin(), v.end(), 0.L) / v.size(); };
        const auto train = replay(pcg64(p.seed));
        const auto fresh = replay(pcg64(p.seed, 1u));
        EXPECT_NEAR(d.training_continuation, mean(train), 1e-12);
        const auto m = mean(fresh);
        long double sum = 0;
        for (double x : fresh)
            sum += (x - m) * (x - m);
        EXPECT_NEAR(r.price, m, 1e-12);
        EXPECT_NEAR(r.std_error, std::sqrt(sum / (37 * 36)), 1e-12);
    }
}

TEST(AmericanFast, RejectInvalidInputsAndImpossibleNumerics) {
    american::Params p{100, 100, .05, 0, .2, 1, OptionType::Put};
    EXPECT_THROW(american::price_lsmc({p, 1, 42, 1}), std::invalid_argument);
    EXPECT_THROW(american::price_lsmc({p, std::numeric_limits<std::uint64_t>::max(), 42, 2}),
                 std::length_error);
    EXPECT_THROW(american::price_lsmc({p, 20, 42, 2, true, std::numeric_limits<double>::quiet_NaN()}),
                 std::invalid_argument);
    p.vol = .001;
    EXPECT_THROW(american::price_binomial_crr(p, 1), std::invalid_argument);
    p.rate = std::numeric_limits<double>::infinity();
    EXPECT_THROW(american::price_binomial_crr(p, 1), std::invalid_argument);
    EXPECT_THROW(american::price_lsmc({p, 32, 42, 1}), std::invalid_argument);
    EXPECT_THROW(american::price_psor({p, {101, 40, 4}}), std::invalid_argument);
    p.rate = 0;
    p.vol = 1000;
    EXPECT_THROW(american::price_lsmc({p, 32, 42, 2}), std::range_error);
    EXPECT_THROW(american::price_binomial_crr(p, 2), std::overflow_error);
}

TEST(AmericanFast, NeumannSecantUsesLatestNeighborAndSpotGap) {
    using Boundary = pde::PdeParams::UpperBoundary;
    // Solve one implicit time step by substitution on a three-node grid.
    // With V(200) = V(100) + 100*slope, the right weight also enters
    // the diagonal. The log grid has S = 50, 100, 200.
    for (bool log_grid : {false, true}) {
        for (double q : {-.04, 0., .04}) {
            american::Params p{100, 100, .05, q, .5, .25, OptionType::Call};
            american::PsorParams cfg{p, {3, 1, 2}, log_grid, Boundary::Neumann};
            cfg.tolerance = 1e-11;
            const auto v = american::price_psor(cfg);
            ASSERT_TRUE(v.converged);
            const double h = log_grid ? std::log(2.) : 1.;
            const double variance = p.vol * p.vol;
            const double convection = p.rate - q - (log_grid ? 0.5 * variance : 0.);
            const double left = .5 * p.time * (variance / (h * h) - convection / h);
            const double right = .5 * p.time * (variance / (h * h) + convection / h);
            const double diagonal = 1 + left + right + p.time * p.rate;
            const double lower = log_grid ? bs::call_price(50, 100, p.rate, q, p.vol, p.time) : 0.;
            const double slope = q < 0 ? std::exp(-q * p.time) : 1.;
            EXPECT_NEAR(v.checked_price(), (left * lower + right * 100 * slope) / (diagonal - right), 1e-9);
        }
    }
}

TEST(AmericanFast, DirichletPutRetainsBestElapsedHorizon) {
    // Linear grid 0, 100, 200. Both startup steps are fully implicit.
    // At spot zero and a positive rate, exercising for K dominates waiting.
    // A negative rate reverses that choice.
    for (double r : {-.1, .1}) {
        american::Params p{100, 100, r, .02, .6, 1, OptionType::Put};
        american::PsorParams cfg{p, {3, 2, 2}};
        cfg.tolerance = 1e-11;
        const auto result = american::price_psor(cfg);
        ASSERT_TRUE(result.converged);
        const double dt = .5;
        const double left = .5 * dt * (p.vol * p.vol - r + p.dividend);
        const double right = .5 * dt * (p.vol * p.vol + r - p.dividend);
        double upper = 0, center = 0;
        for (double tau : {dt, 2 * dt}) {
            upper = std::max(upper, bs::put_price(200, 100, r, p.dividend, p.vol, tau));
            const double lower = 100 * std::max(1., std::exp(-r * tau));
            center = (center + left * lower + right * upper) / (1 + left + right + r * dt);
        }
        EXPECT_NEAR(result.checked_price(), center, 1e-9);
    }
}

TEST(AmericanFast, IterationLimitCannotHideAnEarlierFailedStep) {
    american::Params p{100, 100, 0, 0, .2, 1, OptionType::Call};
    american::PsorParams cfg{p, {81, 50, 4}, true};
    cfg.max_iterations = 1;
    cfg.tolerance = .1;
    const auto capped = american::price_psor(cfg);
    EXPECT_FALSE(capped.converged);
    EXPECT_GT(capped.unconverged_steps, 0);
    EXPECT_LT(capped.unconverged_steps, 50);
    EXPECT_THROW(capped.checked_price(), std::runtime_error);
    EXPECT_THROW(american::greeks_psor_bump(cfg, .001), std::runtime_error);
    cfg.base.time = 1. / 50;
    cfg.grid.num_time = 1;
    const auto first = american::price_psor(cfg);
    EXPECT_GT(first.max_residual, cfg.tolerance);
    EXPECT_GE(capped.max_residual, first.max_residual);
    // Almost no update would pass a stopping rule based only on iterate changes.
    cfg.omega = 1e-14;
    EXPECT_FALSE(american::price_psor(cfg).converged);
}

TEST(AmericanFast, SmallResidualDoesNotResolveGridWidth) {
    using Boundary = pde::PdeParams::UpperBoundary;
    american::Params p{110, 100, .05, .015, .65, 3, OptionType::Call};
    american::PsorParams cfg{p, {161, 160, 4}, true, Boundary::Neumann, 2};
    auto solve = [&](double width, Boundary type) {
        cfg.grid.s_max_mult = width;
        cfg.upper_boundary = type;
        const auto v = american::price_psor(cfg);
        EXPECT_TRUE(v.converged);
        EXPECT_LT(v.max_residual, cfg.tolerance);
        return v.checked_price();
    };
    const double narrow = solve(4, Boundary::Neumann);
    const double wide = solve(8, Boundary::Neumann);
    const double wide_dirichlet = solve(8, Boundary::Dirichlet);
    const double hold = bs::call_price(p.spot, p.strike, p.rate, p.dividend, p.vol, p.time);
    EXPECT_GT(narrow, hold);
    EXPECT_GT(wide, hold);
    EXPECT_GT(std::abs(narrow - wide), .1);
    EXPECT_NEAR(wide, wide_dirichlet, .01);
    EXPECT_NEAR(wide, american::price_binomial_crr(p, 512), .05);
}

TEST(AmericanFast, BinomialSmallPayoffsAndDiscountedBranchWeights) {
    american::Params p{100, 100, 0, 0, 1e-17, 1, OptionType::Call};
    EXPECT_NEAR(american::price_binomial_crr(p, 1), 5e-16, 1e-30);
    EXPECT_THROW(american::price_lsmc({p, 256, 41, 1}), std::range_error);
    p.rate = p.vol;
    EXPECT_NEAR(american::price_binomial_crr(p, 1), 1e-15, 1e-30);
    p.rate = -p.vol;
    EXPECT_EQ(american::price_binomial_crr(p, 1), 0.);
    p.rate = -350;
    p.vol = 400;
    EXPECT_NEAR(american::price_binomial_crr(p, 1), 100., 1e-11);
}

TEST(AmericanFast, PairedErrorScalesWithCurrencyUnits) {
    american::LsmcParams cfg{{1, 1, .04, .02, .2, 1, OptionType::Call}, 128, 7, 1};
    const auto ordinary = american::price_lsmc(cfg);
    EXPECT_GT(ordinary.std_error, 0.);
    for (double scale : {1e-180, 1e160}) {
        cfg.base.spot = cfg.base.strike = scale;
        const auto res = american::price_lsmc(cfg);
        EXPECT_NEAR(res.price / scale, ordinary.price, 1e-14);
        EXPECT_NEAR(res.std_error / scale, ordinary.std_error, 1e-14);
    }
}

TEST(AmericanFast, LogGridPricesTheRequestedSpotAtEitherScale) {
    // Previously these two small spots both returned the same boundary
    // value, despite having different optimal actions.
    for (double spot : {50., 95.}) {
        american::PsorParams p{{spot, 100, .05, 0, .2, 1, OptionType::Put}, {81, 50, 4}, true};
        p.max_iterations = 8000;
        const auto reference = american::price_psor(p);
        ASSERT_TRUE(reference.converged);
        p.base.spot = spot == 50 ? 5e-9 : 9.5e-9;
        p.base.strike = 1e-8;
        p.tolerance = 1e-18;
        const auto small = american::price_psor(p);
        ASSERT_TRUE(small.converged);
        EXPECT_NEAR(small.price * 1e10, reference.price, 1e-10);
        if (spot == 50.)
            EXPECT_NEAR(small.price, 5e-9, 1e-22);
        else
            EXPECT_GT(small.price, p.base.strike - p.base.spot);
    }
}

TEST(AmericanFast, LogGridRejectsCollapsedNodesAndUnderflow) {
    american::PsorParams p{{1, 1, .05, 0, .2, 1, OptionType::Put}, {81, 50, 4}, true};
    p.grid.s_max_mult = std::nextafter(1., 2.);
    EXPECT_THROW(american::price_psor(p), std::range_error);
    p.grid.s_max_mult = 4;
    p.stretch = 1000;
    EXPECT_THROW(american::price_psor(p), std::range_error);
    p.stretch = 0;
    p.base.spot = std::numeric_limits<double>::denorm_min();
    EXPECT_THROW(american::price_psor(p), std::invalid_argument);
    p.base.spot = std::numeric_limits<double>::max();
    EXPECT_THROW(american::price_psor(p), std::invalid_argument);
}

TEST(AmericanFast, RelativePsorBumpTracksCurrencyUnits) {
    american::PsorParams p{{95, 100, .05, 0, .2, 1, OptionType::Put}, {81, 50, 4}, true};
    const auto reference = american::greeks_psor_bump(p, .01);
    p.base.spot = 9.5e-9;
    p.base.strike = 1e-8;
    p.tolerance = 1e-18;
    const auto small = american::greeks_psor_bump(p, .01);
    EXPECT_NEAR(small.delta, reference.delta, 1e-10);
    EXPECT_NEAR(small.gamma * 1e-10, reference.gamma, 1e-10);

    // At expiry and exactly at the kink, the finite-difference estimate
    // has unit slope change over h. This tests the stencil, not a derivative.
    p.base.time = 0;
    p.base.type = OptionType::Call;
    for (double spot : {1e-180, 1e-9, 1., 1e160}) {
        p.base.spot = p.base.strike = spot;
        const auto g = american::greeks_psor_bump(p, .01);
        EXPECT_NEAR(g.delta, .5, 1e-13);
        EXPECT_NEAR(g.gamma * (spot * .01), 1., 1e-13);
    }
}

TEST(AmericanFast, RejectsInvalidOrUnrepresentablePsorBump) {
    american::PsorParams p{{100, 100, .05, 0, .2, 0, OptionType::Call}, {81, 50, 4}, true};
    using FP = std::numeric_limits<double>;
    for (double bump : {0., -.1, 1., 2., FP::infinity(), FP::quiet_NaN()})
        EXPECT_THROW(american::greeks_psor_bump(p, bump), std::invalid_argument);
    EXPECT_THROW(american::greeks_psor_bump(p, FP::epsilon() / 4), std::range_error);
    p.base.spot = FP::max();
    EXPECT_THROW(american::greeks_psor_bump(p, .1), std::range_error);
    p.base.spot = p.base.strike = FP::min();
    EXPECT_THROW(american::greeks_psor_bump(p, .01), std::overflow_error);
}
