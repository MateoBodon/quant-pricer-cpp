#include "quant/heston.hpp"
#include "quant/black_scholes.hpp"
#include "quant/math.hpp"
#include "quant/stats.hpp"

#include <pcg_random.hpp>

#include <algorithm>
#include <cmath>
#include <complex>
#include <limits>
#include <numbers>
#include <random>
#include <stdexcept>
#include <vector>

namespace quant::heston {

namespace {

void validate_inputs(const MarketParams& m, const Params& h) {
    for (double x : {m.spot, m.strike, m.rate, m.dividend, m.time, h.v0, h.kappa, h.theta, h.sigma, h.rho})
        if (!std::isfinite(x))
            throw std::invalid_argument("Heston inputs must be finite");
    if (m.spot <= 0 || m.strike <= 0 || m.time < 0 || h.kappa < 0 || h.theta < 0 || h.sigma < 0 || h.v0 < 0 ||
        std::abs(h.rho) > 1)
        throw std::invalid_argument("Heston requires positive spot and strike, nonnegative time and "
                                    "variance parameters, and correlation between -1 and 1");
}

bool fixed_variance(const Params& h) { return h.sigma == 0 || (h.v0 == 0 && (h.kappa == 0 || h.theta == 0)); }

// g = (1 - exp(-kappa * dt)) / kappa. Compute dt - g separately near zero.
struct CirStep {
    double decay, g, level, integrated_level;

    CirStep(const Params& h, double dt) {
        const double z = h.kappa * dt;
        const double loss = -std::expm1(-z);
        decay = std::exp(-z);
        g = z == 0 ? dt : loss / h.kappa;
        level = h.theta * loss;
        const double rest = z < 1e-4 ? dt * z * (0.5 - z / 6 + z * z / 24 - z * z * z / 120) : dt - g;
        integrated_level = h.theta * rest;
    }
};

// Both QE laws have mean m and variance L * (m - level/2), where L = sigma^2 * g.
// The scale below gives the MGF domain t * L * scale < 1. In the quadratic
// case V' = (sqrt(center) + sqrt(c) Z)^2, scale = 2c/L. In the other case
// a nonzero draw is exponential with mean L * scale.
struct QeLaw {
    double mean, scale, center;
    bool exponential;
};

// Bound the preflight arithmetic without changing the rounding mode or
// the stock and variance draws. Each elementary result widens by one ulp.
struct Bounds {
    double lo, hi;

    Bounds(double x) : Bounds(x, x) {}
    Bounds(double lower, double upper) : lo(lower), hi(upper) {
        if (!(std::isfinite(lo) && std::isfinite(hi) && lo <= hi))
            throw std::range_error("QE moment bound is outside the numerical range");
    }

    static Bounds outward(double lower, double upper) {
        constexpr double inf = std::numeric_limits<double>::infinity();
        return {std::nextafter(lower, -inf), std::nextafter(upper, inf)};
    }

    Bounds including(double x) const {
        if (!std::isfinite(x))
            throw std::range_error("Nonfinite QE step coefficient");
        return {std::min(lo, x), std::max(hi, x)};
    }

    Bounds positive_part() const { return {std::max(0.0, lo), std::max(0.0, hi)}; }

    Bounds root() const { return outward(std::sqrt(lo), std::sqrt(hi)); }

    friend Bounds operator+(Bounds a, Bounds b) { return outward(a.lo + b.lo, a.hi + b.hi); }
    friend Bounds operator-(Bounds a, Bounds b) { return outward(a.lo - b.hi, a.hi - b.lo); }

    friend Bounds operator*(Bounds a, Bounds b) {
        const auto [low, high] = std::minmax({a.lo * b.lo, a.lo * b.hi, a.hi * b.lo, a.hi * b.hi});
        return outward(low, high);
    }

