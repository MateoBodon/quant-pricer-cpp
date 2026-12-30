#include "quant/risk.hpp"
#include "quant/math.hpp"

#include <pcg_random.hpp>

#include <algorithm>
#include <cmath>
#include <limits>
#include <random>
#include <stdexcept>
#include <vector>

namespace quant::risk {

namespace {
void validate_confidence(double alpha) {
    if (!(alpha > 0 && alpha < 1))
        throw std::invalid_argument("VaR confidence must lie strictly between zero and one");
}

void validate_draws(double horizon_years, unsigned long num_sims, double alpha) {
    validate_confidence(alpha);
    if (!std::isfinite(horizon_years) || horizon_years < 0 || !num_sims)
        throw std::invalid_argument("Risk needs a nonnegative horizon and a positive simulation count");
}

void validate_exposure(double mu, double sigma, double position) {
    if (!std::isfinite(mu) || !std::isfinite(sigma) || sigma < 0 || !std::isfinite(position))
        throw std::invalid_argument(
            "Provide finite drift, volatility and position, with nonnegative volatility");
}
} // namespace

VarEs var_cvar_from_pnl(const std::vector<double>& pnl, double alpha) {
    validate_confidence(alpha);
    if (pnl.empty() || !std::all_of(pnl.begin(), pnl.end(), [](double v) { return std::isfinite(v); }))
        throw std::invalid_argument("Risk needs a nonempty sample of finite P&L values");
    std::vector<double> sorted = pnl;
    std::sort(sorted.begin(), sorted.end());
    // floor(n * (1 - alpha)) = n - ceil(n * alpha). The latter avoids
    // rounding 1 - alpha up to 1 for a tiny positive confidence, or
    // rounding 0.1 down before multiplication for 90% of ten samples.
    const std::size_t count = sorted.size();
    const double cutoff = alpha * static_cast<double>(count);
    const auto rank = std::clamp(static_cast<std::size_t>(std::ceil(cutoff)), std::size_t{1}, count);
    const std::size_t idx = count - rank;
    // Integrate the empirical loss quantile from alpha to 1. The first idx
    // observations have full weight. Only the unused part of the quantile
    // bin belongs to the tail, even if several observations equal VaR.
    const double fraction = static_cast<double>(rank) - cutoff;
    double tail = -sorted.front();
    for (std::size_t i = 1; i < idx; ++i)
        tail = std::lerp(tail, -sorted[i], 1.0 / static_cast<double>(i + 1));
    if (idx > 0 && fraction > 0)
        tail = std::lerp(tail, -sorted[idx], fraction / (static_cast<double>(idx) + fraction));
    return {-sorted[idx], tail};
}

VarEs var_cvar_gbm(double spot, double mu, double sigma, double horizon_years, double position,
                   unsigned long num_sims, unsigned long seed, double alpha) {
    validate_draws(horizon_years, num_sims, alpha);
    validate_exposure(mu, sigma, position);
    if (!(spot > 0) || !std::isfinite(spot))
        throw std::invalid_argument("Spot must be positive and finite");
    pcg64 rng(seed ? seed : 0xDEADBEEF);
    std::normal_distribution<double> normal(0.0, 1.0);
    std::vector<double> pnl;
    pnl.reserve(num_sims);
    const double drift = (mu - 0.5 * sigma * sigma) * horizon_years;
    const double vol = sigma * std::sqrt(horizon_years);
    for (unsigned long i = 0; i < num_sims; ++i) {
        double z = normal(rng);
        double S1 = spot * std::exp(drift + vol * z);
        double pl = position * (S1 - spot);
        pnl.push_back(pl);
    }
    return var_cvar_from_pnl(pnl, alpha);
}

VarEs var_cvar_portfolio(const std::vector<double>& mu, const std::vector<double>& sigma,
                         const std::vector<double>& corr, const std::vector<double>& weights,
                         double horizon_years, unsigned long num_sims, unsigned long seed, double alpha) {
    validate_draws(horizon_years, num_sims, alpha);
    const std::size_t N = mu.size();
    if (N == 0 || sigma.size() != N || weights.size() != N || corr.size() / N != N || corr.size() % N != 0)
        throw std::invalid_argument(
            "Need one drift, volatility and weight per asset and a square correlation matrix");
    const double tol = 64 * std::numeric_limits<double>::epsilon() * static_cast<double>(N);
    for (std::size_t i = 0; i < N; ++i) {
        validate_exposure(mu[i], sigma[i], weights[i]);
        if (std::abs(corr[i * N + i] - 1.0) > tol)
            throw std::invalid_argument("Correlation matrix must have a unit diagonal");
        for (std::size_t j = 0; j < N; ++j) {
            const double rho = corr[i * N + j];
            if (!std::isfinite(rho) || std::abs(rho) > 1 || std::abs(rho - corr[j * N + i]) > tol)
                throw std::invalid_argument("Provide symmetric correlations in [-1,1]");
        }
    }
    // A redundant asset can give a zero pivot only if the rest of that
    // column is zero to roundoff.
    std::vector<double> L(corr);
    for (std::size_t i = 0; i < N; ++i) {
        for (std::size_t j = 0; j <= i; ++j) {
            double sum = L[i * N + j];
            for (std::size_t k = 0; k < j; ++k)
                sum -= L[i * N + k] * L[j * N + k];
            if (!std::isfinite(sum) || (i == j && sum < -tol) ||
                (i != j && L[j * N + j] == 0 && std::abs(sum) > tol))
                throw std::invalid_argument("Correlation matrix must be positive semidefinite");
            if (i == j) {
                L[i * N + j] = std::sqrt(std::max(sum, 0.0));
            } else {
                L[i * N + j] = (L[j * N + j] > 0.0) ? (sum / L[j * N + j]) : 0.0;
            }
        }
        for (std::size_t j = i + 1; j < N; ++j)
            L[i * N + j] = 0.0;
    }

    pcg64 rng(seed ? seed : 0xBADDCAFE);
    std::normal_distribution<double> normal(0.0, 1.0);
    std::vector<double> pnl;
    pnl.reserve(num_sims);
    for (unsigned long s = 0; s < num_sims; ++s) {
        std::vector<double> z(N);
        for (std::size_t i = 0; i < N; ++i)
            z[i] = normal(rng);
        // correlate: y = L * z
        std::vector<double> y(N, 0.0);
        for (std::size_t i = 0; i < N; ++i) {
            for (std::size_t k = 0; k <= i; ++k)
                y[i] += L[i * N + k] * z[k];
        }
        double pl = 0.0;
        for (std::size_t i = 0; i < N; ++i) {
            double drift = mu[i] * horizon_years;
            double diff = sigma[i] * std::sqrt(horizon_years) * y[i];
            pl += weights[i] * (drift + diff);
        }
        pnl.push_back(pl);
    }
    return var_cvar_from_pnl(pnl, alpha);
}

namespace {
static inline double chi2_cdf_complement(double x, double k) {
    // Complementary CDF for chi-square.
    // For the cases we rely on (k ∈ {1,2}), closed forms exist; for any other
    // value fall back to a simple (conservative) exponential tail.
    const double z = std::sqrt(std::max(0.0, x));
    if (k == 1.0) {
        // Chi-square(1) tail = 2 * (1 - Phi(z)) = erfc(z / sqrt(2))
        return std::erfc(z / std::sqrt(2.0));
    }
    if (k == 2.0) {
        // Chi-square(2) tail = exp(-x/2)
        return std::exp(-0.5 * x);
    }
    // Fallback: ensure the result remains in (0,1] even if coarse.
    const double tail = std::exp(-0.5 * x);
    return std::clamp(tail, 0.0, 1.0);
}

// Half the likelihood-ratio contribution of one cell. The linear terms
// sum to zero over each table. Keeping them here avoids cancellation
// between large positive and negative terms when counts nearly match.
double deviance_term(double observed, double expected) {
    if (observed == 0)
        return expected; // Includes empty rows and columns.
    const double delta = observed - expected;
    if (std::abs(delta) < .5 * expected)
        return std::max(0.0, observed * std::log1p(delta / expected) - delta);
    return observed * (std::log(observed) - std::log(expected)) - delta;
}
} // namespace

BacktestStats kupiec_christoffersen(const std::vector<int>& exceptions, double alpha) {
    validate_confidence(alpha);
    if (exceptions.size() < 2)
        throw std::invalid_argument("Coverage tests require at least two observations");
    if (exceptions.size() > std::numeric_limits<unsigned long>::max())
        throw std::length_error("Exception history exceeds the supported count");

    BacktestStats out{};
    out.alpha = alpha;
    out.T = static_cast<unsigned long>(exceptions.size());
    unsigned long counts[2][2]{};
    for (unsigned long t = 0; t < out.T; ++t) {
        const int hit = exceptions[t];
        if (hit != 0 && hit != 1)
            throw std::invalid_argument("Each exception indicator must be zero or one");
        out.N += hit;
        if (t > 0)
            ++counts[exceptions[t - 1]][hit];
    }

    // Kupiec uses every trial. A 95% VaR forecast implies a 5% exception rate.
    out.lr_pof =
        2 * (deviance_term(out.T - out.N, out.T * alpha) + deviance_term(out.N, out.T * (1 - alpha)));
    out.p_pof = chi2_cdf_complement(out.lr_pof, 1.0);

    // Condition on the first observation. Under independence, both rows
    // have the same next-hit probability, fitted on the T - 1 transitions.
    for (const auto& row : counts) {
        const double total = row[0] + row[1];
        for (int next = 0; next < 2; ++next) {
            const double column = counts[0][next] + counts[1][next];
            out.lr_ind += 2 * deviance_term(row[next], total * column / (out.T - 1));
        }
    }
    out.p_ind = chi2_cdf_complement(out.lr_ind, 1.0);
    out.lr_cc = out.lr_pof + out.lr_ind;
    out.p_cc = chi2_cdf_complement(out.lr_cc, 2.0);
    return out;
}

quant::risk::VarEs var_cvar_t(double mu, double sigma, double nu, double horizon_years, double position,
                              unsigned long num_sims, unsigned long seed, double alpha) {
    validate_draws(horizon_years, num_sims, alpha);
    validate_exposure(mu, sigma, position);
    if (!std::isfinite(nu) || nu <= 2.0) {
        throw std::invalid_argument("Student-t degrees of freedom must exceed 2 for finite variance");
    }
    pcg64 rng(seed ? seed : 0xABCD1234);
    std::student_t_distribution<double> tdist(nu);
    std::vector<double> pnl;
    pnl.reserve(num_sims);
    const double scale = sigma * std::sqrt(horizon_years) * std::sqrt((nu - 2.0) / nu);
    const double drift = mu * horizon_years;
    for (unsigned long i = 0; i < num_sims; ++i) {
        double z = tdist(rng);
        // Linear P&L model: drift + scaled heavy-tail shock
        double pl = position * (drift + scale * z);
        pnl.push_back(pl);
    }
    return var_cvar_from_pnl(pnl, alpha);
}

} // namespace quant::risk
