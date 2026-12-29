#include "quant/mc_barrier.hpp"

#include "quant/black_scholes.hpp"
#include "quant/math.hpp"
#include "quant/qmc/brownian_bridge.hpp"
#include "quant/qmc/sobol.hpp"
#include "quant/stats.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <memory>
#include <numbers>
#include <random>
#include <stdexcept>
#include <vector>

#include <pcg_random.hpp>

#ifdef QUANT_HAS_OPENMP
#include <omp.h>
#endif

namespace quant::mc {

namespace {

bool is_knock_out(const BarrierSpec& spec) {
    return spec.type == BarrierType::DownOut || spec.type == BarrierType::UpOut;
}

bool is_up_barrier(const BarrierSpec& spec) {
    return spec.type == BarrierType::UpOut || spec.type == BarrierType::UpIn;
}

bool barrier_triggered(const BarrierSpec& spec, double S) {
    return is_up_barrier(spec) ? (S >= spec.B) : (S <= spec.B);
}

struct StepParameters {
    double rate;
    double dividend;
    double vol;
};

StepParameters at_time(const McParams& p, double t) {
    return {p.rate_schedule ? p.rate_schedule->value(t) : p.rate,
            p.dividend_schedule ? p.dividend_schedule->value(t) : p.dividend,
            p.vol_schedule ? p.vol_schedule->value(t) : p.vol};
}

// A barrier already knocked in has the terminal law of a vanilla option.
// Match the path engine's step midpoints and average variance, not volatility.
double active_vanilla(const McParams& p, double strike, OptionType opt) {
    StepParameters effective{p.rate, p.dividend, p.vol};
    if (p.time > 0.0 && (p.rate_schedule || p.dividend_schedule || p.vol_schedule)) {
        const int steps = std::max(1, p.num_steps);
        const double dt = p.time / steps;
        double r = 0.0, q = 0.0, variance = 0.0;
        for (int i = 0; i < steps; ++i) {
            const auto v = at_time(p, (i + 0.5) * dt);
            r += v.rate;
            q += v.dividend;
            variance += v.vol * v.vol;
        }
        effective = {r / steps, q / steps, std::sqrt(variance / steps)};
    }
    return opt == OptionType::Call
               ? bs::call_price(p.spot, strike, effective.rate, effective.dividend, effective.vol, p.time)
               : bs::put_price(p.spot, strike, effective.rate, effective.dividend, effective.vol, p.time);
}

double crossing_probability(double S_prev, double S_next, double B, double sigma, double dt,
                            bool up_barrier) {
    // Endpoints are checked before this conditional bridge calculation.
    if (sigma == 0.0 || dt == 0.0) {
        return 0.0;
    }
    if (up_barrier) {
        if (S_prev >= B || S_next >= B) {
            return 1.0;
        }
        const double log1 = std::log(B / S_prev);
        const double log2 = std::log(B / S_next);
        const double exponent = -2.0 * log1 * log2 / (sigma * sigma * dt);
        return std::clamp(std::exp(std::min(exponent, 0.0)), 0.0, 1.0);
    } else {
        if (S_prev <= B || S_next <= B) {
            return 1.0;
        }
        const double log1 = std::log(S_prev / B);
        const double log2 = std::log(S_next / B);
        const double exponent = -2.0 * log1 * log2 / (sigma * sigma * dt);
        return std::clamp(std::exp(std::min(exponent, 0.0)), 0.0, 1.0);
    }
}

McStatistic summarize(const quant::stats::Welford& acc) {
    McStatistic stat{};
    if (acc.count == 0) {
        stat.value = 0.0;
        stat.std_error = 0.0;
        stat.ci_low = 0.0;
        stat.ci_high = 0.0;
        return stat;
    }
    stat.value = acc.mean;
    const double variance = acc.variance();
    if (acc.count > 1 && variance >= 0.0) {
        const double se = std::sqrt(variance / static_cast<double>(acc.count));
        const double half_width = quant::math::kZ95 * se;
        stat.std_error = se;
        stat.ci_low = stat.value - half_width;
        stat.ci_high = stat.value + half_width;
    } else {
        stat.std_error = 0.0;
        stat.ci_low = stat.value;
        stat.ci_high = stat.value;
    }
    return stat;
}

struct BarrierMcContext {
    const McParams& params;
    double strike;
    OptionType opt;
    BarrierSpec barrier;
    int steps;
    bool use_qmc;
    bool scrambled;
    bool use_bridge;
    double dt;
    double drift_dt;
    double sqrt_dt;
    bool use_schedule;
    std::vector<double> drift_step;
    std::vector<double> sigma_step;
    std::vector<double> rebate_discount;
    double discount;
    bool knock_out;
    bool up_barrier;
};

struct WorkerContext {
    const BarrierMcContext& ctx;
    const qmc::SobolSequence* sobol;
    int sobol_dim;
};

struct PathWorkspace {
    std::vector<double> normals;
    std::vector<double> uniforms;
    std::vector<double> normals_antithetic;
    std::vector<double> uniforms_antithetic;
    std::vector<double> increments;
    std::vector<double> increments_antithetic;
    std::vector<double> sobol_point;
};

double run_path(const BarrierMcContext& ctx, const std::vector<double>& increments,
                const std::vector<double>& uniforms) {
    double logS = std::log(ctx.params.spot);
    double S_prev = ctx.params.spot;

    bool knocked_out = false;
    bool knocked_in = false;
    double rebate_pv = 0.0;

    const int steps = ctx.steps;
    const double dt = ctx.dt;

    for (int i = 0; i < steps; ++i) {
        const double incr = increments[i];
        const double sigma_step =
            ctx.use_schedule ? ctx.sigma_step[static_cast<std::size_t>(i)] : ctx.params.vol;
        const double drift_step =
            ctx.use_schedule ? ctx.drift_step[static_cast<std::size_t>(i)] : ctx.drift_dt;
        const double logS_next = logS + drift_step + sigma_step * incr;
        const double S_next = std::exp(logS_next);

        bool cross = false;
        if (ctx.up_barrier) {
            if (S_prev >= ctx.barrier.B || S_next >= ctx.barrier.B) {
                cross = true;
            } else {
                const double p_hit =
                    crossing_probability(S_prev, S_next, ctx.barrier.B, sigma_step, dt, true);
                if (p_hit > 0.0) {
                    const double u = uniforms[i];
                    cross = (u < p_hit);
                }
            }
        } else {
            if (S_prev <= ctx.barrier.B || S_next <= ctx.barrier.B) {
                cross = true;
            } else {
                const double p_hit =
                    crossing_probability(S_prev, S_next, ctx.barrier.B, sigma_step, dt, false);
                if (p_hit > 0.0) {
                    const double u = uniforms[i];
                    cross = (u < p_hit);
                }
            }
        }

        if (cross) {
            if (ctx.knock_out) {
                knocked_out = true;
                if (ctx.barrier.rebate > 0.0) {
                    const double tau = dt * static_cast<double>(i + 1);
                    const double discount = ctx.rebate_discount.empty()
                                                ? std::exp(-ctx.params.rate * tau)
                                                : ctx.rebate_discount[static_cast<std::size_t>(i)];
                    rebate_pv = ctx.barrier.rebate * discount;
                }
                logS = logS_next;
                S_prev = S_next;
                break;
            } else {
                knocked_in = true;
            }
        }

        logS = logS_next;
        S_prev = S_next;
    }

    // A terminal stock control centered on its unconditional expectation is
    // biased when applied only to survivors. Use the contract payoff directly.
    if (ctx.knock_out) {
        if (knocked_out) {
            if (rebate_pv > 0.0) {
                return rebate_pv;
            }
            return ctx.barrier.rebate * ctx.discount;
        }
        const double payoff = (ctx.opt == OptionType::Call) ? std::max(0.0, S_prev - ctx.strike)
                                                            : std::max(0.0, ctx.strike - S_prev);
        return ctx.discount * payoff;
    }

    // knock-in
    if (knocked_in) {
        const double payoff = (ctx.opt == OptionType::Call) ? std::max(0.0, S_prev - ctx.strike)
                                                            : std::max(0.0, ctx.strike - S_prev);
        return ctx.discount * payoff;
    }

    return ctx.barrier.rebate * ctx.discount;
}

quant::stats::Welford simulate_range(std::uint64_t begin, std::uint64_t end, std::uint64_t seed_offset,
                                     const WorkerContext& worker) {
    quant::stats::Welford acc;
    if (begin >= end) {
        return acc;
    }

    const BarrierMcContext& ctx = worker.ctx;
    PathWorkspace workspace;
    workspace.normals.resize(ctx.steps);
    workspace.uniforms.resize(ctx.steps);
    workspace.increments.resize(ctx.steps);
    if (ctx.params.antithetic) {
        workspace.normals_antithetic.resize(ctx.steps);
        workspace.uniforms_antithetic.resize(ctx.steps);
        workspace.increments_antithetic.resize(ctx.steps);
    }
    if (ctx.use_qmc) {
        workspace.sobol_point.resize(static_cast<std::size_t>(worker.sobol_dim));
    }

    std::unique_ptr<qmc::BrownianBridge> bridge;
    std::unique_ptr<qmc::BrownianBridge> bridge_antithetic;
    if (ctx.use_bridge && ctx.steps > 1) {
        bridge = std::make_unique<qmc::BrownianBridge>(ctx.steps, ctx.params.time);
        if (ctx.params.antithetic) {
            bridge_antithetic = std::make_unique<qmc::BrownianBridge>(ctx.steps, ctx.params.time);
        }
    }

    pcg64 rng(seed_offset);
    std::normal_distribution<double> normal(0.0, 1.0);
    std::uniform_real_distribution<double> uniform(0.0, 1.0);

    for (std::uint64_t idx = begin; idx < end; ++idx) {
        if (ctx.use_qmc) {
            worker.sobol->generate(idx, workspace.sobol_point.data());
            for (int j = 0; j < ctx.steps; ++j) {
                const double eps = std::numeric_limits<double>::min();
                const double maxu = 1.0 - std::numeric_limits<double>::epsilon();
                double u_norm = std::clamp(workspace.sobol_point[j], eps, maxu);
                double u_hit = std::clamp(workspace.sobol_point[ctx.steps + j], eps, maxu);
                workspace.normals[j] = quant::math::inverse_normal_cdf(u_norm);
                workspace.uniforms[j] = u_hit;
                if (ctx.params.antithetic) {
                    workspace.normals_antithetic[j] = -workspace.normals[j];
                    workspace.uniforms_antithetic[j] = 1.0 - u_hit;
                }
            }
        } else {
            if (ctx.params.rng == quant::rng::Mode::Counter) {
                for (int j = 0; j < ctx.steps; ++j) {
                    const std::uint32_t step_id = static_cast<std::uint32_t>(j);
                    const double z = quant::rng::normal(seed_offset, idx, step_id, 0U, 0U);
                    const double u = quant::rng::uniform(seed_offset, idx, step_id, 1U, 0U);
                    workspace.normals[j] = z;
                    workspace.uniforms[j] = u;
                    if (ctx.params.antithetic) {
                        workspace.normals_antithetic[j] = -z;
                        workspace.uniforms_antithetic[j] = 1.0 - u;
                    }
                }
            } else {
                for (int j = 0; j < ctx.steps; ++j) {
                    workspace.normals[j] = normal(rng);
                    workspace.uniforms[j] = uniform(rng);
                    if (ctx.params.antithetic) {
                        workspace.normals_antithetic[j] = -workspace.normals[j];
                        workspace.uniforms_antithetic[j] = 1.0 - workspace.uniforms[j];
                    }
                }
            }
        }

        if (ctx.use_bridge && ctx.steps > 1) {
            bridge->transform(workspace.normals.data(), workspace.increments.data());
            if (ctx.params.antithetic) {
                bridge_antithetic->transform(workspace.normals_antithetic.data(),
                                             workspace.increments_antithetic.data());
            }
        } else {
            for (int j = 0; j < ctx.steps; ++j) {
                workspace.increments[j] = ctx.sqrt_dt * workspace.normals[j];
                if (ctx.params.antithetic) {
                    workspace.increments_antithetic[j] = ctx.sqrt_dt * workspace.normals_antithetic[j];
                }
            }
        }

        double sample = run_path(ctx, workspace.increments, workspace.uniforms);
        if (ctx.params.antithetic) {
            const double sample_antithetic =
                run_path(ctx, workspace.increments_antithetic, workspace.uniforms_antithetic);
            sample = 0.5 * (sample + sample_antithetic);
        }
        acc.add(sample);
    }

    return acc;
}

} // namespace

McResult price_barrier_option(const McParams& base, double strike, OptionType opt,
                              const BarrierSpec& barrier) {
    if (base.num_paths == 0) {
        return McResult{McStatistic{0.0, 0.0, 0.0, 0.0}};
    }
    if (strike <= 0.0) {
        throw std::invalid_argument("Strike must be positive");
    }
    if (barrier.B <= 0.0) {
        throw std::invalid_argument("Barrier level must be positive");
    }
    if (base.spot <= 0.0) {
        throw std::invalid_argument("Spot must be positive");
    }

    const bool knocked = barrier_triggered(barrier, base.spot);
    if (knocked) {
        if (is_knock_out(barrier)) {
            const double value = barrier.rebate;
            return McResult{McStatistic{value, 0.0, value, value}};
        }
        const double vanilla = active_vanilla(base, strike, opt);
        return McResult{McStatistic{vanilla, 0.0, vanilla, vanilla}};
    }

    const int steps = std::max(1, base.num_steps);
    const bool use_qmc = base.qmc != McParams::Qmc::None;
    const bool scrambled = base.qmc == McParams::Qmc::SobolScrambled;
    const bool use_bridge = (base.bridge == McParams::Bridge::BrownianBridge);

    const int dims_per_step = 2; // normal + uniform
    const int sobol_dim = steps * dims_per_step;
    if (use_qmc && sobol_dim > static_cast<int>(qmc::SobolSequence::kMaxSupportedDimension)) {
        throw std::invalid_argument("Sobol dimension exceeded; reduce num_steps or disable QMC");
    }

    const double dt = base.time / static_cast<double>(steps);
    BarrierMcContext ctx{base,
                         strike,
                         opt,
                         barrier,
                         steps,
                         use_qmc,
                         scrambled,
                         use_bridge,
                         dt,
                         (base.rate - base.dividend - 0.5 * base.vol * base.vol) * dt,
                         std::sqrt(dt),
                         false,
                         {},
                         {},
                         {},
                         0.0,
                         is_knock_out(barrier),
                         is_up_barrier(barrier)};

    bool has_schedule =
        base.rate_schedule.has_value() || base.dividend_schedule.has_value() || base.vol_schedule.has_value();
    double integrated_rate = 0.0;
    if (has_schedule) {
        ctx.use_schedule = true;
        ctx.drift_step.resize(static_cast<std::size_t>(steps));
        ctx.sigma_step.resize(static_cast<std::size_t>(steps));
        const bool discount_rebates = ctx.knock_out && barrier.rebate > 0.0 && base.rate_schedule.has_value();
        if (discount_rebates) {
            ctx.rebate_discount.reserve(static_cast<std::size_t>(steps));
        }
        for (int i = 0; i < steps; ++i) {
            const double mid = (static_cast<double>(i) + 0.5) * dt;
            const auto [r, q, sig] = at_time(base, mid);
            ctx.drift_step[static_cast<std::size_t>(i)] = (r - q - 0.5 * sig * sig) * dt;
            ctx.sigma_step[static_cast<std::size_t>(i)] = sig;
            integrated_rate += r * dt;
            if (discount_rebates) {
                ctx.rebate_discount.push_back(std::exp(-integrated_rate));
            }
        }
    } else {
        integrated_rate = base.rate * base.time;
    }
    ctx.discount = std::exp(-integrated_rate);

    std::unique_ptr<qmc::SobolSequence> sobol;
    if (use_qmc) {
        sobol = std::make_unique<qmc::SobolSequence>(sobol_dim, scrambled, base.seed);
    }

    WorkerContext worker{ctx, sobol.get(), sobol_dim};

    quant::stats::Welford total;

#ifdef QUANT_HAS_OPENMP
    const std::uint64_t N = base.num_paths;
    const int max_threads = omp_get_max_threads();
    std::vector<quant::stats::Welford> partial(max_threads);
    const std::uint64_t counter_seed = base.seed ? base.seed : 0x517cc1b727220a95ULL;

#pragma omp parallel
    {
        const int tid = omp_get_thread_num();
        const int nthreads = omp_get_num_threads();
        const std::uint64_t begin = (tid * N) / nthreads;
        const std::uint64_t end = ((tid + 1) * N) / nthreads;
        const std::uint64_t seed_offset =
            (base.rng == quant::rng::Mode::Counter)
                ? counter_seed
                : base.seed + 0x517cc1b727220a95ULL * static_cast<std::uint64_t>(tid + 1);
        partial[tid] = simulate_range(begin, end, seed_offset, worker);
    }

    for (const auto& part : partial) {
        total.merge(part);
    }
#else
    const std::uint64_t seed_offset = (base.rng == quant::rng::Mode::Counter)
                                          ? (base.seed ? base.seed : 0x517cc1b727220a95ULL)
                                          : (base.seed ? base.seed : 0x517cc1b727220a95ULL);
    total = simulate_range(0, base.num_paths, seed_offset, worker);
#endif

    return McResult{summarize(total)};
}

} // namespace quant::mc
