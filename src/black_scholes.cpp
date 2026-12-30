#include "quant/black_scholes.hpp"
#include "lognormal.hpp"
#include "mills.hpp"
#include <algorithm>
#include <limits>

namespace quant::bs {
namespace {

// The call and put share both their time value and their distance from the
// upper bound. Work on the smaller of those two amounts when inverting.
struct BlackPrice {
    const double stock, strike, small, large;
    double log_ratio, spread;

    BlackPrice(double S, double K, double r, double q, double T)
        : stock(S * std::exp(-q * T)), strike(K * std::exp(-r * T)), small(std::min(stock, strike)),
          large(std::max(stock, strike)) {
        // Preserve carry that would round away in the ratio of the present values.
        const double high = std::max(S, K), low = std::min(S, K);
        const double ratio = high / low;
        const double base = high - low < .5 * low  ? std::log1p((high - low) / low)
                            : std::isfinite(ratio) ? std::log(ratio)
                                                   : std::log(high) - std::log(low);
        double m = std::fma(r - q, T, S < K ? -base : base);
        if (!std::isfinite(m))
            m = lognormal::log_ratio(stock, strike);
        log_ratio = std::abs(m);

        // Near the forward strike, subtracting two rounded legs can erase the
        // entire spread. Recover it before adding the common time value.
        spread = stock - strike;
        if (log_ratio < lognormal::narrow_width)
            spread = r == q ? (S - K) * std::exp(-r * T) : std::copysign(small * std::expm1(log_ratio), m);
    }

    double intrinsic(bool call) const { return spread == 0 ? 0. : std::max(call ? spread : -spread, 0.); }
    double limit(bool call) const { return call ? stock : strike; }

    // The derivative with respect to total standard deviation w is small * phi(x).
    double x(double w) const { return log_ratio / w - w * .5; }