    friend Bounds operator/(Bounds a, Bounds b) {
        if (b.lo <= 0)
            throw std::domain_error("Cannot separate a QE moment denominator from zero");
        const auto [low, high] = std::minmax({a.lo / b.lo, a.lo / b.hi, a.hi / b.lo, a.hi / b.hi});
        return outward(low, high);
    }
};

struct CirBounds {
    Bounds decay, duration;
};

// Bound exp(-z) and (1-exp(-z))/z without assuming an error limit for libm.
// At 0 <= z <= 1/2 the alternating series after any nested factor has
// remaining multiplier in [0,1]. Double back with f(2z)=f(z)(1+exp(-z))/2.
CirBounds bound_cir(Bounds dt, double kappa) {
    if (kappa == 0)
        return {1, dt};
    Bounds z = (kappa * dt).positive_part();
    int halves = 0;
    while (z.hi > 0.5) {
        z = (0.5 * z).positive_part();
        ++halves;
    }
    Bounds f(0, 1);
    for (int k = 18; k >= 2; --k)
        f = 1 - z * f / k;
    Bounds x = 1 - z * f;
    for (int i = 0; i < halves; ++i) {
        f = 0.5 * f * (1 + x);
        x = (x * x).positive_part();
    }
    return {x, dt * f};
}

// For y = m/L >= h = level/L, psi = (y - h/2)/y². The exponential
// scale increases to 5/4 times y at the psi=1.5 boundary. The quadratic
// scale is monotone on its domain and tends to 1/2 at infinity.
double all_state_scale(Bounds level, Bounds L) {
    const auto discriminant = (1 - 3 * (level / L)).positive_part();
    const auto edge = (1 + discriminant.root()) / 3;
    return std::max(0.5, (1.25 * edge).hi);
}

double initial_scale(Bounds mean, Bounds level, Bounds L, double worst) {
    if (mean.lo <= 0)
        return worst;
    const auto ratio = 1 - 0.5 * (level / mean);
    const auto psi = L * ratio / mean;
    if (psi.lo > 1.5)
        return (0.5 * (mean / L + ratio)).hi;
    if (psi.hi <= 1.5)
        return (ratio / (1 + (1 - 0.5 * psi).root())).hi;
    // The scales jump at the switch. A rounded comparison can pick the
    // smaller one even when the exact inputs require the exponential law.
    return worst;
}

// Andersen's quadratic-exponential scheme with martingale correction
// (Journal of Computational Finance 11(3), 2008), equal endpoint weights.
struct QeStep {
    CirStep cir;
    double L, scaled_tilt, coupling, variance_weight;

    QeStep(const Params& h, double dt) : cir(h, dt), L(h.sigma * (h.sigma * cir.g)) {
        // Trapezoidal integrated variance in the Heston log-stock equation.
        // The variance endpoint enters the exponential correction with A =
        // rho/sigma * (1 + kappa*dt/2) - rho²*dt/4. Store sigma*A and L*A.
        coupling = h.rho * (1 + 0.5 * h.kappa * dt - 0.25 * h.rho * h.sigma * dt);
        variance_weight = 0.5 * dt * (1 - h.rho * h.rho);
        scaled_tilt = coupling * (h.sigma * cir.g);
    }

    QeLaw law(double v) const {
        const double m = cir.decay * v + cir.level;
        if (!std::isfinite(m))
            throw std::overflow_error("Nonfinite conditional variance in the QE step");
        if (m == 0 && v > 0)
            throw std::range_error("Conditional QE variance underflow");
        if (m == 0)
            return {0, 0, 0, false};
        const double ratio = 1 - 0.5 * (cir.level / m);
        const double psi = L * ratio / m;
        if (psi > 1.5)
            return {m, 0.5 * (m / L + ratio), 0, true};
        const double root = std::sqrt(1 - 0.5 * psi);
        return {m, ratio / (1 + root), m * root, false};
    }

