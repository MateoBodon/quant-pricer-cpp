#include "quant/american.hpp"
#include "american_lsmc.hpp"
#include "quant/black_scholes.hpp"
#include "quant/grid_utils.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <numeric>
#include <random>
#include <stdexcept>
#include <vector>

#include <pcg_random.hpp>

using quant::OptionType;

namespace quant::american {
namespace {

using quant::grid_utils::OperatorWorkspace;
using quant::grid_utils::SpaceGrid;

SpaceGrid make_space_grid(const PsorParams& params) {
    if (params.grid.num_space < 3) {
        throw std::invalid_argument("PSOR grid requires at least 3 spatial nodes");
    }
    quant::grid_utils::StretchedGridParams gp{};
    gp.nodes = params.grid.num_space;
    gp.stretch = params.stretch;
    gp.log_space = params.log_space;
    gp.anchor = params.base.strike;
    if (!params.log_space) {
        gp.lower = 0.0;
        gp.upper =
            std::max(params.base.spot * params.grid.s_max_mult, params.base.strike * params.grid.s_max_mult);
        if (!std::isfinite(gp.upper) || !(gp.upper > gp.lower)) {
            throw std::invalid_argument("Invalid S_max for American grid");
        }
    } else {
        gp.lower = params.base.spot / params.grid.s_max_mult;
        gp.upper = params.base.spot * params.grid.s_max_mult;
        if (!(gp.lower > 0.0) || !std::isfinite(gp.lower) || !std::isfinite(gp.upper) ||
            !(gp.lower < params.base.spot && params.base.spot < gp.upper)) {
            throw std::invalid_argument("Invalid log-space bounds for American grid");
        }
    }
    // Rounding in the stretch map or the log/exp round trip can collapse
    // distinct nodes. Validate both the differencing and interpolation grids.
    auto grid = quant::grid_utils::build_space_grid(gp);
    for (std::size_t i = 0; i < grid.spot.size(); ++i) {
        if (!std::isfinite(grid.spot[i]) || !std::isfinite(grid.coordinate[i]) ||
            (gp.log_space && !(grid.spot[i] > 0.0)) ||
            (i > 0 && !(grid.spot[i - 1] < grid.spot[i] && grid.coordinate[i - 1] < grid.coordinate[i]))) {
            throw std::range_error("PSOR requires finite, strictly increasing grid nodes");
        }
    }
    if (!(grid.spot.front() < params.base.spot && params.base.spot < grid.spot.back()))
        throw std::range_error("PSOR grid must bracket the requested spot");
    return grid;
}

double intrinsic_value(OptionType type, double strike, double S) {
    if (type == OptionType::Call) {
        return std::max(0.0, S - strike);
    }
    return std::max(0.0, strike - S);
}

double interpolate_price(const std::vector<double>& S, const std::vector<double>& V, double S0) {
    const auto it = std::upper_bound(S.begin(), S.end(), S0);
    if (it == S.begin() || it == S.end())
        throw std::range_error("Cannot interpolate outside the PSOR grid");
    const auto idx = static_cast<std::size_t>(std::distance(S.begin(), it));
    double S_lo = S[idx - 1];
    double S_hi = S[idx];
    double V_lo = V[idx - 1];
    double V_hi = V[idx];
    double w = (S0 - S_lo) / (S_hi - S_lo);
    return V_lo + w * (V_hi - V_lo);
}

std::array<double, 4> polynomial_features(double x) {
    double x2 = x * x;
    return {1.0, x, x2, x2 * x};
}

struct NormalEquations {
    double ata[4][4]{};
    double atb[4]{};

    void add(const std::array<double, 4>& phi, double y) {
        for (int i = 0; i < 4; ++i) {
            atb[i] += phi[i] * y;
            for (int j = i; j < 4; ++j) {
                ata[i][j] += phi[i] * phi[j];
            }
        }
    }

