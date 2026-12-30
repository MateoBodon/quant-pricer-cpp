#include "quant/asian.hpp"
#include "lognormal.hpp"
#include "quant/math.hpp"
#include "quant/qmc/sobol.hpp"
#include "quant/stats.hpp"

#include <pcg_random.hpp>

#include <algorithm>
#include <cmath>
#include <limits>
#include <memory>
#include <numeric>
#include <random>
#include <stdexcept>
#include <vector>

namespace quant::asian {

static double geometric_closed_form_call(const McParams& p) {
    // The fixings are S(i*T/n), i=1,...,n. Each successive independent log-return
    // appears in n, n-1, ..., 1 fixings. Sum the weights and squared weights.
    const double inv_n = 1.0 / p.num_steps;
    const double mean_time = .5 * p.time * (1 + inv_n);
    const double width = p.vol * std::sqrt(p.time * ((1 + inv_n) * (2 + inv_n) / 6));
    const double log_growth =
        (p.rate - p.dividend) * mean_time - p.vol * p.vol * p.time * (1 - inv_n * inv_n) / 12;
    const double expected = p.spot * std::exp(log_growth);
    const double discount = std::exp(-p.rate * p.time);
    if (p.strike == 0)
        return discount * expected;
    const double m = lognormal::log_ratio(p.spot, p.strike) + log_growth;
    if (width <= lognormal::narrow_width && std::abs(m) < .5)
        return lognormal::narrow_price(discount * p.strike, m, width, true);
    if (width == 0)
        return discount * std::max(0.0, expected - p.strike);
    const double d1 = m / width + .5 * width;
    return discount * (expected * bs::normal_cdf(d1) - p.strike * bs::normal_cdf(d1 - width));
}

asian::McStatistic price_mc(const McParams& p) {
    using quant::stats::Welford;
    Welford acc;
    const bool fixed_strike = p.payoff == Payoff::FixedStrike;
    if (p.num_paths == 0 || p.num_steps <= 0)
        throw std::invalid_argument("Asian pricing requires positive path and fixing counts");
    if (!std::isfinite(p.spot) || p.spot < 0 || !std::isfinite(p.rate) || !std::isfinite(p.dividend) ||
        !std::isfinite(p.vol) || p.vol < 0 || !std::isfinite(p.time) || p.time < 0 ||
        (fixed_strike && (!std::isfinite(p.strike) || p.strike < 0)))
        throw std::invalid_argument("Invalid Asian option parameters");
    if (p.qmc != Qmc::None &&
        p.num_steps > static_cast<int>(quant::qmc::SobolSequence::kMaxSupportedDimension)) {
        throw std::invalid_argument("asian::price_mc: Sobol dimension exceeds supported maximum");
    }
    if (p.time == 0 || p.spot == 0) {
        const double value = fixed_strike ? std::max(0.0, p.spot - p.strike) : 0.0;
        return {value, 0.0, value, value};
    }
    const double dt = p.time / static_cast<double>(p.num_steps);
    const double df_r = std::exp(-p.rate * p.time);
    const double drift_dt = (p.rate - p.dividend - 0.5 * p.vol * p.vol) * dt;
    const double vol_sdt = p.vol * std::sqrt(dt);

    const bool use_cv = p.use_geometric_cv && (p.avg == Average::Arithmetic) && fixed_strike;
    const double geo_cf = use_cv ? geometric_closed_form_call(p) : 0.0;

    if (!std::isfinite(df_r) || df_r == 0 || !std::isfinite(drift_dt) || !std::isfinite(vol_sdt) ||
        !std::isfinite(geo_cf))
        throw std::overflow_error("Asian parameters exceed floating-point range");

    pcg64 rng(p.seed ? p.seed : 0xC0FFEEULL);
    std::normal_distribution<double> normal(0.0, 1.0);
    std::vector<double> normals(static_cast<std::size_t>(p.num_steps));
    const bool use_qmc = p.qmc != Qmc::None;
    std::unique_ptr<quant::qmc::SobolSequence> sobol_seq;
    std::vector<double> sobol_point;
    if (use_qmc) {
        sobol_seq = std::make_unique<quant::qmc::SobolSequence>(
            static_cast<std::size_t>(p.num_steps), true,
            p.qmc == Qmc::SobolScrambled ? p.seed : quant::qmc::SobolSequence::kDefaultShiftSeed);
        sobol_point.resize(static_cast<std::size_t>(p.num_steps));
    }

    // For small moves, average changes relative to spot. A price rounded to spot at
    // each date would erase both the arithmetic payoff and the geometric control.
    const bool centered = p.vol * std::sqrt(p.time) <= lognormal::narrow_width &&
                          std::abs((p.rate - p.dividend) * p.time) < .25;
    auto run_path = [&](const std::vector<double>& draws) {
        double growth = 0;
        double last = 0;
        double arith_acc = 0;
        double log_acc = 0;
        for (int t = 0; t < p.num_steps; ++t) {
            const double z = draws[static_cast<std::size_t>(t)];
            const double increment = drift_dt + vol_sdt * z;
            growth += increment;
            last = centered ? p.spot * std::expm1(growth) : p.spot * std::exp(growth);
            arith_acc += last;
            log_acc += (p.num_steps - t) * increment;
        }
        const double arith = arith_acc / p.num_steps;
        const double mean_log = log_acc / p.num_steps;
        const double geom =
            p.num_steps == 1 ? last : p.spot * (centered ? std::expm1(mean_log) : std::exp(mean_log));
        const double average = p.avg == Average::Arithmetic ? arith : geom;
        if (!std::isfinite(last) || !std::isfinite(average) || (use_cv && !std::isfinite(geom)))
            throw std::overflow_error("Non-finite Asian path");
        const double strike = centered ? p.strike - p.spot : p.strike;
        const double payoff = std::max(0.0, fixed_strike ? average - strike : last - average);
        // Difference first: with one fixing the two payoffs cancel exactly.
        const double sample =
            use_cv ? geo_cf + df_r * (payoff - std::max(0.0, geom - strike)) : df_r * payoff;
        if (!std::isfinite(sample))
            throw std::overflow_error("Non-finite Asian payoff");
        return sample;
    };

    std::vector<double> antithetic_draws(static_cast<std::size_t>(p.num_steps));

    for (std::uint64_t i = 0; i < p.num_paths; ++i) {
        if (use_qmc) {
            sobol_seq->generate(i, sobol_point.data());
            for (int t = 0; t < p.num_steps; ++t) {
                const double u = sobol_point[static_cast<std::size_t>(t)];
                normals[static_cast<std::size_t>(t)] = quant::math::inverse_normal_cdf(u);
            }
        } else {
            for (int t = 0; t < p.num_steps; ++t) {
                normals[static_cast<std::size_t>(t)] = normal(rng);
            }
        }
        double sample = run_path(normals);
        if (p.antithetic) {
            for (int t = 0; t < p.num_steps; ++t) {
                antithetic_draws[static_cast<std::size_t>(t)] = -normals[static_cast<std::size_t>(t)];
            }
            const double antithetic_sample = run_path(antithetic_draws);
            sample = std::midpoint(sample, antithetic_sample);
        }
        acc.add(sample);
    }

    const double var = acc.variance();
    const double se = std::sqrt(var / static_cast<double>(acc.count));
    const double half = quant::math::kZ95 * se;
    const double mean = acc.mean;
    if (!std::isfinite(mean - half) || !std::isfinite(mean + half))
        throw std::overflow_error("Non-finite Asian estimate");
    const bool deterministic = p.vol == 0 || (p.num_steps == 1 && (!fixed_strike || use_cv));
    if (!deterministic && (use_qmc || acc.count == 1)) {
        const double unavailable = std::numeric_limits<double>::quiet_NaN();
        return {mean, unavailable, unavailable, unavailable};
    }
    return {mean, se, mean - half, mean + half};
}

} // namespace quant::asian
