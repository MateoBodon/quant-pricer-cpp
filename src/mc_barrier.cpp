#include "quant/mc_barrier.hpp"
#include "mc_inputs.hpp"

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
    const double value =
        opt == OptionType::Call
            ? bs::call_price(p.spot, strike, effective.rate, effective.dividend, effective.vol, p.time)
            : bs::put_price(p.spot, strike, effective.rate, effective.dividend, effective.vol, p.time);
    if (!std::isfinite(value))
        throw std::overflow_error("Activated barrier price exceeds floating-point range");
    return value;
}

double log_barrier_ratio(double barrier, double spot) {
    const double delta = (barrier - spot) / spot;
    if (std::abs(delta) < 0.5)
        return std::log1p(delta);
    return std::log(barrier) - std::log(spot);
}

struct BarrierMcContext {
    const McParams& params;
    double strike;
    OptionType opt;
    BarrierSpec barrier;
    int steps;
    bool use_qmc;
    bool use_bridge;
    double dt;
    double drift_dt;
    double sqrt_dt;
    bool use_schedule;
    std::vector<double> cumulative_drift;
    std::vector<double> sigma_step;
    std::vector<double> rebate_discount;
    double discount;
    bool knock_out;
    bool up_barrier;
    double log_barrier;
    double log_strike;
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
    // Measure distance in log returns from the starting stock. Comparing exp(log(S) + drift)
    // to the barrier can turn a deterministic touch into a miss.
    double log_return = 0.0;
    double diffusion = 0.0;
    bool hit = false;
    for (int i = 0; i < ctx.steps; ++i) {
        const double sigma = ctx.use_schedule ? ctx.sigma_step[i] : ctx.params.vol;
        const double prior = log_return;
        if (ctx.use_schedule) {
            if (sigma != 0.0)
                diffusion += sigma * increments[i];
            log_return = ctx.cumulative_drift[i] + diffusion;
        } else if (sigma == 0.0)
            log_return = (ctx.params.rate - ctx.params.dividend) *
                         (ctx.params.time * (static_cast<double>(i + 1) / ctx.steps));
        else
            log_return += ctx.drift_dt + sigma * increments[i];
        if (!std::isfinite(log_return))
            return std::numeric_limits<double>::quiet_NaN();
        if (hit)
            continue;

        hit = ctx.up_barrier ? log_return >= ctx.log_barrier : log_return <= ctx.log_barrier;
        const double variance = sigma * sigma * ctx.dt;
        if (!hit && variance > 0.0) {
            // A Brownian bridge can cross even when both endpoints are on the safe side.
            const double product = (ctx.log_barrier - prior) * (ctx.log_barrier - log_return);
            hit = uniforms[i] < std::exp(-2.0 * product / variance);
        }
        if (hit && ctx.knock_out) {
            if (ctx.barrier.rebate == 0)
                return 0.0;
            const double tau = ctx.dt * static_cast<double>(i + 1);
            const double discount =
                ctx.rebate_discount.empty() ? std::exp(-ctx.params.rate * tau) : ctx.rebate_discount[i];
            return ctx.barrier.rebate * discount;
        }
    }
    if (!ctx.knock_out && !hit)
        return ctx.barrier.rebate * ctx.discount;
    // Apply the contract payoff directly. A stock control on survivors alone is biased.
    const double m = log_return - ctx.log_strike;
    if (std::abs(m) < .5) {
        const double change = ctx.strike * std::expm1(m);
        return ctx.discount * std::max(0., ctx.opt == OptionType::Call ? change : -change);
    }
    const double terminal = ctx.params.spot * std::exp(log_return);
    if (!std::isfinite(terminal))
        return std::numeric_limits<double>::quiet_NaN();
    const double payoff = ctx.opt == OptionType::Call ? std::max(0.0, terminal - ctx.strike)
                                                      : std::max(0.0, ctx.strike - terminal);
    return ctx.discount * payoff;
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
                const double u_norm = workspace.sobol_point[j];
                const double u_hit = workspace.sobol_point[ctx.steps + j];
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
    int actual_threads = 0;
    return detail::price_barrier_option(base, strike, opt, barrier, actual_threads);
}