    void symmetrize() {
        for (int i = 0; i < 4; ++i) {
            for (int j = 0; j < i; ++j) {
                ata[i][j] = ata[j][i];
            }
        }
    }
};

struct RegressionSolution {
    std::array<double, 4> beta{};
    double condition_number{0.0};
    bool success{false};
};

namespace {

std::array<double, 4> mat_vec(const double mat[4][4], const std::array<double, 4>& v) {
    std::array<double, 4> out{};
    for (int i = 0; i < 4; ++i) {
        double sum = 0.0;
        for (int j = 0; j < 4; ++j) {
            sum += mat[i][j] * v[j];
        }
        out[i] = sum;
    }
    return out;
}

double dot(const std::array<double, 4>& a, const std::array<double, 4>& b) {
    double sum = 0.0;
    for (int i = 0; i < 4; ++i) {
        sum += a[i] * b[i];
    }
    return sum;
}

double normalize(std::array<double, 4>& v) {
    double norm_sq = dot(v, v);
    double norm = std::sqrt(norm_sq);
    if (norm > 0.0) {
        for (double& x : v) {
            x /= norm;
        }
    }
    return norm;
}

bool solve_linear_system(const double mat_in[4][4], const double rhs_in[4], double sol_out[4]) {
    double a[4][5];
    for (int i = 0; i < 4; ++i) {
        for (int j = 0; j < 4; ++j) {
            a[i][j] = mat_in[i][j];
        }
        a[i][4] = rhs_in[i];
    }
    for (int i = 0; i < 4; ++i) {
        int pivot = i;
        double max_val = std::abs(a[i][i]);
        for (int r = i + 1; r < 4; ++r) {
            double val = std::abs(a[r][i]);
            if (val > max_val) {
                max_val = val;
                pivot = r;
            }
        }
        if (max_val < 1e-12) {
            return false;
        }
        if (pivot != i) {
            for (int c = i; c < 5; ++c) {
                std::swap(a[i][c], a[pivot][c]);
            }
        }
        const double pivot_inv = 1.0 / a[i][i];
        for (int c = i; c < 5; ++c) {
            a[i][c] *= pivot_inv;
        }
        for (int r = 0; r < 4; ++r) {
            if (r == i) {
                continue;
            }
            const double factor = a[r][i];
            for (int c = i; c < 5; ++c) {
                a[r][c] -= factor * a[i][c];
            }
        }
    }
    for (int i = 0; i < 4; ++i) {
        sol_out[i] = a[i][4];
    }
    return true;
}

double rayleigh_quotient(const double mat[4][4], const std::array<double, 4>& v) {
    auto Av = mat_vec(mat, v);
    return dot(v, Av);
}

double largest_eigenvalue(const double mat[4][4]) {
    std::array<double, 4> v{1.0, 0.3, -0.2, 0.1};
    normalize(v);
    double lambda = 0.0;
    for (int iter = 0; iter < 30; ++iter) {
        auto w = mat_vec(mat, v);
        double norm = normalize(w);
        if (norm < 1e-15) {
            return 0.0;
        }
        const double next_lambda = rayleigh_quotient(mat, w);
        if (std::abs(next_lambda - lambda) < 1e-10) {
            lambda = next_lambda;
            break;
        }
        lambda = next_lambda;
        v = w;
    }
    return lambda;
}

double smallest_eigenvalue(const double mat[4][4]) {
    std::array<double, 4> v{0.5, -0.4, 0.3, 0.2};
    normalize(v);
    double lambda = 0.0;
    for (int iter = 0; iter < 30; ++iter) {
        double rhs[4]{v[0], v[1], v[2], v[3]};
        double y_arr[4]{};
        if (!solve_linear_system(mat, rhs, y_arr)) {
            return 0.0;
        }
        std::array<double, 4> y{y_arr[0], y_arr[1], y_arr[2], y_arr[3]};
        double norm = normalize(y);
        if (norm < 1e-15) {
            return 0.0;
        }
        const double next_lambda = rayleigh_quotient(mat, y);
        if (std::abs(next_lambda - lambda) < 1e-10) {
            lambda = next_lambda;
            break;
        }
        lambda = next_lambda;
        v = y;
    }
    return lambda;
}

double compute_condition_number(const double mat_in[4][4]) {
    double mat[4][4];
    for (int i = 0; i < 4; ++i) {
        for (int j = 0; j < 4; ++j) {
            mat[i][j] = mat_in[i][j];
        }
    }
    const double max_eval = largest_eigenvalue(mat);
    if (max_eval <= 0.0) {
        return std::numeric_limits<double>::infinity();
    }
    const double min_eval = smallest_eigenvalue(mat);
    if (min_eval <= 0.0) {
        return std::numeric_limits<double>::infinity();
    }
    return max_eval / min_eval;
}

RegressionSolution solve_normal_equations(NormalEquations eq, double ridge_lambda) {
    eq.symmetrize();
    for (int i = 0; i < 4; ++i) {
        eq.ata[i][i] += ridge_lambda;
    }

    RegressionSolution result{};
    for (int i = 0; i < 4; ++i) {
        if (!std::isfinite(eq.atb[i]))
            throw std::overflow_error("Nonfinite LSMC regression target");
        for (double v : eq.ata[i])
            if (!std::isfinite(v))
                throw std::overflow_error("Nonfinite LSMC regression matrix");
    }
    result.condition_number = compute_condition_number(eq.ata);

    double rhs[4];
    for (int i = 0; i < 4; ++i) {
        rhs[i] = eq.atb[i];
    }

    double beta_raw[4]{};
    if (solve_linear_system(eq.ata, rhs, beta_raw)) {
        for (int i = 0; i < 4; ++i) {
            if (!std::isfinite(beta_raw[i]))
                return result;
            result.beta[i] = beta_raw[i];
        }
        result.success = true;
    } else {
        result.success = false;
    }
    return result;
}

} // namespace

void validate_contract(const Params& p) {
    if (!(p.spot > 0 && p.strike > 0 && p.vol >= 0 && p.time >= 0) || !std::isfinite(p.spot) ||
        !std::isfinite(p.strike) || !std::isfinite(p.vol) || !std::isfinite(p.time) ||
        !std::isfinite(p.rate) || !std::isfinite(p.dividend) ||
        (p.type != OptionType::Call && p.type != OptionType::Put)) {
        throw std::invalid_argument("American pricing needs finite inputs, positive spot and strike, "
                                    "a valid option type and nonnegative volatility and maturity");
    }
}

double finite_value(double value) {
    if (!std::isfinite(value))
        throw std::overflow_error("American pricing exceeded the finite range");
    return value;
}

double positive_value(double value) {
    if (!(finite_value(value) > 0))
        throw std::range_error("American pricing lost a positive step, spot or discount factor");
    return value;
}

// At a finite endpoint the best fixed stopping date is attainable. It
// approximates the full American value there. With constant coefficients
// extending the horizon by dt adds just one new candidate to each maximum.
double fixed_date_value(const Params& p, double spot, double tau) {
    if (spot == 0)
        return p.type == OptionType::Call ? 0.0
                                          : finite_value(p.strike * positive_value(std::exp(-p.rate * tau)));
    const quant::bs::Params contract{spot, p.strike, p.rate, p.dividend, p.vol, tau};
    return finite_value(p.type == OptionType::Call ? quant::bs::call_price(contract)
                                                   : quant::bs::put_price(contract));
}

// The obstacle problem requires V >= payoff, A V >= rhs and equality
// in at least one of those inequalities at every node. A small iterate
// change alone can be misleading, for example with very small relaxation.
double obstacle_residual(const OperatorWorkspace& op, const std::vector<double>& values,
                         const std::vector<double>& payoff) {
    double residual = 0.0;
    for (std::size_t i = 0; i < values.size(); ++i) {
        double gap = op.diag[i] * values[i] - op.rhs[i];
        if (i > 0)
            gap += op.lower[i - 1] * values[i - 1];
        if (i + 1 < values.size())
            gap += op.upper[i] * values[i + 1];
        const double violation = std::min(values[i] - payoff[i], finite_value(gap));
        residual = std::max(residual, std::abs(violation));
    }
    return residual;
}

struct KnownPath {
    double value;
    std::size_t date;
};

// Exercise is available only at the specified dates. A nested refinement
// retains the old opportunities and can add a better interior one.
KnownPath deterministic_wait(const Params& p, int steps) {
    KnownPath best{0, static_cast<std::size_t>(steps)};
    for (std::size_t j = 1; j <= static_cast<std::size_t>(steps); ++j) {
        const double time = p.time * (static_cast<double>(j) / steps);
        const double carry = (p.rate - p.dividend) * time;
        const double discount = positive_value(std::exp(-p.rate * time));
        double value;
        if (std::abs(carry) < 0.5) {
            // Near the strike, independently rounded discounted legs can be equal
            // even when the carry leaves a small strictly positive payoff.
            const double spread = std::fma(p.spot, std::expm1(carry), p.spot - p.strike);
            const double payoff = p.type == OptionType::Call ? spread : -spread;
            value = finite_value(discount * std::max(0.0, finite_value(payoff)));
        } else {
            const double spot = positive_value(p.spot * std::exp(-p.dividend * time));
            const double strike = positive_value(p.strike * discount);
            value = intrinsic_value(p.type, strike, spot);
        }
        if (value > best.value)
            best = {value, j};
    }
    return best;
}

double deterministic_price(const Params& p, int steps) {
    const double intrinsic = intrinsic_value(p.type, p.strike, p.spot);
    if (p.time == 0)
        return intrinsic;
    return std::max(intrinsic, deterministic_wait(p, steps).value);
}

} // namespace

double price_binomial_crr(const Params& p, int steps) {
    validate_contract(p);
    if (steps <= 0)
        throw std::invalid_argument("Binomial steps must be positive");
    if (p.time == 0 || p.vol == 0)
        return deterministic_price(p, steps);

    const double dt = positive_value(p.time / steps);
    const double h = positive_value(p.vol * std::sqrt(dt));
    const double carry = finite_value((p.rate - p.dividend) * dt);
    if (std::abs(carry) > h)
        throw std::invalid_argument("Arbitrage detected in binomial parameters");
    // Discount each branch before multiplying by the payoff. An interior
    // up probability may underflow even when its state price is representable.
    const double denom = std::expm1(-2 * h);
    const double up =
        carry == -h ? 0.0 : positive_value(std::exp(-p.dividend * dt - h) * (std::expm1(-carry - h) / denom));
    const double down =
        carry == h ? 0.0 : positive_value(std::exp(-p.rate * dt) * (std::expm1(carry - h) / denom));
    const auto exercise = [&](std::size_t date, std::size_t downs) {
        const double log_move = (static_cast<double>(date) - 2.0 * downs) * h;
        if (std::abs(log_move) < 0.5) {
            const double spread = finite_value(std::fma(p.spot, std::expm1(log_move), p.spot - p.strike));
            return std::max(0.0, p.type == OptionType::Call ? spread : -spread);
        }
        return intrinsic_value(p.type, p.strike, positive_value(p.spot * std::exp(log_move)));
    };
    const auto n = static_cast<std::size_t>(steps);
    exercise(n, 0);
    exercise(n, n);
    std::vector<double> prices(n + 1);
    for (std::size_t i = 0; i <= n; ++i)
        prices[i] = exercise(n, i);
    for (std::size_t step = n; step-- > 0;) {
        for (std::size_t i = 0; i <= step; ++i) {
            const double cont = up * prices[i] + down * prices[i + 1];
            prices[i] = std::max(finite_value(cont), exercise(step, i));
        }
    }
    return prices[0];
}

PsorResult price_psor(const PsorParams& params) {
    validate_contract(params.base);
    if (params.grid.num_time < 1 || params.grid.num_space < 3 || !std::isfinite(params.grid.s_max_mult) ||
        params.grid.s_max_mult <= 1 || !std::isfinite(params.stretch) || params.stretch < 0 ||
        !std::isfinite(params.tolerance) || params.tolerance <= 0 || params.max_iterations <= 0 ||
        !std::isfinite(params.omega))
        throw std::invalid_argument("Invalid PSOR grid or solver parameters");
    using Boundary = quant::pde::PdeParams::UpperBoundary;
    if (params.upper_boundary != Boundary::Neumann && params.upper_boundary != Boundary::Dirichlet)
        throw std::invalid_argument("Unknown PSOR upper boundary");
    if (params.omega <= 0.0 || params.omega >= 2.0) {
        throw std::invalid_argument("PSOR omega must be in (0, 2)");
    }
    if (params.base.time == 0 || params.base.vol == 0)
        return {deterministic_price(params.base, params.grid.num_time), 0, 0};
    SpaceGrid grid = make_space_grid(params);
    const int M = params.grid.num_space;
    std::vector<double> V(M);
    std::vector<double> intrinsic(M);
    for (int i = 0; i < M; ++i) {
        intrinsic[i] = intrinsic_value(params.base.type, params.base.strike, grid.spot[i]);
        V[i] = intrinsic[i];
    }

    OperatorWorkspace op;
    const int N = params.grid.num_time;
    const double dt = positive_value(params.base.time / static_cast<double>(N));
    const int rannacher_steps = params.use_rannacher ? std::min(2, N) : 0;

    std::int64_t total_iters = 0;
    double max_residual = 0.0;
    int missed = 0;
    const auto& p = params.base;
    const bool neumann = params.upper_boundary == Boundary::Neumann;
    const double spot_gap = positive_value(grid.spot.back() - grid.spot[M - 2]);
    const quant::grid_utils::DiffusionCoefficients coeffs{p.vol, p.rate, p.dividend, params.log_space};
    for (int step = 0; step < N; ++step) {
        const double theta = (step < rannacher_steps) ? 1.0 : 0.5;
        const double tau = p.time * (static_cast<double>(step + 1) / N);
        quant::grid_utils::assemble_operator(grid, coeffs, dt, theta, V, op);
        for (int i = 1; i < M - 1; ++i)
            positive_value(op.diag[i]);

        // V starts at expiry, so elapsed time to maturity grows from dt to T.
        // Dirichlet endpoints retain the best earlier fixed-date value, including exercise now.
        op.diag.front() = op.diag.back() = 1.0;
        op.rhs.front() = std::max(V.front(), fixed_date_value(p, grid.spot.front(), tau));
        if (neumann) {
            // The call slope at infinity is 1 for q >= 0 and exp(-q*tau)
            // for q < 0. Use the actual spot gap on either grid.
            const double slope =
                p.type == OptionType::Call ? std::exp(-std::min(0.0, p.dividend) * tau) : 0.0;
            op.lower.back() = -1.0;
            op.rhs.back() = finite_value(spot_gap * slope);
        } else {
            op.rhs.back() = std::max(V.back(), fixed_date_value(p, grid.spot.back(), tau));
        }

        // The upper equation is a difference for Neumann and a level for
        // Dirichlet. Refresh it using the latest interior value every sweep.
        auto upper = [&] {
            return std::max(intrinsic.back(), finite_value(op.rhs.back() - op.lower.back() * V[M - 2]));
        };
        V.front() = op.rhs.front();
        V.back() = upper();
        double residual = 0.0;
        for (int iter = 0; iter < params.max_iterations; ++iter) {
            ++total_iters;
            for (int i = 1; i < M - 1; ++i) {
                const double estimate =
                    (op.rhs[i] - op.lower[i - 1] * V[i - 1] - op.upper[i] * V[i + 1]) / op.diag[i];
                const double update = (1.0 - params.omega) * V[i] + params.omega * estimate;
                V[i] = std::max(intrinsic[i], finite_value(update));
            }
            V.back() = upper();
            residual = obstacle_residual(op, V, intrinsic);
            if (residual < params.tolerance)
                break;
        }
        missed += residual >= params.tolerance;
        max_residual = std::max(max_residual, residual);
    }

    if (total_iters > std::numeric_limits<int>::max())
        throw std::overflow_error("PSOR iteration count overflow");
    const double price = finite_value(interpolate_price(grid.spot, V, params.base.spot));
    return {price, static_cast<int>(total_iters), max_residual, missed == 0, missed};
}

double PsorResult::checked_price() const {
    if (!converged)
        throw std::runtime_error("PSOR did not meet the requested tolerance on " +
                                 std::to_string(unconverged_steps) + " time step(s)");
    return price;
}

namespace {

constexpr double condition_limit = 1e12;

std::size_t path_count(const LsmcParams& p) {
    validate_contract(p.base);
    if (p.num_steps < 1 || p.num_paths < 1 || !std::isfinite(p.ridge_lambda) || p.ridge_lambda < 0 ||
        !std::isfinite(p.itm_moneyness_eps) || p.itm_moneyness_eps < 0)
        throw std::invalid_argument("Expected positive LSMC counts and finite, nonnegative fit parameters");
    const std::size_t copies = p.antithetic ? 2 : 1;
    if (p.num_paths > std::numeric_limits<std::size_t>::max() / copies)
        throw std::length_error("Too many LSMC paths");
    return static_cast<std::size_t>(p.num_paths) * copies;
}

struct Moments {
    std::size_t n{};
    double mean{};
    double m2{};
    int exponent{};

