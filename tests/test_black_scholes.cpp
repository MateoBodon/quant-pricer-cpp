#include "../src/mills.hpp"
#include "quant/black_scholes.hpp"
#include <cmath>
#include <gtest/gtest.h>
#include <limits>

using namespace quant::bs;

TEST(BlackScholes, KnownValue_Call) {
    // Example parameters (from common BS references)
    double S = 100.0, K = 100.0, r = 0.05, q = 0.0, sigma = 0.2, T = 1.0;
    double price = call_price(S, K, r, q, sigma, T);
    // Known value ~10.4506
    EXPECT_NEAR(price, 10.4506, 1e-4);
}

TEST(BlackScholes, KnownValue_Put) {
    double S = 100.0, K = 100.0, r = 0.05, q = 0.0, sigma = 0.2, T = 1.0;
    double price = put_price(S, K, r, q, sigma, T);
    // Put value ~5.5735
    EXPECT_NEAR(price, 5.5735, 1e-4);
}

TEST(BlackScholes, PutCallParity) {
    double S = 120.0, K = 100.0, r = 0.03, q = 0.01, sigma = 0.25, T = 0.75;
    double c = call_price(S, K, r, q, sigma, T);
    double p = put_price(S, K, r, q, sigma, T);
    double df_r = std::exp(-r * T);
    double df_q = std::exp(-q * T);
    EXPECT_NEAR(c - p, S * df_q - K * df_r, 1e-10);
}

TEST(BlackScholes, EdgeCases_ZeroT) {
    double S = 95.0, K = 100.0, r = 0.02, q = 0.01, sigma = 0.3, T = 0.0;
    EXPECT_DOUBLE_EQ(call_price(S, K, r, q, sigma, T), 0.0);
    EXPECT_DOUBLE_EQ(put_price(S, K, r, q, sigma, T), 5.0);
}

TEST(BlackScholes, EdgeCases_ZeroVol) {
    double S = 130.0, K = 100.0, r = 0.02, q = 0.01, sigma = 0.0, T = 0.5;
    // Discount each leg before subtraction, as in the price bounds for inversion.
    // Round each leg to double instead of contracting the two products into an FMA.
    const volatile double stock = S * std::exp(-q * T);
    const volatile double strike = K * std::exp(-r * T);
    EXPECT_EQ(call_price(S, K, r, q, sigma, T), stock - strike);
    EXPECT_EQ(put_price(S, K, r, q, sigma, T), 0.);
    // Independent 80-digit evaluation on these binary64 inputs.
    EXPECT_DOUBLE_EQ(call_price(S, K, r, q, sigma, T), 30.34663892013189538559);
}

TEST(BlackScholesGreeks, SignsAndKnown) {
    double S = 100.0, K = 100.0, r = 0.03, q = 0.01, sigma = 0.2, T = 1.0;

    double dc = delta_call(S, K, r, q, sigma, T);
    double dp = delta_put(S, K, r, q, sigma, T);
    double g = gamma(S, K, r, q, sigma, T);
    double v = vega(S, K, r, q, sigma, T);
    double thc = theta_call(S, K, r, q, sigma, T);
    double thp = theta_put(S, K, r, q, sigma, T);
    double rhc = rho_call(S, K, r, q, sigma, T);
    double rhp = rho_put(S, K, r, q, sigma, T);

    EXPECT_GT(dc, 0.0);
    EXPECT_LT(dp, 0.0);
    EXPECT_GT(g, 0.0);
    EXPECT_GT(v, 0.0);
    // Theta: calls typically negative (time decay). Puts can be negative too depending on params.
    EXPECT_LT(thc, 0.0);
    EXPECT_GT(rhc, 0.0);
    EXPECT_LT(rhp, 0.0);

    // Parity for theta: Theta_C - Theta_P = q S e^{-qT} - r K e^{-rT}
    double df_r = std::exp(-r * T);
    double df_q = std::exp(-q * T);
    EXPECT_NEAR(thc - thp, q * S * df_q - r * K * df_r, 1e-10);

    // Finite-difference sanity for delta and vega
    double epsS = 1e-4;
    double c0 = call_price(S, K, r, q, sigma, T);
    double c_upS = call_price(S + epsS, K, r, q, sigma, T);
    EXPECT_NEAR(dc, (c_upS - c0) / epsS, 2e-3);

    double epsV = 1e-4;
    double c_upV = call_price(S, K, r, q, sigma + epsV, T);
    EXPECT_NEAR(vega(S, K, r, q, sigma, T), (c_upV - c0) / epsV, 2e-3);
}

