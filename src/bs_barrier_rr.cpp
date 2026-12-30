#include "quant/bs_barrier.hpp"

#include "barrier_contract.hpp"
#include "lognormal.hpp"
#include "mills.hpp"
#include "quant/black_scholes.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace quant::bs {

namespace {

struct RrContext {
    double S;
    double K;
    double B;
    double r;
    double q;
    double sigma;
    double T;
    double disc_r;
    double disc_q;
    double sigma_sqrt_T;
    double mu;
    double mu_sigma;
    double log_barrier;
    double rebate;

    RrContext(double S_, double K_, double B_, double r_, double q_, double sigma_, double T_, double rebate_)
        : S(S_), K(K_), B(B_), r(r_), q(q_), sigma(sigma_), T(T_), disc_r(std::exp(-r_ * T_)),
          disc_q(std::exp(-q_ * T_)), sigma_sqrt_T(sigma_ * std::sqrt(T_)),
          mu((r_ - q_ - 0.5 * sigma_ * sigma_) / (sigma_ * sigma_)), mu_sigma((1.0 + mu) * sigma_sqrt_T),
          log_barrier(lognormal::log_ratio(B_, S_)), rebate(rebate_) {}

    static double cdf(double x) { return normal_cdf(x); }

    double A(double phi) const {
        const bs::Params p{S, K, r, q, sigma, T};
        return phi > 0 ? bs::call_price(p) : bs::put_price(p);
    }

    // Four large terms cancel as the strike approaches the barrier.
    // Integrate the same reflected density over the short surviving
    // interval instead. y is the terminal log distance from the barrier.
    double short_interval(double eta, double h) const {
        struct Point {
            double node, weight;
        };
        // Positive nodes and weights of the 12-point Gauss–Legendre rule.
        constexpr Point points[] = {
            {0.1252334085114689, 0.24914704581340277}, {0.3678314989981802, 0.2334925365383548},
            {0.5873179542866175, 0.20316742672306592}, {0.7699026741943047, 0.16007832854334622},
            {0.9041172563704749, 0.10693932599531843}, {0.9815606342467192, 0.04717533638651183}};
        const double x = std::abs(log_barrier);
        const double width = sigma_sqrt_T;
        const double mean = x + eta * mu * width * width;
        double sum = 0.;
        for (const auto& [node, weight] : points) {
            for (double sign : {-1., 1.}) {
                const double y = .5 * h * (1. + sign * node);
                const double payoff = K * std::abs(std::expm1(eta * (y - h)));
                const double survive = -std::expm1(-2. * (x / width) * (y / width));
                sum += weight * payoff * survive * normal_pdf((y - mean) / width);
            }
        }
        return .5 * (h / width) * disc_r * sum;
    }

    double Bf(double phi) const {
        const double x2 = -log_barrier / sigma_sqrt_T + mu_sigma;
        const double N1 = cdf(phi * x2);
        const double N2 = cdf(phi * (x2 - sigma_sqrt_T));
        return phi * (S * disc_q * N1 - K * disc_r * N2);
    }

    // A large image weight and a tiny normal tail may each be outside
    // double range. Complete the square before either is evaluated.
    double image_cdf(double eta, double drift, double offset) const {
        const double a = (log_barrier + offset) / sigma_sqrt_T;
        const double b = drift * sigma_sqrt_T;
        const double z = eta * (a + b);
        if (drift * log_barrier > 0. && z < 0.)
            return normal_pdf(a - b) * std::exp(-2. * drift * offset) * lognormal::mills_ratio(-z);
        return std::exp(2. * drift * log_barrier) * cdf(z);
    }

    double image(double eta, double phi, double offset) const {
        const double stock = S * disc_q * image_cdf(eta, mu + 1., offset);
        const double cash = K * disc_r * image_cdf(eta, mu, offset);
        return phi * (stock - cash);
    }

    double C(double eta, double phi) const { return image(eta, phi, lognormal::log_ratio(B, K)); }

    double D(double eta, double phi) const { return image(eta, phi, 0.); }

    double E(double eta) const {
        if (rebate == 0.)
            return 0.;
        const double survival =
            cdf(eta * (mu * sigma_sqrt_T - log_barrier / sigma_sqrt_T)) - image_cdf(eta, mu, 0.);
        return rebate * disc_r * survival;
    }