    void add(double value) {
        const double delta = value - mean;
        mean = finite_value(mean + delta / static_cast<double>(++n));
        const double tail = value - mean;
        if (tail == 0.0 || delta == 0.0)
            return;
        // Welford deviations share a power-of-two scale. Leave ordinary
        // observations alone and rescale before an extreme square can vanish
        // or overflow. The running mean remains in original currency units.
        const double magnitude = std::abs(delta);
        if (exponent != 0 || magnitude > 0x1p400 || magnitude < 0x1p-400) {
            const int current = std::ilogb(magnitude);
            if (m2 == 0.0 || current > exponent + 400) {
                m2 = std::scalbn(m2, 2 * (exponent - current));
                exponent = current;
            }
            m2 = finite_value(m2 + std::scalbn(delta, -exponent) * std::scalbn(tail, -exponent));
        } else {
            m2 = finite_value(m2 + delta * tail);
        }
    }

    double error() const {
        if (m2 == 0.0)
            return 0.0;
        const double error = std::sqrt(m2 / static_cast<double>(n - 1) / static_cast<double>(n));
        return positive_value(std::scalbn(error, exponent));
    }
};

struct Dynamics {
    double drift, diffusion;

    explicit Dynamics(const LsmcParams& p) {
        const double dt = positive_value(p.base.time / p.num_steps);
        diffusion = positive_value(p.base.vol * std::sqrt(dt));
        drift = finite_value((p.base.rate - p.base.dividend - 0.5 * p.base.vol * p.base.vol) * dt);
        if (p.base.spot * std::exp(drift + diffusion) == p.base.spot * std::exp(drift - diffusion))
            throw std::range_error("LSMC cannot distinguish one-standard-deviation moves at this precision");
    }