TEST(BlackScholes, ImpliedVolCallPut) {
    double S = 100.0, K = 100.0, r = 0.01, q = 0.0, T = 1.0, sigma = 0.2;
    double pc = call_price(S, K, r, q, sigma, T);
    double pp = put_price(S, K, r, q, sigma, T);
    double ivc = implied_vol_call(S, K, r, q, T, pc);
    double ivp = implied_vol_put(S, K, r, q, T, pp);
    EXPECT_NEAR(ivc, sigma, 1e-6);
    EXPECT_NEAR(ivp, sigma, 1e-6);
}

TEST(BlackScholes, ExactQuoteBoundsAndInvalidInputs) {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    const double inf = std::numeric_limits<double>::infinity();
    for (auto solve : {implied_vol_call, implied_vol_put}) {
        const bool call = solve == implied_vol_call;
        const double s = call ? 100 : 90, k = call ? 90 : 100;
        EXPECT_EQ(solve(s, k, 0, 0, 1, 10), 0);
        EXPECT_GT(solve(s, k, 0, 0, 1, std::nextafter(10., 11.)), 0);
        EXPECT_GT(solve(s, k, 0, 0, 1, std::nextafter(100., 99.)), 0);
        for (double bad : {std::nextafter(10., 0.), 100., 101., nan, inf, -inf})
            EXPECT_TRUE(std::isnan(solve(s, k, 0, 0, 25, bad)));
        EXPECT_TRUE(std::isnan(solve(s, k, 0, 0, 0, 10)));
        EXPECT_TRUE(std::isnan(solve(0, k, 0, 0, 1, 10)));
        EXPECT_TRUE(std::isnan(solve(s, -1, 0, 0, 1, 10)));
        EXPECT_TRUE(std::isnan(solve(s, k, 800, 0, 1, 10)));
        EXPECT_TRUE(std::isnan(solve(s, k, 0, -800, 1, 10)));
        for (double bad : {nan, inf, -inf}) {
            EXPECT_TRUE(std::isnan(solve(bad, k, 0, 0, 1, 15)));
            EXPECT_TRUE(std::isnan(solve(s, bad, 0, 0, 1, 15)));
            EXPECT_TRUE(std::isnan(solve(s, k, bad, 0, 1, 15)));
            EXPECT_TRUE(std::isnan(solve(s, k, 0, bad, 1, 15)));
            EXPECT_TRUE(std::isnan(solve(s, k, 0, 0, bad, 15)));
        }
    }
    EXPECT_EQ(implied_vol_call(80, 100, 0, 0, 1e-6, 0), 0);
    EXPECT_EQ(implied_vol_put(100, 80, 0, 0, 1e-6, 0), 0);
    const double lower = call_price(1000, 900, .025, .02, 0, 2);
    EXPECT_EQ(implied_vol_call(1000, 900, .025, .02, 2, lower), 0);
    EXPECT_TRUE(std::isnan(implied_vol_call(1000, 900, .025, .02, 2, std::nextafter(lower, 0.))));
}