    // Work backwards before drawing any paths. With B the growth rate in
    // variance of the remaining stock second moment, the required MGF
    // argument is 2A + variance_weight + B. Checking one step alone misses B.
    void check_moments(const McParams& p) const {
#if defined(__FAST_MATH__) || defined(_M_FP_FAST)
        throw std::domain_error("QE moment bounds require IEEE floating-point arithmetic");
#endif
        if (!(std::numeric_limits<double>::is_iec559 && L >= std::numeric_limits<double>::min()))
            throw std::range_error("QE step is outside the supported numerical range");
        if (coupling == 0 && variance_weight == 0)
            throw std::domain_error("This QE grid cancels the stock shock. Use finer steps.");

        // Enclose the real-valued coefficients at the supplied inputs and
        // include the rounded coefficients actually used by the path code.
        const Bounds dt = Bounds(p.mkt.time) / p.num_steps;
        const Bounds sigma = p.h.sigma, rho = p.h.rho;
        const auto exact = bound_cir(dt, p.h.kappa);
        const auto x = exact.decay.including(cir.decay);
        const auto g = exact.duration.including(cir.g);
        const auto length = (sigma * (sigma * g)).including(L);
        const auto level = (p.h.theta * (p.h.kappa * g)).positive_part().including(cir.level);
        const auto tilt = rho * (1 + 0.5 * (p.h.kappa * dt) - 0.25 * rho * sigma * dt);
        const auto r = (tilt * (sigma * g)).including(scaled_tilt);
        const auto w = (0.5 * dt * (1 - rho * rho)).positive_part().including(variance_weight);
        const auto d = length * w;
        const double worst = all_state_scale(level, length);
        const double first =
            std::max(initial_scale(x * p.h.v0 + level, level, length, worst), law(p.h.v0).scale);

        Bounds future = 0; // L * B
        for (int i = p.num_steps - 1; i >= 0; --i) {
            const auto extra = d + future;
            const auto t = 2 * r + extra;
            const double scale = i == 0 ? first : worst;
            if ((t.positive_part() * scale).hi >= 1)
                throw std::domain_error("QE cannot certify a finite payoff variance on this grid. "
                                        "Check the horizon and parameters or try finer steps.");
            if (i == 0)
                break;
            // At large v, log M_v(s/L) = decay * v/L * f(s) + O(1),
            // f(s) = s/(1-s/2). Carry rounding through each application of
            // f(t) - 2f(r), including both endpoints of a negative r.
            future = d + x / (1 - r) * (extra / (1 - 0.5 * t) + (r * r).positive_part() / (1 - 0.5 * r));
        }
    }

    // Update v and return a log-stock shock with conditional exponential
    // mean one. Subtract log M_v(A) exactly for the selected QE law.
    double advance(double& v, double z, double u, double independent) const {
        const QeLaw q = law(v);
        const double previous = v;
        const double tilt = scaled_tilt * q.scale;
        double shock;
        if (q.exponential) {
            const double width = L * q.scale;
            const double mass = q.mean / width;
            // Invert the exponential survival function above the atom at zero.
            const double survival = 1 - u;
            const double draw = survival < mass ? std::log1p((mass - survival) / survival) : 0;
            v = width * draw;
            shock = tilt * draw - std::log1p(mass * tilt / (1 - tilt));
        } else {
            const double root = std::sqrt(q.center) + std::sqrt(0.5 * L * q.scale) * z;
            v = root * root;
            // Expand A*V' - log M(A) so that the large constant A*center
            // cancels algebraically, including in the small-sigma limit.
            const double noise = coupling * std::sqrt(2 * cir.g * q.scale * q.center);
            shock = noise * z + 0.5 * (tilt * z * z + std::log1p(-tilt) - noise * noise / (1 - tilt));
        }
        const double residual = variance_weight * previous + variance_weight * v;
        return shock + std::sqrt(residual) * independent - 0.5 * residual;
    }
};

inline std::complex<double> iunit() { return std::complex<double>(0.0, 1.0); }

// The two contours use u=t-ic with c=0 or 1/2. Expanding the
// discriminant avoids subtracting terms of order (sigma*t)^2 near |rho|=1.
std::complex<double> riccati_root(double t, double c, double a, const Params& h) {
    const double st = h.sigma * t;
    const double re = a * a + (h.sigma * c) * (h.sigma * (1 - c)) + ((1 - h.rho) * st) * ((1 + h.rho) * st);
    const double im = st * std::fma(-2 * h.rho, a, h.sigma * (1 - 2 * c));
    return std::sqrt(std::complex<double>(re, im));
}

inline std::complex<double> heston_log_phi(std::complex<double> u, double S0, double r, double q, double T,
                                           const Params& h) {
    using cd = std::complex<double>;
    const cd i = iunit();
    const cd iu = i * u;
    const double kappa = h.kappa;
    const double theta = h.theta;
    const double sigma = h.sigma;
    const double rho = h.rho;
    const double v0 = h.v0;

    // Rationalize (b-d)/sigma² before subtracting nearly equal roots.
    // The logarithm in the Riccati coefficient is log(1+w). Factoring
    // out w keeps both coefficients regular as sigma approaches zero.
    const cd b = kappa - rho * sigma * iu;
    const cd q2 = iu + u * u;
    const cd d = riccati_root(u.real(), -u.imag(), b.real(), h);
    const cd loading = -q2 / (b + d);
    const cd z = -d * T;
    const cd step =
        std::abs(z) < 1e-4 ? T * (1.0 + z * (0.5 + z * (1.0 / 6.0 + z / 24.0))) : (1.0 - std::exp(z)) / d;
    const cd w = 0.5 * sigma * sigma * loading * step;
    const cd ratio = std::abs(w) < 1e-4 ? 1.0 - w * (0.5 - w * (1.0 / 3.0 - w / 4.0)) : std::log(1.0 + w) / w;
    const cd C = iu * (std::log(S0) + (r - q) * T) + kappa * theta * loading * (T - step * ratio);
    const cd D = -0.5 * q2 * step / (1.0 + w);
    return C + D * v0;
}

// Gauss-Legendre quadrature on [-1,1]. The reflected nodes have equal weights.
// Computed from the roots of P_n and 2 / ((1-x*x) P_n'(x)^2).
struct Node {
    double x, weight;
};
constexpr Node order8[] = {
    {0.1834346424956498, 0.362683783378362},
    {0.525532409916329, 0.31370664587788727},
    {0.7966664774136267, 0.22238103445337448},
    {0.9602898564975363, 0.10122853629037626},
};
constexpr Node order16[] = {
    {0.09501250983763744, 0.1894506104550685},  {0.2816035507792589, 0.18260341504492358},
    {0.45801677765722737, 0.16915651939500254}, {0.6178762444026438, 0.14959598881657674},
    {0.755404408355003, 0.12462897125553388},   {0.8656312023878318, 0.09515851168249279},
    {0.9445750230732326, 0.062253523938647894}, {0.9894009349916499, 0.027152459411754096},
};

// Subtract the lognormal transform with the same expected integrated variance.
// With log-forward moneyness m, the Lewis correction to the call is
// -sqrt(spot_pv * strike_pv)/pi times the integral below.
struct FourierCorrection {
    const Params& h;
    double T, variance, m, target;
    int panels_left = 8192;