    double next(double spot, double z) const {
        return positive_value(spot * std::exp(drift + diffusion * z));
    }
};

detail::Policy train(const LsmcParams& p, const Dynamics& motion, std::size_t count) {
    const auto steps = static_cast<std::size_t>(p.num_steps);
    if (count > std::vector<double>().max_size() / steps)
        throw std::length_error("LSMC training matrix is too large");
    std::vector<double> states(count * steps);
    // Keep the original generator, draw order and normal transform for training.
    pcg64 rng(p.seed);
    std::normal_distribution<double> normal;
    for (std::size_t t = 0; t < steps; ++t) {
        auto* row = states.data() + t * count;
        auto advance = [&](std::size_t i, double z) {
            double previous = t == 0 ? p.base.spot : states[(t - 1) * count + i];
            row[i] = motion.next(previous, z);
        };
        for (std::size_t i = 0; i < count;) {
            const double z = normal(rng);
            advance(i++, z);
            if (p.antithetic)
                advance(i++, -z);
        }
    }
    return detail::fit_policy(p, states);
}

void evaluate(const LsmcParams& p, const Dynamics& motion, detail::Policy& policy) {
    // A different PCG stream and a fresh distribution, including its normal cache.
    pcg64 rng(p.seed, 1u);
    std::normal_distribution<double> normal;
    auto& diag = policy.diagnostics;
    const auto steps = static_cast<std::size_t>(p.num_steps);
    std::vector<double> discount(steps + 1, 1.0);
    for (std::size_t t = 1; t <= steps; ++t) {
        const double time = p.base.time * (static_cast<double>(t) / p.num_steps);
        discount[t] = positive_value(std::exp(-p.base.rate * time));
    }
    diag.exercise_counts.assign(steps + 1, 0);
    diag.evaluation_units = p.num_paths;
    Moments wait;
    for (std::size_t unit = 0; unit < p.num_paths; ++unit) {
        double spot[2]{p.base.spot, p.base.spot};
        double pv[2]{};
        bool stopped[2]{};
        for (std::size_t t = 1; t <= steps; ++t) {
            // Continue consuming the full per-unit draw budget even after stopping.
            const double z = normal(rng);
            for (int leg = 0; leg < (p.antithetic ? 2 : 1); ++leg) {
                if (stopped[leg])
                    continue;
                spot[leg] = motion.next(spot[leg], leg ? -z : z);
                if (t == steps || policy.exercise(t, spot[leg])) {
                    pv[leg] =
                        finite_value(discount[t] * intrinsic_value(p.base.type, p.base.strike, spot[leg]));
                    stopped[leg] = true;
                    ++diag.exercise_counts[diag.exercise_now ? 0 : t];
                }
            }
        }
        wait.add(p.antithetic ? std::midpoint(pv[0], pv[1]) : pv[0]);
    }
    diag.wait_value = wait.mean;
    diag.wait_std_error = wait.error();
}

} // namespace

bool detail::Policy::exercise(std::size_t date, double spot) const {
    if (!diagnostics.fit_used.at(date - 1))
        return false;
    const double payoff = intrinsic_value(contract.type, contract.strike, spot);
    if (payoff <= 0)
        return false;
    const double x = spot / contract.strike - 1.0;
    const auto& beta = coefficients[date - 1];
    const double wait = beta[0] + beta[1] * x + beta[2] * x * x + beta[3] * x * x * x;
    return finite_value(wait) <= payoff;
}

detail::Policy detail::fit_policy(const LsmcParams& p, std::span<const double> states) {
    const auto count = path_count(p);
    const auto steps = static_cast<std::size_t>(p.num_steps);
    if (states.size() / steps != count || states.size() % steps != 0)
        throw std::invalid_argument("Expected one complete row per exercise date");
    Policy policy{p.base, std::vector<std::array<double, 4>>(steps - 1), {}};
    auto& diag = policy.diagnostics;
    diag.training_units = p.num_paths;
    diag.antithetic = p.antithetic;
    diag.itm_counts.resize(steps - 1);
    diag.regression_counts.resize(steps - 1);
    diag.condition_numbers.assign(steps - 1, std::numeric_limits<double>::infinity());
    diag.fit_used.resize(steps - 1);
    diag.fit_status.resize(steps - 1);
    const double disc = positive_value(std::exp(-p.base.rate * (p.base.time / p.num_steps)));
    std::vector<double> cash(count);
    for (std::size_t i = 0; i < count; ++i)
        cash[i] =
            intrinsic_value(p.base.type, p.base.strike, positive_value(states[(steps - 1) * count + i]));

    for (std::size_t t = steps - 1; t > 0; --t) {
        const std::size_t k = t - 1;
        auto row = states.subspan(k * count, count);
        NormalEquations eq;
        // Every path has one provisional future payoff. Stopping later cannot
        // remove it from an earlier fit or prevent an earlier replacement.
        for (std::size_t i = 0; i < count; ++i) {
            cash[i] = finite_value(cash[i] * disc);
            const double spot = positive_value(row[i]);
            const bool itm = intrinsic_value(p.base.type, p.base.strike, spot) > 0;
            const double x = finite_value(spot / p.base.strike - 1.0);
            diag.itm_counts[k] += itm;
            if (itm || std::abs(x) <= p.itm_moneyness_eps) {
                eq.add(polynomial_features(x), cash[i]);
                ++diag.regression_counts[k];
            }
        }
        auto& status = diag.fit_status[k];
        if (diag.itm_counts[k] < p.min_itm || diag.regression_counts[k] < 4) {
            status = diag.itm_counts[k] < p.min_itm ? "too_few_itm" : "too_few_rows";
            continue;
        }
        const auto fit = solve_normal_equations(eq, p.ridge_lambda);
        if (fit.success && std::isfinite(fit.condition_number))
            diag.condition_numbers[k] = fit.condition_number;
        if (!fit.success || !std::isfinite(fit.condition_number) || fit.condition_number > condition_limit) {
            status = !fit.success ? "singular" : "ill_conditioned";
            continue;
        }
        status = "fitted";
        diag.fit_used[k] = true;
        policy.coefficients[k] = fit.beta;
        for (std::size_t i = 0; i < count; ++i)
            if (policy.exercise(t, row[i]))
                cash[i] = intrinsic_value(p.base.type, p.base.strike, row[i]);
    }
    double mean = 0;
    for (std::size_t i = 0; i < count; ++i)
        mean += (finite_value(disc * cash[i]) - mean) / static_cast<double>(i + 1);
    diag.training_continuation = finite_value(mean);
    diag.exercise_now = intrinsic_value(p.base.type, p.base.strike, p.base.spot) > mean;
    return policy;
}

LsmcResult price_lsmc(const LsmcParams& params) {
    const auto count = path_count(params);
    const auto& base = params.base;
    const double immediate = intrinsic_value(base.type, base.strike, base.spot);
    if (base.vol == 0 || base.time == 0) {
        LsmcDiagnostics d;
        d.deterministic = true;
        d.antithetic = params.antithetic;
        const auto wait =
            base.time == 0 ? KnownPath{immediate, 0} : deterministic_wait(base, params.num_steps);
        d.training_continuation = d.wait_value = wait.value;
        d.exercise_now = base.time == 0 || immediate > wait.value;
        d.exercise_counts.assign(static_cast<std::size_t>(params.num_steps) + 1, 0);
        d.exercise_counts[d.exercise_now ? 0 : wait.date] = 1;
        return {d.exercise_now ? immediate : wait.value, 0.0, std::move(d)};
    }
    if (params.num_paths < 2)
        throw std::invalid_argument("LSMC requires two independent units to estimate sampling error");
    const Dynamics motion(params);
    auto policy = train(params, motion, count);
    evaluate(params, motion, policy);
    auto& d = policy.diagnostics;
    return {d.exercise_now ? immediate : d.wait_value, d.exercise_now ? 0.0 : d.wait_std_error, std::move(d)};
}

Greeks greeks_psor_bump(PsorParams params, double rel_bump) {
    validate_contract(params.base);
    if (!(rel_bump > 0.0 && rel_bump < 1.0))
        throw std::invalid_argument("Relative PSOR bump must be finite and strictly between zero and one");
    const double spot = params.base.spot;
    const double h = spot * rel_bump;
    const double above = spot + h;
    const double below = spot - h;
    if (!(0.0 < below && below < spot && spot < above && std::isfinite(above)))
        throw std::range_error("PSOR bump needs three distinct, finite, positive spots");

    params.base.spot = above;
    const double up = price_psor(params).checked_price();
    params.base.spot = below;
    const double dn = price_psor(params).checked_price();
    params.base.spot = spot;
    const double mid = price_psor(params).checked_price();

    // Use the actual rounded gaps in the three-point quadratic. Taking
    // differences of slopes avoids squaring a very small or large bump.
    const double left = spot - below;
    const double right = above - spot;
    const double backward = finite_value((mid - dn) / left);
    const double forward = finite_value((up - mid) / right);
    const double delta = finite_value(std::lerp(backward, forward, left / (above - below)));
    const double gamma = finite_value((forward - backward) / std::midpoint(left, right));
    if (gamma == 0.0 && forward != backward)
        throw std::range_error("PSOR gamma underflowed at this scale");
    return Greeks{delta, gamma};
}

} // namespace quant::american