TEST(BlackScholes, RecoverTotalStandardDeviation) {
    // With equal spot and strike and no carry, price / spot = erf(w / sqrt(8)).
    for (auto solve : {implied_vol_call, implied_vol_put}) {
        for (double spot : {1e-100, 100., 1e100}) {
            for (double w : {1e-17, 1e-7, 1e-6, 1e-4, .2, 1., 4.}) {
                const double price = spot * std::erf(w / std::sqrt(8.));
                for (double t : {1e-200, 1. / 365, 1., 1e200})
                    EXPECT_NEAR(solve(spot, spot, 0, 0, t, price) * std::sqrt(t) / w, 1., 2e-14);
            }
        }
        // 2 * inverse_normal_cdf(.625) * sqrt(365).
        EXPECT_NEAR(solve(100, 100, 0, 0, 1. / 365, 25), 12.175193001785535, 1e-13);
    }
}

TEST(BlackScholes, InvertIndependentPremiums) {
    // Direct high-precision CDF and bisection, using the same double inputs.
    EXPECT_NEAR(implied_vol_put(100, 70, 0, 0, 1, .10), .17205786739757889, 1e-14);
    EXPECT_NEAR(implied_vol_call(70, 100, 0, 0, 1, .10), .17205786739757889, 1e-14);
    EXPECT_NEAR(implied_vol_call(100, 90, 0, 0, 7. / 365, 10.005), .2889530513798935, 1e-14);
    constexpr double s = 1e16, k = s + 2;
    // Discounting these nearly equal legs separately would turn 2 exp(-.05) into 2.
    EXPECT_DOUBLE_EQ(put_price(s, k, .05, .05, 0, 1), 2 * std::exp(-.05));
    EXPECT_NEAR(put_price(s, k, .05, .05, 2e-16, 1), 2.06096310327969, 3e-15);
    EXPECT_NEAR(implied_vol_put(s, k, .05, .05, 1, 2.06096310327969) / 2e-16, 1., 1e-14);
    EXPECT_NEAR(implied_vol_call(s, k, 0, 0, 1, 1.3700124947296747e-91) / 1e-17, 1., 1e-14);
    EXPECT_NEAR(call_price(100, 100, .05, 0, 1e-9, 1e-15), 5.076829040319718e-15, 1e-28);
    EXPECT_NEAR(call_price(1e-200, 2.2e123, 0, 0, 38.588170270108456, 1) / 4.896684684008901e-201, 1., 2e-13);
}

TEST(BlackScholes, NormalTailAndDividedDifference) {
    // Compare the compiled Horner evaluation with 80-digit erfc references rounded to double.
    const auto check = [](double x, double y, double ratio, double slope) {
        EXPECT_NEAR(quant::lognormal::mills_ratio(x) / ratio, 1., 5e-15);
        EXPECT_NEAR(quant::lognormal::mills_slope(x, y) / slope, 1., 5e-15);
    };
    check(-.25, -.25, 1.548372621547658, 1.3870931553869146);
    check(-.25, .25, 1.548372621547658, 1.0210960913878628);
    check(0, std::nextafter(0., 1.), 1.2533141373155003, 1);
    check(2, 2, .4213692292880545, .15726154142389107);
    check(2, 4, .4213692292880545, .09235842318724691);
    check(7, 7.5, .14010418345305023, .018049655297116957);
    check(36, 50, .027756393731398026, .0005545988678960327);
    check(60, 61, .016662040889713754, .00027300037463293917);
}

TEST(BlackScholesGreeks, DeterministicExerciseFollowsForwardAndCalendar) {
    // Spot and forward lie on opposite sides of the strike in both cases.
    for (const double r : {-0.03, 0.05}) {
        constexpr double K = 100, q = 0.01, T = 1;
        const double S = r > q ? 98 : 102;
        const double discount = std::exp(-q * T);
        const double strike_pv = K * std::exp(-r * T);
        const double dc = delta_call(S, K, r, q, 0, T);
        const double dp = delta_put(S, K, r, q, 0, T);
        const double tc = theta_call(S, K, r, q, 0, T);
        const double tp = theta_put(S, K, r, q, 0, T);
        EXPECT_DOUBLE_EQ(dc, r > q ? discount : 0);
        EXPECT_DOUBLE_EQ(dp, r < q ? -discount : 0);
        EXPECT_NEAR(tc - tp, q * S * discount - r * strike_pv, 1e-12);
        EXPECT_NEAR(rho_call(S, K, r, q, 0, T) - rho_put(S, K, r, q, 0, T), T * strike_pv, 1e-12);
        EXPECT_NEAR(tc, theta_call(S, K, r, q, 1e-6, T), 1e-12);
        EXPECT_NEAR(tp, theta_put(S, K, r, q, 1e-6, T), 1e-12);
    }
}