    double integrand(double u) const {
        using cd = std::complex<double>;
        const double radius = u * u + .25;
        const cd z = heston_log_phi(cd(u, -.5), 1., 0., 0., T, h);
        const double control = -.5 * variance * radius;
        // Near the origin both transforms are close to one. Take their
        // difference before rounding either exponential to one.
        const double amplitude = std::exp(z.real());
        const double delta = z.real() - control;
        const double difference =
            delta > 0 ? -amplitude * std::expm1(-delta) : std::exp(control) * std::expm1(delta);
        const double half_sine = std::sin(.5 * z.imag());
        const double real = difference - 2 * amplitude * half_sine * half_sine;
        const double imag = amplitude * std::sin(z.imag());
        const double phase = u * m;
        return (real * std::cos(phase) - imag * std::sin(phase)) / radius;
    }

    // Two upper bounds on the transform modulus beyond u. First use the
    // Laplace transform of integrated variance and the independent stock
    // shock. The CIR loading is concave in time, so its integral is at
    // least T/2 times its terminal value.
    double tail(double u) const {
        const double radius = u * u + .25;
        const double lambda = (1 - h.rho) * (1 + h.rho) * radius;
        const double amount = h.v0 + .5 * h.kappa * h.theta * T;
        double rate = 0;
        if (lambda > 0) {
            const double g = std::hypot(h.kappa, h.sigma * std::sqrt(2 * lambda));
            const double z = g * T;
            rate = lambda * (-std::expm1(-z)) / (g + h.kappa + (g - h.kappa) * std::exp(-z));
        }
        // At unit correlation the first bound gives no decay. Bound the
        // real Riccati loading directly on the second half of the contract.
        // The proof and the limits of the quadrature check are in the guide.
        const double a = h.kappa - .5 * h.rho * h.sigma;
        const double x = riccati_root(u, .5, a, h).real();
        const double lower = a + std::max(.7 * x, 2 / T);
        const double upper = (std::hypot(a, h.rho * h.sigma * u) + std::numbers::sqrt2 * (x + 4 / T)) / u;
        if (!std::isfinite(lower) || !std::isfinite(upper) || !(upper > 0) ||
            !(amount > 0 && std::isfinite(amount)) || !std::isfinite(rate))
            throw std::domain_error("Heston tail bound is outside the numerical range");
        rate = std::max(rate, (lower / upper) / upper);
        return (std::exp(-rate * amount) + std::exp(-.5 * variance * radius)) / u;
    }

