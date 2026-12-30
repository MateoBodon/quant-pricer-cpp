#include "quant/pde_barrier.hpp"

#include "barrier_contract.hpp"
#include "lognormal.hpp"
#include "quant/grid_utils.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace quant::pde {

namespace {

using barrier_detail::Contract;
using barrier_detail::Values;

// Use the actual spot spacings even on a uniform log grid. The same
// polynomial supplies the quote and both derivatives.
Values interpolate(const std::vector<double>& x, const std::vector<double>& y, double spot) {
    const auto upper = std::upper_bound(x.begin(), x.end(), spot);
    const auto n = static_cast<int>(x.size());
    const int i = std::clamp(static_cast<int>(upper - x.begin()) - 2, 0, std::max(0, n - 4));
    // Newton divided differences. Use the first or last stencil next to a
    // boundary, and a quadratic if the entire grid has just three nodes.
    const auto slope = [&](int j) { return (y[j + 1] - y[j]) / (x[j + 1] - x[j]); };
    const double first = slope(i);
    const double middle = slope(i + 1);
    const double second = (middle - first) / (x[i + 2] - x[i]);
    double third = 0.;
    if (n >= 4) {
        const double next = (slope(i + 2) - middle) / (x[i + 3] - x[i + 1]);
        third = (next - second) / (x[i + 3] - x[i]);
    }
    const double a = spot - x[i];
    const double b = spot - x[i + 1];
    const double c = spot - x[i + 2];
    return {y[i] + a * (first + b * (second + c * third)),
            first + (a + b) * second + (a * b + (a + b) * c) * third, 2. * (second + (a + b + c) * third)};
}

// A narrow payoff can fall wholly between adjacent nodes. Keep the
// map fixed as n changes. The central section has equal log spacing,
// with sinh tails scaled to the terminal spread or payoff interval.
grid_utils::SpaceGrid make_grid(const BarrierPdeParams& p, double lower, double upper, double strip) {
    const int n = p.grid.num_space;
    const double x = std::log(p.spot);
    const double lo = std::log(lower), hi = std::log(upper);
    const double variance = p.vol * p.vol;
    const double drift = p.rate - p.dividend - .5 * variance;
    double scale = p.vol * std::sqrt(p.time);
    double a = x;
    double b = std::clamp(x + drift * p.time, lo, hi);
    if (strip > 0. && strip < scale) {
        scale = strip;
        a = std::log(p.barrier.B);
        b = std::clamp(std::log(p.strike), lo, hi);
    }
    if (p.grid.stretch > 0. || !p.concentrate)
        return grid_utils::build_space_grid({n, lower, upper, p.strike, p.grid.stretch, true});
    if (!(scale > 0.))
        throw std::invalid_argument("Cannot resolve the payoff on a log grid");
    if (a > b)
        std::swap(a, b);
    const double start = -scale * std::asinh((a - lo) / scale);
    const double end = b - a + scale * std::asinh((hi - b) / scale);
    grid_utils::SpaceGrid grid;
    grid.spot.resize(n);
    grid.coordinate.resize(n);
    for (int i = 0; i < n; ++i) {
        const double u = start + (end - start) * i / (n - 1);
        double z = a + u;
        if (u < 0.)
            z = a + scale * std::sinh(u / scale);
        else if (u > b - a)
            z = b + scale * std::sinh((u - (b - a)) / scale);
        grid.coordinate[i] = z;
        grid.spot[i] = std::exp(z);
    }
    grid.coordinate.front() = lo;
    grid.coordinate.back() = hi;
    return grid;
}

Values knockout(const BarrierPdeParams& p, const Contract& term, bool payoff, double rebate, double strip) {
    const bool up = term.up();
    const bool call = term.option == OptionType::Call;
    const bool in = term.knock_in();
    const int m = p.grid.num_space;
    const int steps = p.grid.num_time;
    const double lower = up ? p.spot / p.grid.s_max_mult : p.barrier.B;
    const double upper = up ? p.barrier.B : p.spot * p.grid.s_max_mult;
    if (!(lower > 0. && lower < p.spot && upper > p.spot && std::isfinite(upper)))
        throw std::invalid_argument("Barrier grid does not bracket spot");

    auto grid = make_grid(p, lower, upper, strip);
    // Do not allow the log round trip to displace a contractual boundary.
    grid.spot.front() = lower;
    grid.spot.back() = upper;
    for (int i = 1; i < m; ++i) {
        if (!(grid.spot[i - 1] < grid.spot[i]))
            throw std::invalid_argument("Indistinguishable barrier grid nodes");
    }
    const int hit = up ? m - 1 : 0;
    const int far = up ? 0 : m - 1;
    std::vector<double> value(m);
    for (int i = 0; payoff && i < m; ++i) {
        const double spread = grid.spot[i] - p.strike;
        value[i] = std::max(call ? spread : -spread, 0.);
    }
    value[hit] = rebate;

    // A surviving up-and-out call or down-and-out put can finish in the
    // money only between K and B. A vanilla far value ignores this and
    // remains positive even as the interval collapses. Bound that edge
    // by both the maximum payoff and the integral of the killed density.
    const double variance = p.vol * p.vol;
    const double drift = p.rate - p.dividend - .5 * variance;
    const double distance = std::abs(lognormal::log_ratio(grid.spot[far], p.barrier.B));
    auto far_value = [&](double tau) {
        if (!payoff)
            return 0.;
        const bs::Params remote{grid.spot[far], p.strike, p.rate, p.dividend, p.vol, tau};
        const double vanilla = call ? bs::call_price(remote) : bs::put_price(remote);
        if (strip == 0.)
            return vanilla;
        // Maximize the free Gaussian density over the surviving strip.
        const double width = p.vol * std::sqrt(tau);
        const double mean = distance + (up ? -drift : drift) * tau;
        const double z = (mean - std::clamp(mean, 0., strip)) / width;
        const double h = strip / width;
        const double bound = bs::normal_pdf(z) * distance * std::max(p.strike, p.barrier.B) * h * h * h / 3.;
        const double cap = std::min(std::abs(p.strike - p.barrier.B), bound);
        return std::min(vanilla, std::exp(-p.rate * tau) * cap);
    };

    // Both a backward Euler half step and a Crank–Nicolson full step
    // have left matrix I - dt L / 2. Assemble it once.
    const double dt = p.time / steps;
    std::vector<double> left(m - 1), diag(m, 1.), right(m - 1), rhs(m);
    for (int i = 1; i + 1 < m; ++i) {
        const double hm = grid.coordinate[i] - grid.coordinate[i - 1];
        const double hp = grid.coordinate[i + 1] - grid.coordinate[i];
        if (!(hm > 0. && hp > 0.))
            throw std::invalid_argument("Barrier grid is too fine for distinct log prices");
        // In a drift-dominated cell, switch to the one-sided drift
        // stencil rather than assigning a negative rate to a neighbor.
        const double diff = std::max({variance, drift * hp, -drift * hm});
        const double weight = .5 * dt / (hm + hp);
        left[i - 1] = -weight * (diff - drift * hp) / hm;
        right[i] = -weight * (diff + drift * hm) / hp;
        diag[i] = 1. + .5 * dt * p.rate - left[i - 1] - right[i];
    }
    auto advance = [&](bool implicit, double tau) {
        for (int i = 1; i + 1 < m; ++i) {
            rhs[i] = implicit
                         ? value[i]
                         : (2. - diag[i]) * value[i] - left[i - 1] * value[i - 1] - right[i] * value[i + 1];
        }
        // For a knock-in subtract an auxiliary knock-out whose rebate pays
        // at expiry on a hit. Ordinary knock-outs pay when the barrier is hit.
        rhs[hit] = rebate * (in ? std::exp(-p.rate * tau) : 1.);
        rhs[far] = far_value(tau);
        value = solve_tridiagonal(left, diag, right, rhs);
    };
    // The payoff may jump at the barrier. Dampen the first two intervals
    // with backward Euler half steps before switching to Crank–Nicolson.
    for (int i = 0; i < steps; ++i) {
        if (i < 2) {
            advance(true, (i + .5) * dt);
            advance(true, (i + 1.) * dt);
        } else {
            advance(false, (i + 1.) * dt);
        }
    }

    return interpolate(grid.spot, value, p.spot);
}

Values solve(const BarrierPdeParams& p, OptionType option) {
    const int m = p.grid.num_space;
    const int steps = p.grid.num_time;
    if (m < 3 || steps < 1 || !p.log_space || !std::isfinite(p.grid.s_max_mult) || p.grid.s_max_mult <= 1. ||
        !std::isfinite(p.grid.stretch) || p.grid.stretch < 0.)
        throw std::invalid_argument("Invalid log grid for barrier PDE");

    const Contract term{option, p.barrier, p.spot, p.strike, p.rate, p.dividend, p.vol, p.time};
    if (auto settled = term.resolved())
        return *settled;

    const bool up = term.up();
    const bool call = option == OptionType::Call;
    const bool in = term.knock_in();
    const bool no_surviving_payoff = up ? call && p.strike >= p.barrier.B : !call && p.strike <= p.barrier.B;
    if (no_surviving_payoff && p.barrier.rebate == 0.)
        return in ? term.vanilla() : Values{0., 0., 0.};

    // A cash payment on a hit has the same value at every strike. If
    // the payoff forces a different mesh, keep the cash on the drift grid.
    const double strip =
        up == call && !no_surviving_payoff ? std::abs(lognormal::log_ratio(p.strike, p.barrier.B)) : 0.;
    const bool separate = p.barrier.rebate > 0. && p.concentrate && p.grid.stretch == 0. && strip > 0. &&
                          strip < p.vol * std::sqrt(p.time);
    Values out = knockout(p, term, !no_surviving_payoff, separate ? 0. : p.barrier.rebate, strip);
    if (separate) {
        const auto cash = knockout(p, term, false, p.barrier.rebate, 0.);
        out.price += cash.price;
        out.delta += cash.delta;
        out.gamma += cash.gamma;
    }
    if (!in)
        return out;
    const Values vanilla = term.vanilla();
    return {vanilla.price + p.barrier.rebate * std::exp(-p.rate * p.time) - out.price,
            vanilla.delta - out.delta, vanilla.gamma - out.gamma};
}

} // namespace

double price_barrier_crank_nicolson(const BarrierPdeParams& p, OptionType opt) {
    return barrier_detail::finite_price(solve(p, opt).price);
}

BarrierPdeGreeksResult price_barrier_crank_nicolson_greeks(const BarrierPdeParams& p, OptionType opt) {
    const Values v = solve(p, opt);
    if (!std::isfinite(v.delta) || !std::isfinite(v.gamma))
        throw std::overflow_error("Non-finite barrier sensitivity");
    return {barrier_detail::finite_price(v.price), v.delta, v.gamma};
}

} // namespace quant::pde