    double F(double eta) const {
        if (rebate <= 0.0) {
            return 0.0;
        }
        // Drift uses r - q, but the rebate is discounted at r. Use the
        // equivalent form with q for negative rates to avoid cancellation.
        const double tilt =
            r >= 0. ? mu * mu + 2. * r / (sigma * sigma) : (mu + 1.) * (mu + 1.) + 2. * q / (sigma * sigma);
        if (tilt < 0.)
            throw std::domain_error("No real first-passage tilt for the knock-out rebate. Use the PDE.");
        const double lambda = std::sqrt(tilt);
        const double distance = log_barrier / sigma_sqrt_T;
        // For either sign, (mu ± lambda) log(B/S) - z²/2 equals
        // -(distance - mu * sigma_sqrt_T)²/2 - rT. This avoids inf * 0.
        const double density = disc_r * normal_pdf(distance - mu * sigma_sqrt_T);
        auto term = [&](double sign) {
            const double z = eta * (distance + sign * lambda * sigma_sqrt_T);
            if (z < 0.)
                return density * lognormal::mills_ratio(-z);
            // Rationalize the small difference when mu and lambda nearly cancel.
            const double exponent =
                sign * mu < 0. ? (-2. * r / (sigma * sigma)) / (mu - sign * lambda) : mu + sign * lambda;
            return std::exp(exponent * log_barrier) * cdf(z);
        };
        return rebate * (term(1.) + term(-1.));
    }
};

double quote(const RrContext& ctx, OptionType opt, const BarrierSpec& barrier) {
    const double K = ctx.K;
    switch (opt) {
    case OptionType::Call:
        switch (barrier.type) {
        case BarrierType::DownIn:
            if (K >= barrier.B)
                return ctx.C(1.0, 1.0) + ctx.E(1.0);
            return ctx.A(1.0) - ctx.Bf(1.0) + ctx.D(1.0, 1.0) + ctx.E(1.0);
        case BarrierType::UpIn:
            if (K >= barrier.B)
                return ctx.A(1.0) + ctx.E(-1.0);
            return ctx.Bf(1.0) - ctx.C(-1.0, 1.0) + ctx.D(-1.0, 1.0) + ctx.E(-1.0);
        case BarrierType::DownOut:
            if (K >= barrier.B)
                return ctx.A(1.0) - ctx.C(1.0, 1.0) + ctx.F(1.0);
            return ctx.Bf(1.0) - ctx.D(1.0, 1.0) + ctx.F(1.0);
        case BarrierType::UpOut:
            if (K >= barrier.B)
                return ctx.F(-1.0);
            return ctx.A(1.0) - ctx.Bf(1.0) + ctx.C(-1.0, 1.0) - ctx.D(-1.0, 1.0) + ctx.F(-1.0);
        }
        break;
    case OptionType::Put:
        switch (barrier.type) {
        case BarrierType::DownIn:
            if (K > barrier.B)
                return ctx.Bf(-1.0) - ctx.C(1.0, -1.0) + ctx.D(1.0, -1.0) + ctx.E(1.0);
            return ctx.A(-1.0) + ctx.E(1.0);
        case BarrierType::UpIn:
            if (K >= barrier.B)
                return ctx.A(-1.0) - ctx.Bf(-1.0) + ctx.D(-1.0, -1.0) + ctx.E(-1.0);
            return ctx.C(-1.0, -1.0) + ctx.E(-1.0);
        case BarrierType::DownOut:
            if (K > barrier.B)
                return ctx.A(-1.0) - ctx.Bf(-1.0) + ctx.C(1.0, -1.0) - ctx.D(1.0, -1.0) + ctx.F(1.0);
            return ctx.F(1.0);
        case BarrierType::UpOut:
            if (K >= barrier.B)
                return ctx.Bf(-1.0) - ctx.D(-1.0, -1.0) + ctx.F(-1.0);
            return ctx.A(-1.0) - ctx.C(-1.0, -1.0) + ctx.F(-1.0);
        }
        break;
    }

    throw std::logic_error("Unsupported barrier configuration");
}

} // namespace

double reiner_rubinstein_price(OptionType opt, const BarrierSpec& barrier, double S, double K, double r,
                               double q, double sigma, double T) {
    const barrier_detail::Contract term{opt, barrier, S, K, r, q, sigma, T};
    if (auto settled = term.resolved())
        return barrier_detail::finite_price(settled->price);

    const RrContext ctx(S, K, barrier.B, r, q, sigma, T, barrier.rebate);
    const bool bounded =
        term.up() ? opt == OptionType::Call && K < barrier.B : opt == OptionType::Put && K > barrier.B;
    if (bounded) {
        const double h = std::abs(lognormal::log_ratio(K, barrier.B));
        const double w = ctx.sigma_sqrt_T;
        // Resolve both the normal kernel and the survival factor on [0,h].
        if (h <= w && (h / w) * (std::abs(ctx.log_barrier) / w) <= 1.) {
            const double eta = term.up() ? -1. : 1.;
            const double out = ctx.short_interval(eta, h);
            const double value = term.knock_in() ? ctx.A(-eta) - out + ctx.E(eta) : out + ctx.F(eta);
            return barrier_detail::finite_price(value);
        }
    }
    return barrier_detail::finite_price(quote(ctx, opt, barrier));
}

} // namespace quant::bs