TEST(BlackScholesGreeks, ZeroVolatilityKinkAndExpiryUseDifferentConventions) {
    constexpr double S = 100, r = 0.03, T = 2;
    const double half_discount = 0.5 * std::exp(-r * T);
    EXPECT_DOUBLE_EQ(delta_call(S, S, r, r, 0, T), half_discount);
    EXPECT_DOUBLE_EQ(delta_put(S, S, r, r, 0, T), -half_discount);
    EXPECT_DOUBLE_EQ(rho_call(S, S, r, r, 0, T), S * T * half_discount);
    EXPECT_DOUBLE_EQ(rho_put(S, S, r, r, 0, T), -S * T * half_discount);
    EXPECT_DOUBLE_EQ(gamma(S, S, r, r, 0, T), 0.0);
    constexpr double step = 1e-5;
    EXPECT_NEAR(vega(S, S, r, r, 0, T), call_price(S, S, r, r, step, T) / step, 1e-7);
    EXPECT_DOUBLE_EQ(delta_call(S, S, r, r, 0, 0), 0.5);
    EXPECT_DOUBLE_EQ(delta_put(S, S, r, r, 0, 0), -0.5);
    EXPECT_DOUBLE_EQ(vega(S, S, r, r, 0, 0), 0.0);
    EXPECT_DOUBLE_EQ(theta_call(S, S, r, r, 0, 0), 0.0);
    EXPECT_DOUBLE_EQ(rho_put(S, S, r, r, 0, 0), 0.0);
}

TEST(BlackScholesGreeks, ExactForwardTieWithNonzeroCarry) {
    // Construct the strike as the native forward. The 32 exact ties in
    // the decimal grid all have r == q and cannot check a nonzero midpoint.
    for (const double r : {-0.03, 0.05}) {
        constexpr double spot = 98.0, yield = 0.01, time = 1.0;
        const double strike = spot * std::exp((r - yield) * time);
        const double pv = spot * std::exp(-yield * time);
        const double midpoint = 0.5 * (yield - r) * pv;
        EXPECT_NE(strike, spot);
        EXPECT_NEAR(theta_call(spot, strike, r, yield, 0, time), midpoint, 1e-13);
        EXPECT_NEAR(theta_put(spot, strike, r, yield, 0, time), -midpoint, 1e-13);
        EXPECT_NEAR(rho_call(spot, strike, r, yield, 0, time), 0.5 * time * pv, 1e-13);
        EXPECT_NEAR(rho_put(spot, strike, r, yield, 0, time), -0.5 * time * pv, 1e-13);
    }
}

TEST(BlackScholesGreeks, DeterministicDiscountBeforeScaling) {
    // K*T, r*K and q*S can overflow before discounting. Exercise and
    // discount first, including when the position is out of the money.
    constexpr double large = 1e308;
    const double pv = large * std::exp(-6.0);
    EXPECT_DOUBLE_EQ(theta_call(100, large, 2, 0, 0, 3), 0.0);
    EXPECT_DOUBLE_EQ(rho_call(100, large, 2, 0, 0, 3), 0.0);
    EXPECT_DOUBLE_EQ(theta_put(100, large, 2, 0, 0, 3), 2 * pv);
    EXPECT_DOUBLE_EQ(rho_put(100, large, 2, 0, 0, 3), -3 * pv);
    EXPECT_DOUBLE_EQ(theta_put(large, 100, 0, 2, 0, 3), 0.0);
    EXPECT_DOUBLE_EQ(theta_call(large, 100, 0, 2, 0, 3), 2 * pv);

    // The full slope overflows at the kink, but its midpoint fits.
    EXPECT_DOUBLE_EQ(rho_call(large, large, 0, 0, 0, 3), 1.5e308);
    EXPECT_DOUBLE_EQ(rho_put(large, large, 0, 0, 0, 3), -1.5e308);
    // Equal carry cancels before scaling either side by a large rate.
    const double spread_pv = (large - 9e307) * std::exp(-0.1);
    EXPECT_DOUBLE_EQ(theta_call(large, 9e307, 10, 10, 0, 0.01), 10 * spread_pv);
}