    template <std::size_t N> double integrate(const Node (&nodes)[N], double mid, double half) const {
        double sum = 0;
        for (const auto& node : nodes) {
            const double dx = half * node.x;
            sum += node.weight * (integrand(mid - dx) + integrand(mid + dx));
        }
        return half * sum;
    }

    double panel(double left, double right, double tolerance, int depth = 0) {
        if (--panels_left < 0 || depth > 24)
            throw std::domain_error("Heston integration did not resolve a frequency panel");
        const double half = .5 * (right - left), mid = left + half;
        // Subdivide oscillatory intervals even if two underresolved rules agree.
        if (2 * half * std::abs(m) <= 4 * std::numbers::pi) {
            const double low = integrate(order8, mid, half);
            const double high = integrate(order16, mid, half);
            if (!std::isfinite(low) || !std::isfinite(high))
                throw std::domain_error("Nonfinite Heston integrand");
            // Split the target between equal top-level budgets and the
            // mass of 1/(u²+1/4) on each interval. Roundoff near zero
            // otherwise defeats a purely width-based stopping test.
            const double mass = 2 * std::atan2(2 * (right - left), 1 + 4 * left * right);
            if (std::abs(high - low) <= tolerance + .5 * target * mass / std::numbers::pi)
                return high;
        }
        const double first = panel(left, mid, .5 * tolerance, depth + 1);
        const double second = panel(mid, right, .5 * tolerance, depth + 1);
        return first + second;
    }