McResult detail::price_barrier_option(const McParams& base, double strike, OptionType opt,
                                      const BarrierSpec& barrier, int& actual_threads) {
    actual_threads = 0;
    detail::validate_inputs(base, strike);
    if (strike <= 0 || !std::isfinite(barrier.B) || barrier.B <= 0 || !std::isfinite(barrier.rebate) ||
        barrier.rebate < 0)
        throw std::invalid_argument("Barrier MC needs positive strike and barrier and nonnegative rebate");

    const bool knocked = barrier_triggered(barrier, base.spot);
    if (knocked) {
        if (is_knock_out(barrier)) {
            const double value = barrier.rebate;
            return McResult{McStatistic{value, 0.0, value, value}};
        }
        const double vanilla = active_vanilla(base, strike, opt);
        return McResult{McStatistic{vanilla, 0.0, vanilla, vanilla}};
    }

    if (base.time == 0.0) {
        const double intrinsic =
            opt == OptionType::Call ? std::max(0.0, base.spot - strike) : std::max(0.0, strike - base.spot);
        const double value = is_knock_out(barrier) ? intrinsic : barrier.rebate;
        return McResult{McStatistic{value, 0.0, value, value}};
    }
    const int steps = base.num_steps;
    const bool use_qmc = base.qmc != McParams::Qmc::None;
    const bool scrambled = base.qmc == McParams::Qmc::SobolScrambled;
    const bool use_bridge = (base.bridge == McParams::Bridge::BrownianBridge);

    const int dims_per_step = 2; // normal + uniform
    if (use_qmc && steps > static_cast<int>(qmc::SobolSequence::kMaxSupportedDimension) / dims_per_step) {
        throw std::invalid_argument("Sobol dimension exceeded; reduce num_steps or disable QMC");
    }
    const int sobol_dim = use_qmc ? steps * dims_per_step : 0;

    const double dt = base.time / static_cast<double>(steps);
    BarrierMcContext ctx{base,
                         strike,
                         opt,
                         barrier,
                         steps,
                         use_qmc,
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
                         is_up_barrier(barrier),
                         log_barrier_ratio(barrier.B, base.spot),
                         log_barrier_ratio(strike, base.spot)};

    bool has_schedule =
        base.rate_schedule.has_value() || base.dividend_schedule.has_value() || base.vol_schedule.has_value();
    double integrated_rate = 0.0;
    if (has_schedule) {
        ctx.use_schedule = true;
        ctx.cumulative_drift.resize(static_cast<std::size_t>(steps));
        ctx.sigma_step.resize(static_cast<std::size_t>(steps));
        const bool discount_rebates = ctx.knock_out && barrier.rebate > 0.0 && base.rate_schedule.has_value();
        if (discount_rebates) {
            ctx.rebate_discount.reserve(static_cast<std::size_t>(steps));
        }
        // Integrate each constant-drift stretch from its start. Summing a
        // rounded drift at every step can miss a deterministic touch even
        // when a schedule merely repeats the flat rate.
        double from = 0, prior_drift = 0, prior_level = 0;
        for (int i = 0; i < steps; ++i) {
            const double mid = (static_cast<double>(i) + 0.5) * dt;
            const auto [r, q, sig] = at_time(base, mid);
            const double drift = r - q - 0.5 * sig * sig;
            if (i > 0 && drift != prior_drift) {
                from = base.time * (static_cast<double>(i) / steps);
                prior_level = ctx.cumulative_drift[i - 1];
            }
            prior_drift = drift;
            const double end = base.time * (static_cast<double>(i + 1) / steps);
            ctx.cumulative_drift[i] = prior_level + drift * (end - from);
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
    if (!std::isfinite(ctx.discount) || !ctx.discount)
        throw std::overflow_error("Barrier discount exceeds floating-point range");

    const bool deterministic = has_schedule ? std::all_of(ctx.sigma_step.begin(), ctx.sigma_step.end(),
                                                          [](double v) { return v == 0; })
                                            : base.vol == 0;
    if (deterministic) {
        // Neither a shock nor a crossing draw enters a zero-variance step.
        const double value = run_path(ctx, {}, {});
        if (!std::isfinite(value))
            throw std::overflow_error("Non-finite deterministic barrier payoff");
        return McResult{McStatistic{value, 0.0, value, value}};
    }
    std::unique_ptr<qmc::SobolSequence> sobol;
    if (use_qmc) {
        sobol = std::make_unique<qmc::SobolSequence>(
            sobol_dim, true, scrambled ? base.seed : qmc::SobolSequence::kDefaultShiftSeed);
    }

    WorkerContext worker{ctx, sobol.get(), sobol_dim};

    quant::stats::Welford total;
    constexpr std::uint64_t stride = 0x517cc1b727220a95ULL;

#ifdef QUANT_HAS_OPENMP
    const std::uint64_t N = base.num_paths;
    const int max_threads = omp_get_max_threads();
    std::vector<quant::stats::Welford> partial(max_threads);

#pragma omp parallel
    {
        const int tid = omp_get_thread_num();
        const int nthreads = omp_get_num_threads();
        const std::uint64_t begin = (tid * N) / nthreads;
        const std::uint64_t end = ((tid + 1) * N) / nthreads;
        if (tid == 0)
            actual_threads = nthreads;
        const auto seed_offset = detail::worker_seed(base, stride, tid, nthreads);
        partial[tid] = simulate_range(begin, end, seed_offset, worker);
    }

    for (const auto& part : partial) {
        total.merge(part);
    }
#else
    actual_threads = 1;
    const auto seed_offset = detail::worker_seed(base, stride, 0, 1);
    total = simulate_range(0, base.num_paths, seed_offset, worker);
#endif

    if (!std::isfinite(total.mean))
        throw std::overflow_error("Non-finite Monte Carlo estimate");
    if (use_qmc)
        return McResult{McStatistic::point_estimate(total.mean)};
    return McResult{detail::summarize(total)};
}

} // namespace quant::mc