TEST(BlackScholesGreeks, DeterministicThetaCancelsOverflowingRateProducts) {
    // References use 90-digit decimal arithmetic on the binary64 inputs.
    // Swapping spot with strike and yield with rate gives the same put theta.
    const auto check = [](double K, double r, double q, double T, double expected) {
        constexpr double S = 1e308;
        EXPECT_NEAR(theta_call(S, K, r, q, 0, T) / expected, 1.0, 1e-13);
        EXPECT_NEAR(theta_put(K, S, q, r, 0, T) / expected, 1.0, 1e-13);
    };
    check(9.5e307, 2, 1.99, 0.01, 8.841294988689808e306);
    check(9.5e307, -2, -1.99, 0.01, -9.161511068640783e306);
    check(8e307, 2, 1.99, 0.01, 3.8247255187892456e307);
    // Even scaled, the two separately rounded products would coincide.
    check(9e307, 3, 2.7, 1e-40, 5.788526536794186e291);
    // The undiscounted products agree exactly, but the carry is nonzero.
    check(5e307, 4, 2, 1e-20, 4e288);
}

TEST(BlackScholesGreeks, PutDeltaRetainsRepresentableTail) {
    // Choose S so d1=x. Bound the small probability via Mills' inequalities,
    // without evaluating the CDF or using an absolute tolerance near zero.
    for (const double x : {9.0, 12.0, 20.0}) {
        constexpr double vol = 0.2;
        const double spot = std::exp(vol * (x - vol / 2));
        const double probability = -delta_put(spot, 1, 0, 0, vol, 1);
        const double density = normal_pdf(x);
        EXPECT_GT(probability, density * x / (1 + x * x));
        EXPECT_LT(probability, density / x);
    }
}

TEST(BlackScholes, DiscountBeforeFormingAnUnrepresentableForward) {
    EXPECT_DOUBLE_EQ(call_price(100, 100, 800, 0, 0, 1), 100);
    EXPECT_DOUBLE_EQ(put_price(100, 100, 800, 0, 0, 1), 0);
    EXPECT_DOUBLE_EQ(put_price(100, 100, 0, 800, 0, 1), 100);
}

TEST(BlackScholes, TimeValueBelowOneTick) {
    // At equal spot and strike the exact call and put are S erf(sigma / sqrt(8)).
    for (double v : {1e-17, 1e-12, 1e-6, 1e-4}) {
        const double fair = 100 * std::erf(v / std::sqrt(8.0));
        EXPECT_NEAR(call_price(100, 100, 0, 0, v, 1), fair, 2e-14 * fair);
        EXPECT_NEAR(put_price(100, 100, 0, 0, v, 1), fair, 2e-14 * fair);
    }
    // Prices from the closed form with 90 decimal digits and the same binary64 inputs.
    // At this scale the next representable strike is two price units higher.
    constexpr double s = 1e16;
    EXPECT_NEAR(call_price(s, s + 2, 0, 0, 2e-16, 1), .16663094117537264, 3e-15);
    EXPECT_NEAR(put_price(s, s + 2, 0, 0, 2e-16, 1), 2.1666309411753726, 3e-15);
    EXPECT_NEAR(call_price(s, s + 2, 0, 0, 1e-17, 1), 1.3700124947296747e-91, 3e-103);
    const double d = .5 * std::erfc(1 / std::sqrt(2.0));
    EXPECT_NEAR(delta_call(s, s + 2, 0, 0, 2e-16, 1), d, 1e-14);
}