    double evaluate() {
        double start = 0, end = std::min(8., 4. / std::sqrt(variance));
        double sum = 0;
        for (int i = 0; i < 28; ++i) {
            sum += panel(start, end, target / 64.);
            if (tail(end) <= target)
                return sum;
            start = end;
            end *= 2;
        }
        throw std::domain_error("Cannot bound the remaining Heston Fourier integral");
    }
};

} // namespace

double call_analytic(const MarketParams& mkt, const Params& h) {
    validate_inputs(mkt, h);
    if (mkt.time == 0)
        return std::max(0.0, mkt.spot - mkt.strike);
    const double spot_pv = mkt.spot * std::exp(-mkt.dividend * mkt.time);
    const double strike_pv = mkt.strike * std::exp(-mkt.rate * mkt.time);
    if (!(spot_pv > 0 && std::isfinite(spot_pv)))
        throw std::domain_error("Discounted spot is outside the numerical range");
    if (!(strike_pv > 0 && std::isfinite(strike_pv)))
        throw std::domain_error("Discounted strike is outside the numerical range");
    constexpr double slack = 64 * std::numeric_limits<double>::epsilon();
    const CirStep step(h, mkt.time);
    const double variance = step.g * h.v0 + step.integrated_level;
    const double vol = std::sqrt(variance / mkt.time);
    if (!std::isfinite(vol))
        throw std::overflow_error("Integrated variance is outside the numerical range");
    double price = quant::bs::call_price(mkt.spot, mkt.strike, mkt.rate, mkt.dividend, vol, mkt.time);
    if (!fixed_variance(h)) {
        if (!(variance > 0))
            throw std::domain_error("Heston expected variance is below floating-point range");
        const double scale = std::sqrt(spot_pv) * std::sqrt(strike_pv);
        const double m = std::log(spot_pv) - std::log(strike_pv);
        const double tolerance = 2e-14 * (std::min(spot_pv, strike_pv) / scale);
        FourierCorrection integral{h, mkt.time, variance, m, tolerance};
        price -= scale * (integral.evaluate() / std::numbers::pi);
    }
    const double intrinsic = std::max(0.0, spot_pv - strike_pv);
    if (!std::isfinite(price) || price < intrinsic - slack * spot_pv || price > spot_pv + slack * spot_pv)
        throw std::domain_error("Heston call outside discounted price bounds");
    return std::clamp(price, intrinsic, spot_pv);
}

double put_analytic(const MarketParams& mkt, const Params& h) {
    const double forward_pv =
        mkt.spot * std::exp(-mkt.dividend * mkt.time) - mkt.strike * std::exp(-mkt.rate * mkt.time);
    return call_analytic(mkt, h) - forward_pv;
}

std::complex<double> characteristic_function(double u, const MarketParams& mkt, const Params& h) {
    validate_inputs(mkt, h);
    if (!std::isfinite(u))
        throw std::invalid_argument("Heston frequency must be finite");
    if (u == 0)
        return {1.0, 0.0};
    std::complex<double> value;
    if (mkt.time == 0 || fixed_variance(h)) {
        const CirStep step(h, mkt.time);
        const double variance = step.g * h.v0 + step.integrated_level;
        const double mean = std::log(mkt.spot) + (mkt.rate - mkt.dividend) * mkt.time - 0.5 * variance;
        value = std::exp(std::complex<double>(-0.5 * variance * u * u, mean * u));
    } else {
        value = std::exp(
            heston_log_phi(std::complex<double>(u, 0.0), mkt.spot, mkt.rate, mkt.dividend, mkt.time, h));
    }
    if (!std::isfinite(value.real()) || !std::isfinite(value.imag()))
        throw std::overflow_error("Nonfinite Heston characteristic function");
    return value;
}

CallMetrics call_metrics(const MarketParams& mkt, const Params& h) {
    const double price = call_analytic(mkt, h);
    const double a = mkt.spot * std::exp(-mkt.dividend * mkt.time);
    const double b = mkt.strike * std::exp(-mkt.rate * mkt.time);
    const double tolerance = 1e-12 * a;
    if (price - std::max(0., a - b) <= tolerance || a - price <= tolerance)
        throw std::domain_error("Heston price is too close to a bound to infer volatility");
    const double iv =
        quant::bs::implied_vol_call(mkt.spot, mkt.strike, mkt.rate, mkt.dividend, mkt.time, price);
    if (!std::isfinite(iv) ||
        std::abs(quant::bs::call_price(mkt.spot, mkt.strike, mkt.rate, mkt.dividend, iv, mkt.time) - price) >
            tolerance)
        throw std::domain_error("Cannot recover Heston implied volatility from the call price");
    return {price, iv};
}

double implied_vol_call(const MarketParams& mkt, const Params& h) { return call_metrics(mkt, h).implied_vol; }

McResult call_qe_mc(const McParams& p) {
    using quant::stats::Welford;

    validate_inputs(p.mkt, p.h);
    if (p.num_paths < 2 || p.num_steps < 1)
        throw std::invalid_argument("Use at least two Heston paths or pairs and one time step");
    const bool use_counter = p.rng == quant::rng::Mode::Counter;
    const bool use_qe = p.scheme == McParams::Scheme::QE;
    const bool full_truncation = p.scheme == McParams::Scheme::FullTruncation;
    if ((!use_counter && p.rng != quant::rng::Mode::Mt19937) ||
        (!use_qe && !full_truncation && p.scheme != McParams::Scheme::Euler))
        throw std::invalid_argument("Unknown Heston sampler or discretization");
    if (p.mkt.time == 0 || fixed_variance(p.h))
        return {call_analytic(p.mkt, p.h), 0.0};

    const int steps = p.num_steps;
    const double dt = p.mkt.time / steps;
    const double sqrt_dt = std::sqrt(dt);
    const double df = std::exp(-p.mkt.rate * p.mkt.time);
    if (!(dt > 0 && df > 0 && std::isfinite(df)))
        throw std::range_error("Heston step or discount factor is outside the numerical range");
    const double rho = p.h.rho;
    const double sqrt_one_minus_rho2 = std::sqrt(1.0 - rho * rho);
    const QeStep qe(p.h, dt);
    if (use_qe)
        qe.check_moments(p);
    const std::uint64_t master_seed = p.seed ? p.seed : 0xFACEFEEDULL;
    constexpr double kUniformEps = std::numeric_limits<double>::epsilon();

    struct Draws {
        std::vector<double> z_var;
        std::vector<double> z_perp;
        std::vector<double> u;
    };

    pcg64 prng(master_seed);
    std::normal_distribution<double> normal(0.0, 1.0);
    std::uniform_real_distribution<double> uniform_dist(0.0, 1.0);

    auto generate_draws = [&](std::uint64_t path_id) {
        Draws d;
        d.z_var.resize(static_cast<std::size_t>(steps));
        d.z_perp.resize(static_cast<std::size_t>(steps));
        d.u.resize(static_cast<std::size_t>(steps));
        if (use_counter) {
            for (int s = 0; s < steps; ++s) {
                const std::uint32_t step_id = static_cast<std::uint32_t>(s);
                d.z_var[static_cast<std::size_t>(s)] =
                    quant::rng::normal(master_seed, path_id, step_id, 0U, 0U);
                d.z_perp[static_cast<std::size_t>(s)] =
                    quant::rng::normal(master_seed, path_id, step_id, 1U, 0U);
                d.u[static_cast<std::size_t>(s)] = quant::rng::uniform(master_seed, path_id, step_id, 2U, 0U);
            }
        } else {
            for (int s = 0; s < steps; ++s) {
                d.z_var[static_cast<std::size_t>(s)] = normal(prng);
                d.z_perp[static_cast<std::size_t>(s)] = normal(prng);
                const double u_draw = uniform_dist(prng);
                d.u[static_cast<std::size_t>(s)] = std::clamp(u_draw, kUniformEps, 1.0 - kUniformEps);
            }
        }
        return d;
    };

    auto make_antithetic = [kUniformEps](const Draws& base) {
        Draws anti = base;
        for (std::size_t i = 0; i < anti.z_var.size(); ++i) {
            anti.z_var[i] = -base.z_var[i];
            anti.z_perp[i] = -base.z_perp[i];
            anti.u[i] = std::clamp(1.0 - base.u[i], kUniformEps, 1.0 - kUniformEps);
        }
        return anti;
    };

    auto evolve_path = [&](const Draws& draws) {
        double logS = std::log(p.mkt.spot);
        double v = p.h.v0;
        for (int s = 0; s < steps; ++s) {
            const std::size_t idx = static_cast<std::size_t>(s);
            const double z_var = draws.z_var[idx];
            const double z_perp = draws.z_perp[idx];
            const double u = draws.u[idx];

            if (use_qe) {
                logS += (p.mkt.rate - p.mkt.dividend) * dt + qe.advance(v, z_var, u, z_perp);
            } else {
                // Both Euler methods evaluate the coefficients at v+. Full
                // truncation carries a negative proposal into the next step.
                const double positive = std::max(v, 0.0);
                const double sqrt_v = std::sqrt(positive);
                const double dW_var = sqrt_dt * z_var;
                const double dW_perp = sqrt_dt * z_perp;
                const double next = v + p.h.kappa * (p.h.theta - positive) * dt + p.h.sigma * sqrt_v * dW_var;
                if (!std::isfinite(next))
                    throw std::overflow_error("Nonfinite Euler variance");
                const double z_star = rho * dW_var + sqrt_one_minus_rho2 * dW_perp;
                logS += (p.mkt.rate - p.mkt.dividend - 0.5 * positive) * dt + sqrt_v * z_star;
                v = full_truncation ? next : std::max(next, 0.0);
            }
            if (!std::isfinite(logS) || !std::isfinite(v))
                throw std::overflow_error("Nonfinite Heston state");
        }
        const double payoff = df * std::max(0.0, std::exp(logS) - p.mkt.strike);
        if (!std::isfinite(payoff))
            throw std::overflow_error("Nonfinite Heston payoff");
        return payoff;
    };

    Welford acc;
    for (std::uint64_t path = 0; path < p.num_paths; ++path) {
        Draws base = generate_draws(path);
        double sample = evolve_path(base);
        if (p.antithetic) {
            Draws anti = make_antithetic(base);
            const double anti_sample = evolve_path(anti);
            sample = 0.5 * sample + 0.5 * anti_sample;
        }
        acc.add(sample);
    }

    const double price = acc.mean;
    const double se = std::sqrt(acc.variance() / static_cast<double>(acc.count));
    if (!std::isfinite(price) || !std::isfinite(se))
        throw std::overflow_error("Nonfinite Heston estimate or standard error");
    return McResult{price, se};
}

} // namespace quant::heston
