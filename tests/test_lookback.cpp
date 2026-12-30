#include "quant/black_scholes.hpp"
#include "quant/lookback.hpp"
#include <gtest/gtest.h>
#include <limits>
#include <pcg_random.hpp>
#include <stdexcept>

#include <algorithm>
#include <cmath>
#include <numeric>
#include <random>
#include <vector>

using namespace quant;

TEST(Lookback, FixedStrikeCallAboveEuropean) {
    lookback::McParams p{.spot = 100.0,
                         .strike = 100.0,
                         .rate = 0.02,
                         .dividend = 0.00,
                         .vol = 0.2,
                         .time = 1.0,
                         .num_paths = 120000,
                         .seed = 4242,
                         .num_steps = 64,
                         .antithetic = true,
                         .use_bridge = false,
                         .opt = OptionType::Call,
                         .type = lookback::Type::FixedStrike};
    auto res = lookback::price_mc(p);
    double euro = bs::call_price(p.spot, p.strike, p.rate, p.dividend, p.vol, p.time);
    // With high paths, lookback call should exceed vanilla with margin > a few SEs
    EXPECT_GT(res.value + 3.0 * res.std_error, euro);
}

namespace {

// Reconstruct the midpoint and expiry directly from two independent normals.
// Do not call the production bridge, path updater or moment accumulator.
void check_two_dates(lookback::McParams p) {
    SCOPED_TRACE(::testing::Message() << "bridge=" << p.use_bridge << ", paired=" << p.antithetic
                                      << ", fixed=" << (p.type == lookback::Type::FixedStrike)
                                      << ", call=" << (p.opt == OptionType::Call));
    pcg64 rng(p.seed);
    std::normal_distribution<double> normal;
    const double root_t = std::sqrt(p.time);
    const double drift = (p.rate - p.dividend - 0.5 * p.vol * p.vol) * p.time;
    std::vector<double> observations;
    for (std::uint64_t i = 0; i < p.num_paths; ++i) {
        const double a = normal(rng);
        const double b = normal(rng);
        const double mid_w = p.use_bridge ? (a + b) * root_t / 2 : a * std::sqrt(p.time / 2);
        const double end_w = p.use_bridge ? a * root_t : (a + b) * std::sqrt(p.time / 2);
        auto payoff = [&](double sign) {
            const double mid = p.spot * std::exp(drift / 2 + sign * p.vol * mid_w);
            const double end = p.spot * std::exp(drift + sign * p.vol * end_w);
            const double low = std::min({p.spot, mid, end});
            const double high = std::max({p.spot, mid, end});
            if (p.type == lookback::Type::FixedStrike)
                return p.opt == OptionType::Call ? std::max(high - p.strike, 0.0)
                                                 : std::max(p.strike - low, 0.0);
            return p.opt == OptionType::Call ? end - low : high - end;
        };
        const double observation = p.antithetic ? (payoff(1) + payoff(-1)) / 2 : payoff(1);
        observations.push_back(std::exp(-p.rate * p.time) * observation);
    }

    const double n = static_cast<double>(observations.size());
    const double mean = std::accumulate(observations.begin(), observations.end(), 0.0) / n;
    double sum_squares = 0;
    for (double price : observations)
        sum_squares += (price - mean) * (price - mean);
    const double se = std::sqrt(sum_squares / (n * (n - 1)));
    const auto result = lookback::price_mc(p);
    // The reference exponentiates a cumulative return and uses two-pass moments.
    constexpr double roundoff = 1e-11;
    EXPECT_NEAR(result.value, mean, roundoff);
    EXPECT_NEAR(result.std_error, se, roundoff);
    EXPECT_NEAR(result.ci_low, mean - 1.959963984540054 * se, roundoff);
    EXPECT_NEAR(result.ci_high, mean + 1.959963984540054 * se, roundoff);
}

} // namespace

TEST(Lookback, TwoDatePricesAndErrors) {
    for (bool paired : {false, true})
        for (bool bridge : {false, true})
            for (auto opt : {OptionType::Call, OptionType::Put})
                for (auto type : {lookback::Type::FixedStrike, lookback::Type::FloatingStrike})
                    check_two_dates({.spot = 100.0,
                                     .strike = 95.0,
                                     .rate = 0.01,
                                     .dividend = 0.02,
                                     .vol = 0.25,
                                     .time = 0.5,
                                     .num_paths = 37,
                                     .seed = 101,
                                     .num_steps = 2,
                                     .antithetic = paired,
                                     .use_bridge = bridge,
                                     .opt = opt,
                                     .type = type});
}

TEST(Lookback, NestedBridgeGridsIncludeInceptionAndExpiry) {
    // The first bridge normal fixes expiry. Doubling the grid preserves
    // all coarser dates. A single pair keeps the random inputs aligned.
    lookback::McParams p{.spot = 100.0,
                         .strike = 100.0,
                         .rate = 0.02,
                         .dividend = 0.0,
                         .vol = 0.2,
                         .time = 1.0,
                         .num_paths = 1,
                         .seed = 4242,
                         .num_steps = 1,
                         .antithetic = true,
                         .use_bridge = true,
                         .opt = OptionType::Call,
                         .type = lookback::Type::FixedStrike};
    for (auto opt : {OptionType::Call, OptionType::Put}) {
        p.opt = opt;
        p.num_steps = 1;
        p.type = lookback::Type::FixedStrike;
        const double fixed = lookback::price_mc(p).value;
        p.type = lookback::Type::FloatingStrike;
        EXPECT_DOUBLE_EQ(lookback::price_mc(p).value, fixed);
        for (auto type : {lookback::Type::FixedStrike, lookback::Type::FloatingStrike}) {
            p.type = type;
            double previous = fixed;
            for (int steps : {2, 4, 8, 16}) {
                p.num_steps = steps;
                const double current = lookback::price_mc(p).value;
                EXPECT_GE(current + 1e-11, previous);
                previous = current;
            }
        }
    }
}

TEST(Lookback, OnePairHasNoSamplingErrorEstimate) {
    quant::lookback::McParams p{100, 100, 0, 0, .2, 1, 1, 123, 2, true, true, OptionType::Call};
    EXPECT_TRUE(std::isnan(quant::lookback::price_mc(p).std_error));
    p.num_paths = 64;
    p.rate = -1000;
    EXPECT_THROW(quant::lookback::price_mc(p), std::overflow_error);
}

TEST(Lookback, TimeValueBelowOneTick) {
    // With just the initial price and expiry observed, fixed and floating calls coincide at K = S.
    lookback::McParams p{
        100, 100, 0, 0, 1e-17, 1, 8192, 17, 1, true, true, OptionType::Call, lookback::Type::FixedStrike};
    const double fair = 100 * std::erf(p.vol / std::sqrt(8.0));
    for (auto side : {OptionType::Call, OptionType::Put}) {
        p.opt = side;
        for (auto type : {lookback::Type::FixedStrike, lookback::Type::FloatingStrike}) {
            p.type = type;
            const auto sample = lookback::price_mc(p);
            EXPECT_GT(sample.std_error, 0);
            EXPECT_NEAR(sample.value, fair, 5 * sample.std_error);
        }
    }
}