    double amount(double w, bool gap) const {
        if (log_ratio == 0) {
            if (w < 1e-8)
                return gap ? small * std::erfc(w / std::sqrt(8.)) : (small * normal_pdf(0)) * w;
            return small * (gap ? std::erfc(w / std::sqrt(8.)) : std::erf(w / std::sqrt(8.)));
        }
        const double left = x(w);
        const double right = log_ratio / w + w * .5;
        if (left < -.25) {
            // The gap includes both tails. The second term uses
            // large * phi(right) = small * phi(left) even if Phi(-right) underflows.
            const double distance =
                small * (normal_cdf(left) + normal_pdf(left) * lognormal::mills_ratio(right));
            return gap ? distance : small - distance;
        }
        if (left > 64)
            return gap ? small : 0.;
        // The out-of-the-money price is small * phi(left) * (R(left)-R(right)).
        // Carry the known argument difference w even when left and right round alike.
        const double scale = left < 36
                                 ? small * normal_pdf(left)
                                 : normal_pdf(0) * std::exp(std::fma(-.5 * left, left, std::log(small)));
        const double value = (scale * lognormal::mills_slope(left, right)) * w;
        return gap ? small - value : value;
    }
};

double vanilla_price(double S, double K, double r, double q, double sigma, double T, bool call) {
    if (T <= 0)
        return std::max(call ? S - K : K - S, 0.);
    const BlackPrice option(S, K, r, q, T);
    const double intrinsic = option.intrinsic(call);
    const double w = sigma * std::sqrt(T);
    if (w <= 0 || option.small == 0)
        return intrinsic;
    if (option.x(w) < -.25)
        return option.limit(call) - option.amount(w, true);
    return intrinsic + option.amount(w, false);
}

// At the forward strike, take the midpoint of the one-sided slopes.
double exercise_weight(double S, double K, double r, double q, double T, bool call) {
    const double forward = S * std::exp((r - q) * T);
    if (forward == K) {
        return call ? 0.5 : -0.5;
    }
    return call ? (forward > K ? 1.0 : 0.0) : (forward < K ? -1.0 : 0.0);
}

double deterministic_delta(double S, double K, double r, double q, double T, bool call) {
    const double weight = exercise_weight(S, K, r, q, T, call);
    return weight == 0.0 ? 0.0 : weight * std::exp(-q * T);
}

double deterministic_theta(double S, double K, double r, double q, double T, bool call) {
    const double weight = exercise_weight(S, K, r, q, T, call);
    if (weight == 0.0) {
        return 0.0;
    }
    // Calendar time increases as time to expiry decreases. Discount first:
    // q*S and r*K can overflow even when both discounted terms are finite.
    if (q == r) {
        return weight * ((S - K) * std::exp(-r * T)) * r;
    }
    const double strike_discount = std::exp(-r * T);
    const double strike_pv = K * strike_discount;
    if (std::abs(weight) == 0.5) {
        // At the forward strike the two discounted legs are equal.
        return (weight * strike_pv) * (q - r);
    }
    const double spot_discount = std::exp(-q * T);
    const double spot_pv = S * spot_discount;
    // Even discounted legs can overflow when multiplied by unequal rates.
    const auto needs_scaling = [](double rate, double pv) {
        const double magnitude = std::abs(rate);
        return magnitude > 1.0 && pv >= std::numeric_limits<double>::max() / magnitude;
    };
    if ((needs_scaling(q, spot_pv) || needs_scaling(r, strike_pv)) && std::isfinite(q) && std::isfinite(r) &&
        std::isfinite(spot_pv) && std::isfinite(strike_pv)) {
        // Scale both rates by the same power of two. Recover the rounding
        // error of the second product when the two products nearly cancel.
        const int shift = std::ilogb(std::max(std::abs(q), std::abs(r))) + 1;
        const double a = std::scalbn(q, -shift);
        const double b = std::scalbn(r, -shift);
        const double rounded = b * strike_pv;
        double difference = std::fma(a, spot_pv, -rounded) - std::fma(b, strike_pv, -rounded);
        if (spot_discount == 1.0 && strike_discount == 1.0) {
            // Both discounts rounded to one. Recover the lost forward carry
            // in exp(-rT) * ((a*S - b*K) + a*S*expm1((r-q)*T)).
            difference = std::fma(a * S, std::expm1((r - q) * T), difference);
        }
        return weight * std::scalbn(difference, shift);
    }
    return weight * (q * spot_pv - r * strike_pv);
}

double deterministic_rho(double S, double K, double r, double q, double T, bool call) {
    const double weight = exercise_weight(S, K, r, q, T, call);
    if (weight == 0.0) {
        return 0.0;
    }
    // Discount and apply the midpoint weight before scaling by maturity.
    const double strike_pv = K * std::exp(-r * T);
    return (weight * strike_pv) * T;
}

} // namespace

double call_price(double S, double K, double r, double q, double sigma, double T) {
    return vanilla_price(S, K, r, q, sigma, T, true);
}

double put_price(double S, double K, double r, double q, double sigma, double T) {
    return vanilla_price(S, K, r, q, sigma, T, false);
}

double delta_call(double S, double K, double r, double q, double sigma, double T) {
    if (T <= 0.0) {
        return S > K ? 1.0 : (S < K ? 0.0 : 0.5);
    }
    if (sigma <= 0.0) {
        return deterministic_delta(S, K, r, q, T, true);
    }
    const double d1v = d1(S, K, r, q, sigma, T);
    return std::exp(-q * T) * normal_cdf(d1v);
}

double delta_put(double S, double K, double r, double q, double sigma, double T) {
    if (T <= 0.0) {
        return S < K ? -1.0 : (S > K ? 0.0 : -0.5);
    }
    if (sigma <= 0.0) {
        return deterministic_delta(S, K, r, q, T, false);
    }
    const double d1v = d1(S, K, r, q, sigma, T);
    // Avoid subtracting two numbers that round to one in the upper tail.
    return -std::exp(-q * T) * normal_cdf(-d1v);
}

double gamma(double S, double K, double r, double q, double sigma, double T) {
    if (T <= 0.0 || sigma <= 0.0) {
        return 0.0;
    }
    const double d1v = d1(S, K, r, q, sigma, T);
    return std::exp(-q * T) * normal_pdf(d1v) / (S * sigma * std::sqrt(T));
}

double vega(double S, double K, double r, double q, double sigma, double T) {
    if (T <= 0.0 || sigma < 0.0) {
        return 0.0;
    }
    if (sigma == 0.0) {
        // Right derivative at zero volatility, nonzero only at the forward strike.
        return S * std::exp((r - q) * T) == K ? S * std::exp(-q * T) * normal_pdf(0.0) * std::sqrt(T) : 0.0;
    }
    const double d1v = d1(S, K, r, q, sigma, T);
    return S * std::exp(-q * T) * normal_pdf(d1v) * std::sqrt(T);
}

double theta_call(double S, double K, double r, double q, double sigma, double T) {
    if (T <= 0.0) {
        // Instantaneous expiration: only intrinsic value remains; theta undefined, return 0
        return 0.0;
    }
    if (sigma <= 0.0) {
        return deterministic_theta(S, K, r, q, T, true);
    }
    const double d1v = d1(S, K, r, q, sigma, T);
    const double d2v = d2(d1v, sigma, T);
    const double df_r = std::exp(-r * T);
    const double df_q = std::exp(-q * T);
    const double term1 = -(S * df_q * normal_pdf(d1v) * sigma) / (2.0 * std::sqrt(T));
    const double term2 = q * S * df_q * normal_cdf(d1v);
    const double term3 = -r * K * df_r * normal_cdf(d2v);
    return term1 + term2 + term3;
}

double theta_put(double S, double K, double r, double q, double sigma, double T) {
    if (T <= 0.0) {
        return 0.0;
    }
    if (sigma <= 0.0) {
        return deterministic_theta(S, K, r, q, T, false);
    }
    const double d1v = d1(S, K, r, q, sigma, T);
    const double d2v = d2(d1v, sigma, T);
    const double df_r = std::exp(-r * T);
    const double df_q = std::exp(-q * T);
    const double term1 = -(S * df_q * normal_pdf(d1v) * sigma) / (2.0 * std::sqrt(T));
    const double term2 = -q * S * df_q * normal_cdf(-d1v);
    const double term3 = +r * K * df_r * normal_cdf(-d2v);
    return term1 + term2 + term3;
}

double rho_call(double S, double K, double r, double q, double sigma, double T) {
    if (T <= 0.0) {
        return 0.0;
    }
    if (sigma <= 0.0) {
        return deterministic_rho(S, K, r, q, T, true);
    }
    const double d1v = d1(S, K, r, q, sigma, T);
    const double d2v = d2(d1v, sigma, T);
    const double df_r = std::exp(-r * T);
    return K * T * df_r * normal_cdf(d2v);
}

double rho_put(double S, double K, double r, double q, double sigma, double T) {
    if (T <= 0.0) {
        return 0.0;
    }
    if (sigma <= 0.0) {
        return deterministic_rho(S, K, r, q, T, false);
    }
    const double d1v = d1(S, K, r, q, sigma, T);
    const double d2v = d2(d1v, sigma, T);
    const double df_r = std::exp(-r * T);
    return -K * T * df_r * normal_cdf(-d2v);
}

namespace {
double implied_vol_bracketed(double S, double K, double r, double q, double T, double target, bool call) {
    constexpr double invalid = std::numeric_limits<double>::quiet_NaN();
    if (!(S > 0 && K > 0 && T > 0) || !std::isfinite(T) || !std::isfinite(target))
        return invalid;
    const BlackPrice option(S, K, r, q, T);
    if (!(option.stock > 0 && option.strike > 0) || !std::isfinite(option.stock) ||
        !std::isfinite(option.strike))
        return invalid;
    const double lower = option.intrinsic(call);
    const double upper = option.limit(call);
    if (target < lower || target >= upper)
        return invalid;
    if (target == lower)
        return 0;

    const double root_t = std::sqrt(T);
    const double time_value = target - lower;
    const bool gap = upper - target < time_value;
    const double amount = gap ? upper - target : time_value;
    const auto residual = [&](double w) {
        const double price = option.amount(w, gap);
        return gap ? amount - price : price - amount;
    };

    // Start at the ATM linear estimate or a log-moneyness scale. Double the
    // width until the quote is bracketed, even on very short maturities.
    const double k = option.log_ratio;
    double lo = 0;
    double hi = std::max(std::min(k, std::sqrt(2 * k)), time_value / (option.small * normal_pdf(0)));
    if (!(hi > 0 && std::isfinite(hi)))
        return invalid;
    while (residual(hi) < 0) {
        lo = hi;
        hi *= 2;
        if (!std::isfinite(hi))
            return invalid;
    }

    // Use Newton on the log of the selected amount far from the root.
    // Plain Newton can take hundreds of steps to reach a very small premium.
    constexpr double eps = std::numeric_limits<double>::epsilon();
    double w = hi;
    for (int iteration = 0; iteration < 100; ++iteration) {
        const double value = option.amount(w, gap);
        if (!std::isfinite(value))
            return invalid;
        const double f = gap ? amount - value : value - amount;
        const double slope = option.small * normal_pdf(option.x(w));
        if (f > 0)
            hi = w;
        else
            lo = w;
        if (std::abs(f) <= 4 * eps * amount + (eps * w) * slope || hi - lo <= 4 * eps * w) {
            // Stop on price or bracket convergence, then check the annualized
            // answer. Allow for a few ULPs of width through the local derivative.
            const double iv = w / root_t;
            const double width = iv * root_t;
            if (!(iv > 0 && std::isfinite(iv) && width > 0 && std::isfinite(width)))
                return invalid;
            const double error = std::abs(residual(width));
            if (error < amount && error <= 1e-13 * amount + (4 * eps * width) * slope)
                return iv;
            return invalid;
        }
        double step = f;
        if (value > 2 * amount)
            step = (gap ? -value : value) * (std::log(value) - std::log(amount));
        const double next = slope > 0 ? w - step / slope : lo;
        w = next > lo && next < hi ? next : lo + .5 * (hi - lo);
    }
    return invalid;
}
} // namespace

double implied_vol_call(double S, double K, double r, double q, double T, double price) {
    return implied_vol_bracketed(S, K, r, q, T, price, true);
}

double implied_vol_put(double S, double K, double r, double q, double T, double price) {
    return implied_vol_bracketed(S, K, r, q, T, price, false);
}

} // namespace quant::bs
