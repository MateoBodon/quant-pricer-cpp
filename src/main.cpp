#include "mc_inputs.hpp"
#include "quant/american.hpp"
#include "quant/asian.hpp"
#include "quant/barrier.hpp"
#include "quant/black_scholes.hpp"
#include "quant/bs_barrier.hpp"
#include "quant/digital.hpp"
#include "quant/heston.hpp"
#include "quant/lookback.hpp"
#include "quant/math.hpp"
#include "quant/mc.hpp"
#include "quant/mc_barrier.hpp"
#include "quant/pde.hpp"
#include "quant/pde_barrier.hpp"
#include "quant/qmc/sobol.hpp"
#include "quant/risk.hpp"
#include "quant/version.hpp"
#include <algorithm>
#include <cctype>
#include <cerrno>
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>
#include <vector>

#ifdef QUANT_HAS_OPENMP
#include <omp.h>
#endif

namespace {

std::string to_lower(std::string s) {
    for (auto& ch : s) {
        ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    }
    return s;
}

quant::OptionType parse_option(const std::string& token) {
    std::string v = to_lower(token);
    if (v == "call" || v == "c")
        return quant::OptionType::Call;
    if (v == "put" || v == "p")
        return quant::OptionType::Put;
    throw std::runtime_error("Unknown option type: " + token);
}

quant::OptionType parse_pde_option(const std::string& token) { return parse_option(token); }

quant::mc::McParams::Qmc parse_qmc_sampler(const std::string& token) {
    std::string v = to_lower(token);
    if (v == "none" || v == "0")
        return quant::mc::McParams::Qmc::None;
    if (v == "sobol" || v == "1")
        return quant::mc::McParams::Qmc::Sobol;
    if (v == "sobol_scrambled" || v == "scrambled" || v == "2")
        return quant::mc::McParams::Qmc::SobolScrambled;
    throw std::runtime_error("Unknown sampler: " + token);
}

quant::mc::McParams::Bridge parse_bridge_mode(const std::string& token) {
    std::string v = to_lower(token);
    if (v == "none" || v == "0")
        return quant::mc::McParams::Bridge::None;
    if (v == "bb" || v == "brownian" || v == "bridge" || v == "brownianbridge" || v == "1")
        return quant::mc::McParams::Bridge::BrownianBridge;
    throw std::runtime_error("Unknown bridge mode: " + token);
}

quant::rng::Mode parse_rng_mode(const std::string& token) {
    std::string v = to_lower(token);
    if (v == "counter" || v == "cb")
        return quant::rng::Mode::Counter;
    if (v == "mt19937" || v == "mt" || v == "pcg" || v == "pcg64")
        return quant::rng::Mode::Mt19937;
    throw std::runtime_error("Unknown rng mode: " + token);
}

void apply_thread_override(int threads) {
#ifdef QUANT_HAS_OPENMP
    // Some runtimes accept omp_set_num_threads but ignore OMP_THREAD_LIMIT.
    // Cap the request before the price and Greeks regions select their streams.
    int requested = threads > 0 ? threads : omp_get_max_threads();
    if (const char* raw = std::getenv("OMP_THREAD_LIMIT")) {
        char* end = nullptr;
        errno = 0;
        const long cap = std::strtol(raw, &end, 10);
        while (*end && std::isspace(static_cast<unsigned char>(*end)))
            ++end;
        if (!errno && !*end && cap > 0 && cap < requested)
            requested = static_cast<int>(cap);
    }
    omp_set_num_threads(requested);
#else
    (void)threads;
#endif
}

void check_mc_stat(const quant::mc::McStatistic& s, bool allow_point_estimate = false) {
    if (!std::isfinite(s.value))
        throw std::overflow_error("Non-finite Monte Carlo estimate");
    if (allow_point_estimate && std::isnan(s.std_error) && std::isnan(s.ci_low) && std::isnan(s.ci_high))
        return;
    if (!std::isfinite(s.std_error) || !std::isfinite(s.ci_low) || !std::isfinite(s.ci_high))
        throw std::overflow_error("Non-finite Monte Carlo uncertainty");
}

const char* rng_name(quant::rng::Mode mode) {
    // The legacy mt19937 selector calls pcg64 in both MC engines.
    return mode == quant::rng::Mode::Counter ? "counter" : "pcg64";
}

void print_mc_result(const quant::mc::McResult& res, bool show_ci) {
    const auto& s = res.estimate;
    std::cout << s.value;
    if (std::isnan(s.std_error)) {
        std::cout << " (one Sobol run";
        if (show_ci)
            std::cout << ", no confidence interval";
        std::cout << ")\n";
    } else {
        std::cout << " (se=" << s.std_error;
        if (show_ci)
            std::cout << ", 95% CI=[" << s.ci_low << ", " << s.ci_high << "]";
        std::cout << ")\n";
    }
}

// Leave the object open for the optional Greeks. Check every field before writing any JSON.
void begin_mc_json(const quant::mc::McResult& res, const quant::mc::McParams& p, int actual_threads) {
    using Qmc = quant::mc::McParams::Qmc;
    const auto& s = res.estimate;
    std::cout << std::setprecision(std::numeric_limits<double>::max_digits10) << "{\"price\":" << s.value;
    if (std::isnan(s.std_error))
        std::cout << R"(,"std_error":null,"ci_low":null,"ci_high":null)";
    else
        std::cout << ",\"std_error\":" << s.std_error << ",\"ci_low\":" << s.ci_low
                  << ",\"ci_high\":" << s.ci_high;
    std::cout << ",\"paths\":" << p.num_paths << ",\"seed\":" << p.seed
              << ",\"antithetic\":" << (p.antithetic ? 1 : 0)
              << ",\"control_variate\":" << (p.control_variate ? "true" : "false");
    if (p.qmc == Qmc::None) {
        std::cout << R"(,"sampler":"prng","rng":")" << rng_name(p.rng) << '"';
    } else {
        const bool fixed = p.qmc == Qmc::Sobol;
        const auto seed = fixed || p.seed == 0 ? quant::qmc::SobolSequence::kDefaultShiftSeed : p.seed;
        // Keep all 64 bits when read in a browser.
        std::cout << R"(,"sampler":")" << (fixed ? "sobol" : "sobol_scrambled")
                  << R"(","rng":"sobol","digital_shift_seed":")" << seed << '"';
    }
    int limit = 1;
#ifdef QUANT_HAS_OPENMP
    limit = omp_get_max_threads();
#endif
    std::cout << ",\"bridge\":\"" << (p.bridge == quant::mc::McParams::Bridge::None ? "none" : "bb")
              << "\",\"steps\":" << p.num_steps << ",\"threads\":" << limit << R"(,"actual_threads":)"
              << actual_threads;
}

void print_scalar(double value, bool json) {
    if (json) {
        std::cout << "{\"price\":" << value << "}\n";
    } else {
        std::cout << value << "\n";
    }
}

void print_psor(const quant::american::PsorResult& res, bool json) {
    if (json) {
        std::cout << std::boolalpha << R"({"price":)";
        if (res.converged)
            std::cout << res.price;
        else
            std::cout << "null";
        std::cout << R"(,"iterations":)" << res.total_iterations << R"(,"max_residual":)" << res.max_residual
                  << R"(,"converged":)" << res.converged << R"(,"unconverged_steps":)"
                  << res.unconverged_steps << R"(,"last_iterate":)" << res.price << "}\n";
    } else {
        std::cout << res.checked_price() << " (iterations=" << res.total_iterations
                  << ", max residual=" << res.max_residual << ")\n";
    }
}

void print_lsmc(const quant::american::LsmcResult& res, bool json) {
    const auto& d = res.diagnostics;
    if (json) {
        std::cout << std::boolalpha << "{\"price\":" << res.price << ",\"std_error\":" << res.std_error
                  << ",\"exercise_now\":" << d.exercise_now << ",\"deterministic\":" << d.deterministic
                  << ",\"training_units\":" << d.training_units
                  << ",\"evaluation_units\":" << d.evaluation_units << ",\"antithetic\":" << d.antithetic
                  << ",\"training_continuation\":" << d.training_continuation
                  << ",\"wait_value\":" << d.wait_value << ",\"wait_std_error\":" << d.wait_std_error;
        auto emit_array = [](const char* field, const auto& values) {
            std::cout << ",\"" << field << "\":[";
            for (std::size_t i = 0; i < values.size(); ++i) {
                if (i)
                    std::cout << ",";
                using T = typename std::decay_t<decltype(values)>::value_type;
                if constexpr (std::is_same_v<T, std::string>)
                    std::cout << std::quoted(values[i]);
                else if constexpr (std::is_same_v<T, double>) {
                    if (std::isfinite(values[i]))
                        std::cout << values[i];
                    else
                        std::cout << "null";
                } else
                    std::cout << values[i];
            }
            std::cout << "]";
        };
        emit_array("itm_counts", d.itm_counts);
        emit_array("regression_counts", d.regression_counts);
        emit_array("condition_numbers", d.condition_numbers);
        emit_array("fit_used", d.fit_used);
        emit_array("fit_status", d.fit_status);
        emit_array("exercise_counts", d.exercise_counts);
        std::cout << "}\n";
    } else {
        std::cout << res.price << " (se=" << res.std_error;
        if (!d.itm_counts.empty()) {
            std::cout << ", max_itm=" << *std::max_element(d.itm_counts.begin(), d.itm_counts.end());
            double max_cond = 0;
            for (double c : d.condition_numbers)
                if (std::isfinite(c))
                    max_cond = std::max(max_cond, c);
            if (max_cond > 0)
                std::cout << ", max_cond=" << max_cond;
        }
        std::cout << ", initial action=" << (d.exercise_now ? "exercise" : "wait")
                  << ", evaluation units=" << d.evaluation_units << ", conditional on fitted policy"
                  << ", skipped fits=" << std::count(d.fit_used.begin(), d.fit_used.end(), false) << ")\n";
    }
}

template <class T> T parse_count(std::string_view s) {
    T value{};
    const auto* end = s.data() + s.size();
    auto parsed = std::from_chars(s.data(), end, value);
    if (parsed.ec != std::errc{} || parsed.ptr != end)
        throw std::invalid_argument("Expected a whole number");
    return value;
}

bool parse_switch(std::string_view s) {
    if (s != "0" && s != "1")
        throw std::invalid_argument("Expected a 0 or 1 flag");
    return s == "1";
}

double parse_finite(const char* s, bool allow_subnormal = false) {
    char* end = nullptr;
    errno = 0;
    const double value = std::strtod(s, &end);
    // strtod may set ERANGE on a representable subnormal. In particular, bs
    // can emit such a premium. Never turn an underflowed input silently into zero.
    if (end == s || *end || !std::isfinite(value) ||
        (errno == ERANGE && !(allow_subnormal && std::fpclassify(value) == FP_SUBNORMAL)))
        throw std::invalid_argument("Expected a finite number");
    return value;
}

struct McFlags {
    bool json = false;
    bool show_ci = false;
    bool greeks = false;
    int threads = 0;
};

int positive_int(std::string_view s) {
    const int n = parse_count<int>(s);
    if (n < 1)
        throw std::invalid_argument("Expected a positive integer");
    return n;
}

McFlags mc_flags(quant::mc::McParams& p, int first, int argc, char** argv, bool barrier) {
    McFlags options;
    for (int idx = first; idx < argc; ++idx) {
        std::string flag = argv[idx];
        if (flag == "--json")
            options.json = true;
        else if (flag == "--ci")
            options.show_ci = true;
        else if (!barrier && flag == "--greeks")
            options.greeks = true;
        else if (barrier && flag == "--cv")
            std::cerr << "warning: barrier MC ignores --cv because the adjustment is biased "
                         "on surviving paths\n";
        else if (!barrier && flag == "--no_cv")
            p.control_variate = false;
        else if (flag.rfind("--sampler=", 0) == 0)
            p.qmc = parse_qmc_sampler(flag.substr(10));
        else if (flag.rfind("--bridge=", 0) == 0)
            p.bridge = parse_bridge_mode(flag.substr(9));
        else if (flag.rfind("--steps=", 0) == 0)
            p.num_steps = positive_int(flag.substr(8));
        else if (flag.rfind("--rng=", 0) == 0)
            p.rng = parse_rng_mode(flag.substr(6));
        else if (flag.rfind("--threads=", 0) == 0)
            options.threads = positive_int(flag.substr(10));
        else
            throw std::invalid_argument("Unknown flag " + flag);
    }
    if (p.spot <= 0 || p.strike <= 0 || p.vol < 0 || p.time < 0)
        throw std::invalid_argument(
            "Spot and strike must be positive. Volatility and time cannot be negative.");
    if (p.num_paths == 0 || (p.num_paths == 1 && (options.greeks || p.qmc == quant::mc::McParams::Qmc::None)))
        throw std::invalid_argument("Use at least two paths or pairs for Monte Carlo with an error estimate");
    if (p.qmc != quant::mc::McParams::Qmc::None &&
        p.num_steps > static_cast<int>(quant::qmc::SobolSequence::kMaxSupportedDimension) / (barrier ? 2 : 1))
        throw std::invalid_argument("Sobol supports up to 64 dimensions. Each barrier step uses two.");
    if (options.greeks && (p.time == 0 || p.vol == 0))
        throw std::invalid_argument("Monte Carlo Greeks require positive volatility and time");
    apply_thread_override(options.threads);
    return options;
}

int black_scholes_cli(int argc, char** argv, bool invert) {
    const bool json = std::string_view(argv[argc - 1]) == "--json";
    if (argc != (json ? 10 : 9))
        throw std::invalid_argument(invert ? "iv <call|put> <S> <K> <r> <q> <T> <price> [--json]"
                                           : "bs <S> <K> <r> <q> <sigma> <T> <call|put> [--json]");
    const bool call = parse_option(argv[invert ? 2 : 8]) == quant::OptionType::Call;
    const int start = invert ? 3 : 2;
    const auto number = [argv](int i) { return parse_finite(argv[i], true); };
    const double spot = number(start);
    const double strike = number(start + 1);
    const double rate = number(start + 2);
    const double yield = number(start + 3);
    const double time = number(7);
    if (spot <= 0 || strike <= 0)
        throw std::invalid_argument("Spot and strike must be positive");

    // The printed quote is often the next command's input. Preserve its time value.
    std::cout << std::setprecision(std::numeric_limits<double>::max_digits10);
    if (invert) {
        if (time <= 0)
            throw std::invalid_argument("Volatility requires positive time to expiry");
        const double price = number(8);
        const auto solve = call ? quant::bs::implied_vol_call : quant::bs::implied_vol_put;
        const double iv = solve(spot, strike, rate, yield, time, price);
        if (!std::isfinite(iv))
            throw std::domain_error("No finite implied volatility for this price and contract");
        if (json)
            std::cout << "{\"iv\":" << iv << "}\n";
        else
            std::cout << iv << '\n';
    } else {
        const double sigma = number(6);
        if (sigma < 0 || time < 0)
            throw std::invalid_argument("Volatility and time cannot be negative");
        const double price = call ? quant::bs::call_price(spot, strike, rate, yield, sigma, time)
                                  : quant::bs::put_price(spot, strike, rate, yield, sigma, time);
        if (!std::isfinite(price) || price < 0)
            throw std::domain_error("Price outside numerical range");
        print_scalar(price, json);
    }
    return 0;
}

int american_cli(int argc, char** argv) {
    const bool json = std::string_view(argv[argc - 1]) == "--json";
    if (json)
        --argc;
    if (argc < 11)
        throw std::invalid_argument(
            "american <binomial|psor|lsmc> <call|put> <S> <K> <r> <q> <sigma> <T> ... [--json]");
    const std::string_view method = argv[2];
    const quant::american::Params base{parse_finite(argv[4]), parse_finite(argv[5]), parse_finite(argv[6]),
                                       parse_finite(argv[7]), parse_finite(argv[8]), parse_finite(argv[9]),
                                       parse_option(argv[3])};
    std::cout << std::setprecision(std::numeric_limits<double>::max_digits10);
    if (method == "binomial") {
        if (argc != 11)
            throw std::invalid_argument("Expected <steps> [--json]");
        print_scalar(quant::american::price_binomial_crr(base, parse_count<int>(argv[10])), json);
    } else if (method == "psor") {
        if (argc < 13 || argc > 19)
            throw std::invalid_argument("Expected <M> <N> <SmaxMult> [logspace] [neumann] [stretch] [omega] "
                                        "[max_iter] [tol] [--json]");
        using Boundary = quant::pde::PdeParams::UpperBoundary;
        quant::american::PsorParams p{
            .base = base,
            .grid = {parse_count<int>(argv[10]), parse_count<int>(argv[11]), parse_finite(argv[12])},
            .log_space = argc <= 13 || parse_switch(argv[13]),
            .upper_boundary =
                (argc <= 14 || parse_switch(argv[14])) ? Boundary::Neumann : Boundary::Dirichlet,
            .stretch = argc > 15 ? parse_finite(argv[15]) : 2.0,
            .omega = argc > 16 ? parse_finite(argv[16]) : 1.5,
            .max_iterations = argc > 17 ? parse_count<int>(argv[17]) : 8000,
            .tolerance = argc > 18 ? parse_finite(argv[18]) : 1e-8};
        const auto result = quant::american::price_psor(p);
        print_psor(result, json);
        if (!result.converged) {
            std::cerr << "PSOR failed to converge on " << result.unconverged_steps << " time step(s)\n";
            return 1;
        }
    } else if (method == "lsmc") {
        if (argc < 13 || argc > 14)
            throw std::invalid_argument("Expected <paths> <steps> <seed> [antithetic:0|1] [--json]");
        quant::american::LsmcParams p{.base = base,
                                      .num_paths = parse_count<std::uint64_t>(argv[10]),
                                      .seed = parse_count<std::uint64_t>(argv[12]),
                                      .num_steps = parse_count<int>(argv[11]),
                                      .antithetic = argc == 14 && parse_switch(argv[13])};
        print_lsmc(quant::american::price_lsmc(p), json);
    } else {
        throw std::invalid_argument("Unknown American method");
    }
    return 0;
}

int asian_cli(int argc, char** argv) {
    if (argc < 13)
        throw std::invalid_argument(
            "asian <arith|geom> <fixed|float> <S> <K> <r> <q> <sigma> <T> <paths> <steps> "
            "<seed> [--no_cv] [--json]");
    const std::string_view avg = argv[2], pay = argv[3];
    if (avg != "arith" && avg != "geom")
        throw std::invalid_argument("Expected arith or geom");
    if (pay != "fixed" && pay != "float")
        throw std::invalid_argument("Expected fixed or float");

    quant::asian::McParams p{
        .spot = parse_finite(argv[4]),
        .strike = parse_finite(argv[5]),
        .rate = parse_finite(argv[6]),
        .dividend = parse_finite(argv[7]),
        .vol = parse_finite(argv[8]),
        .time = parse_finite(argv[9]),
        .num_paths = parse_count<std::uint64_t>(argv[10]),
        .seed = parse_count<std::uint64_t>(argv[12]),
        .num_steps = parse_count<int>(argv[11]),
        .payoff = pay == "fixed" ? quant::asian::Payoff::FixedStrike : quant::asian::Payoff::FloatingStrike,
        .avg = avg == "arith" ? quant::asian::Average::Arithmetic : quant::asian::Average::Geometric};
    bool json = false;
    for (int idx = 13; idx < argc; ++idx) {
        const std::string_view flag = argv[idx];
        if (flag == "--no_cv")
            p.use_geometric_cv = false;
        else if (flag == "--json")
            json = true;
        else
            throw std::invalid_argument("Unknown flag " + std::string(flag));
    }
    const auto res = quant::asian::price_mc(p);
    if (!std::isfinite(res.std_error))
        throw std::invalid_argument("Use at least two samples to report an Asian standard error");
    if (json) {
        std::cout << std::setprecision(std::numeric_limits<double>::max_digits10)
                  << "{\"price\":" << res.value << ",\"std_error\":" << res.std_error
                  << ",\"ci_low\":" << res.ci_low << ",\"ci_high\":" << res.ci_high << "}\n";
    } else {
        std::cout << res.value << " (se=" << res.std_error << ", 95% CI=[" << res.ci_low << ", "
                  << res.ci_high << "])\n";
    }
    return 0;
}

bool starts_with_dash(const char* arg) { return arg != nullptr && arg[0] == '-'; }

} // namespace

int main(int argc, char** argv) {
    if (argc <= 1) {
        std::cout << "quant-pricer-cpp " << quant::version_string() << "\n";
        std::cout << "Usage: quant_cli <engine> [params]\n";
        std::cout << "Engines: bs, iv, mc, barrier, pde, american, digital, asian, lookback, heston, risk\n";
        return 0;
    }
    std::string engine = argv[1];
    if (engine == "bs" || engine == "iv") {
        try {
            return black_scholes_cli(argc, argv, engine == "iv");
        } catch (const std::exception& e) {
            std::cerr << engine << ": " << e.what() << '\n';
            return 1;
        }
    } else if (engine == "mc") {
        if (argc < 12) {
            std::cerr << "mc <S> <K> <r> <q> <sigma> <T> <paths> <seed> <antithetic:0|1> <qmc_mode> "
                         "[bridge_mode] [num_steps]"
                         " [--sampler=] [--bridge=] [--steps=] [--rng=counter|pcg64] [--threads=] [--no_cv] "
                         "[--greeks] [--ci] [--json]\n";
            return 1;
        }
        try {
            quant::mc::McParams p{};
            p.spot = parse_finite(argv[2]);
            p.strike = parse_finite(argv[3]);
            p.rate = parse_finite(argv[4]);
            p.dividend = parse_finite(argv[5]);
            p.vol = parse_finite(argv[6]);
            p.time = parse_finite(argv[7]);
            p.num_paths = parse_count<std::uint64_t>(argv[8]);
            p.seed = parse_count<std::uint64_t>(argv[9]);
            p.antithetic = parse_switch(argv[10]);
            p.control_variate = true;
            p.qmc = parse_qmc_sampler(argv[11]);
            int next = 12;
            if (argc > next && !starts_with_dash(argv[next]))
                p.bridge = parse_bridge_mode(argv[next++]);
            if (argc > next && !starts_with_dash(argv[next]))
                p.num_steps = positive_int(argv[next++]);
            const auto opts = mc_flags(p, next, argc, argv, false);
            const bool show_ci = opts.show_ci;
            int actual_threads = 0, greeks_threads = 0;
            const auto res = quant::mc::detail::price_european_call(p, actual_threads);
            check_mc_stat(res.estimate, p.qmc != quant::mc::McParams::Qmc::None);
            std::optional<quant::mc::GreeksResult> greeks;
            if (opts.greeks) {
                greeks = quant::mc::detail::greeks_european_call(p, greeks_threads);
                for (const auto& value :
                     {greeks->delta, greeks->vega, greeks->gamma_lrm, greeks->gamma_mixed, greeks->theta})
                    check_mc_stat(value);
            }
            if (opts.json) {
                begin_mc_json(res, p, actual_threads);
                if (greeks) {
                    auto emit_stat = [&](const char* name, const quant::mc::McStatistic& stat) {
                        std::cout << "\"" << name << "\":{"
                                  << "\"value\":" << stat.value << ",\"std_error\":" << stat.std_error
                                  << ",\"ci_low\":" << stat.ci_low << ",\"ci_high\":" << stat.ci_high << "}";
                    };
                    std::cout << R"(,"greeks_sampler":"prng","greeks_rng":")" << rng_name(p.rng)
                              << R"(","greeks_actual_threads":)" << greeks_threads << R"(,"greeks":{)";
                    emit_stat("delta", greeks->delta);
                    std::cout << ",";
                    emit_stat("vega", greeks->vega);
                    std::cout << ",";
                    emit_stat("gamma_lrm", greeks->gamma_lrm);
                    std::cout << ",";
                    // Keep the historical JSON key for readers of earlier releases.
                    emit_stat("gamma_pathwise", greeks->gamma_mixed);
                    std::cout << ",";
                    emit_stat("theta", greeks->theta);
                    std::cout << "}";
                }
                std::cout << "}\n";
            } else {
                print_mc_result(res, show_ci);
                if (greeks) {
                    auto print_stat = [&](const std::string& label, const quant::mc::McStatistic& stat) {
                        std::cout << label << ": " << stat.value;
                        if (show_ci) {
                            std::cout << " +/- " << stat.std_error << " (95% CI=[" << stat.ci_low << ", "
                                      << stat.ci_high << "])";
                        } else {
                            std::cout << " (se=" << stat.std_error << ")";
                        }
                        std::cout << "\n";
                    };
                    std::cout << "Greeks (pseudorandom draws):\n";
                    print_stat("  Delta", greeks->delta);
                    print_stat("  Vega", greeks->vega);
                    print_stat("  Gamma (LR)", greeks->gamma_lrm);
                    print_stat("  Gamma (mixed)", greeks->gamma_mixed);
                    print_stat("  Theta", greeks->theta);
                }
            }
            return 0;
        } catch (const std::exception& ex) {
            std::cerr << ex.what() << "\n";
            return 1;
        }
    } else if (engine == "barrier") {
        if (argc < 4) {
            std::cerr << "barrier <bs|mc|pde> ...\n";
            return 1;
        }
        std::string method = argv[2];
        auto parse_barrier_dir = [&](const std::string& s) -> bool {
            std::string v = to_lower(s);
            if (v == "up")
                return true;
            if (v == "down")
                return false;
            throw std::runtime_error("Unknown barrier direction: " + s);
        };
        auto parse_barrier_style = [&](const std::string& s) -> bool {
            std::string v = to_lower(s);
            if (v == "out")
                return true;
            if (v == "in")
                return false;
            throw std::runtime_error("Unknown barrier style: " + s);
        };
        auto build_spec = [&](bool up, bool out, double B, double rebate) {
            quant::BarrierSpec spec{};
            if (up && out)
                spec.type = quant::BarrierType::UpOut;
            else if (up && !out)
                spec.type = quant::BarrierType::UpIn;
            else if (!up && out)
                spec.type = quant::BarrierType::DownOut;
            else
                spec.type = quant::BarrierType::DownIn;
            spec.B = B;
            spec.rebate = rebate;
            return spec;
        };

        if (method == "bs") {
            if (argc < 14) {
                std::cerr
                    << "barrier bs <call|put> <up|down> <in|out> <S> <K> <B> <rebate> <r> <q> <sigma> <T>\n";
                return 1;
            }
            try {
                quant::OptionType opt = parse_option(argv[3]);
                bool up = parse_barrier_dir(argv[4]);
                bool out = parse_barrier_style(argv[5]);
                double S = std::atof(argv[6]);
                double K = std::atof(argv[7]);
                double B = std::atof(argv[8]);
                double rebate = std::atof(argv[9]);
                double r = std::atof(argv[10]);
                double q = std::atof(argv[11]);
                double sigma = std::atof(argv[12]);
                double T = std::atof(argv[13]);
                quant::BarrierSpec spec = build_spec(up, out, B, rebate);
                double value = quant::bs::reiner_rubinstein_price(opt, spec, S, K, r, q, sigma, T);
                std::cout << value << "\n";
            } catch (const std::exception& ex) {
                std::cerr << ex.what() << "\n";
                return 1;
            }
            return 0;
        }
        if (method == "mc") {
            if (argc < 20) {
                std::cerr << "barrier mc <call|put> <up|down> <in|out> <S> <K> <B> <rebate> <r> <q> <sigma> "
                             "<T> <paths> <seed> <antithetic:0|1> <qmc_mode> <bridge_mode> <num_steps>\n";
                return 1;
            }
            try {
                quant::OptionType opt = parse_option(argv[3]);
                bool up = parse_barrier_dir(argv[4]);
                bool out = parse_barrier_style(argv[5]);
                double S = parse_finite(argv[6]);
                double K = parse_finite(argv[7]);
                double B = parse_finite(argv[8]);
                double rebate = parse_finite(argv[9]);
                double r = parse_finite(argv[10]);
                double q = parse_finite(argv[11]);
                double sigma = parse_finite(argv[12]);
                double T = parse_finite(argv[13]);
                std::uint64_t paths = parse_count<std::uint64_t>(argv[14]);
                std::uint64_t seed = parse_count<std::uint64_t>(argv[15]);
                bool antithetic = parse_switch(argv[16]);
                std::string qmc_mode = argv[17];
                std::string bridge_mode = argv[18];
                int num_steps = positive_int(argv[19]);

                quant::BarrierSpec spec = build_spec(up, out, B, rebate);
                quant::mc::McParams p{};
                p.spot = S;
                p.strike = K;
                p.rate = r;
                p.dividend = q;
                p.vol = sigma;
                p.time = T;
                p.num_paths = paths;
                p.seed = seed;
                p.antithetic = antithetic;
                p.control_variate = false;
                p.qmc = parse_qmc_sampler(qmc_mode);
                p.bridge = parse_bridge_mode(bridge_mode);
                p.num_steps = num_steps;

                const auto opts = mc_flags(p, 20, argc, argv, true);
                int actual_threads = 0;
                const auto res = quant::mc::detail::price_barrier_option(p, K, opt, spec, actual_threads);
                check_mc_stat(res.estimate, p.qmc != quant::mc::McParams::Qmc::None);
                if (opts.json) {
                    begin_mc_json(res, p, actual_threads);
                    std::cout << "}\n";
                } else {
                    print_mc_result(res, opts.show_ci);
                }
            } catch (const std::exception& ex) {
                std::cerr << ex.what() << "\n";
                return 1;
            }
            return 0;
        }
        if (method == "pde") {
            if (argc < 17) {
                std::cerr << "barrier pde <call|put> <up|down> <in|out> <S> <K> <B> <rebate> <r> <q> <sigma> "
                             "<T> <space_nodes> <time_steps> <smax_mult> [--json]\n";
                return 1;
            }
            try {
                quant::OptionType opt = parse_option(argv[3]);
                bool up = parse_barrier_dir(argv[4]);
                bool out = parse_barrier_style(argv[5]);
                double S = std::atof(argv[6]);
                double K = std::atof(argv[7]);
                double B = std::atof(argv[8]);
                double rebate = std::atof(argv[9]);
                double r = std::atof(argv[10]);
                double q = std::atof(argv[11]);
                double sigma = std::atof(argv[12]);
                double T = std::atof(argv[13]);
                int space_nodes = std::max(3, std::atoi(argv[14]));
                int time_steps = std::max(1, std::atoi(argv[15]));
                double smax_mult = std::atof(argv[16]);

                quant::BarrierSpec spec = build_spec(up, out, B, rebate);
                quant::pde::BarrierPdeParams p{};
                p.spot = S;
                p.strike = K;
                p.rate = r;
                p.dividend = q;
                p.vol = sigma;
                p.time = T;
                p.barrier = spec;
                p.grid = quant::pde::GridSpec{space_nodes, time_steps, smax_mult};
                bool json = false;
                for (int idx = 17; idx < argc; ++idx) {
                    std::string flag = argv[idx];
                    if (flag == "--json")
                        json = true;
                    else {
                        std::cerr << "Unknown flag " << flag << "\n";
                        return 1;
                    }
                }
                if (json) {
                    auto gres = quant::pde::price_barrier_crank_nicolson_greeks(p, opt);
                    std::cout << "{\"price\":" << gres.price << ",\"delta\":" << gres.delta
                              << ",\"gamma\":" << gres.gamma << "}\n";
                } else {
                    double value = quant::pde::price_barrier_crank_nicolson(p, opt);
                    std::cout << value << "\n";
                }
            } catch (const std::exception& ex) {
                std::cerr << ex.what() << "\n";
                return 1;
            }
            return 0;
        }
        std::cerr << "Unknown barrier method: " << method << "\n";
        return 1;
    } else if (engine == "american") {
        try {
            return american_cli(argc, argv);
        } catch (const std::exception& ex) {
            std::cerr << ex.what() << "\n";
            return 1;
        }
    } else if (engine == "pde") {
        if (argc < 12) {
            std::cerr << "pde <S> <K> <r> <q> <sigma> <T> <call|put> <M> <N> <SmaxMult> [logspace:0|1] "
                         "[neumann:0|1] [stretch] [theta:0|1] [rannacher:0|1] [--json]\n";
            return 1;
        }
        quant::pde::PdeParams pp{};
        pp.spot = std::atof(argv[2]);
        pp.strike = std::atof(argv[3]);
        pp.rate = std::atof(argv[4]);
        pp.dividend = std::atof(argv[5]);
        pp.vol = std::atof(argv[6]);
        pp.time = std::atof(argv[7]);
        std::string type = argv[8];
        pp.type = (type == "call") ? quant::OptionType::Call : quant::OptionType::Put;
        int M = std::atoi(argv[9]);
        int N = std::atoi(argv[10]);
        double smax = std::atof(argv[11]);
        pp.grid = quant::pde::GridSpec{M, N, smax};
        int idx = 12;
        if (argc > idx && !starts_with_dash(argv[idx])) {
            pp.log_space = std::atoi(argv[idx]) != 0;
            ++idx;
        }
        if (argc > idx && !starts_with_dash(argv[idx])) {
            pp.upper_boundary = (std::atoi(argv[idx]) != 0) ? quant::pde::PdeParams::UpperBoundary::Neumann
                                                            : quant::pde::PdeParams::UpperBoundary::Dirichlet;
            ++idx;
        }
        if (argc > idx && !starts_with_dash(argv[idx])) {
            pp.grid.stretch = std::max(0.0, std::atof(argv[idx]));
            ++idx;
        }
        if (argc > idx && !starts_with_dash(argv[idx])) {
            pp.compute_theta = std::atoi(argv[idx]) != 0;
            ++idx;
        } else {
            pp.compute_theta = true;
        }
        if (argc > idx && !starts_with_dash(argv[idx])) {
            pp.use_rannacher = std::atoi(argv[idx]) != 0;
            ++idx;
        }

        bool json = false;
        for (int flag_idx = idx; flag_idx < argc; ++flag_idx) {
            std::string flag = argv[flag_idx];
            if (flag == "--json")
                json = true;
            else {
                std::cerr << "Unknown flag " << flag << "\n";
                return 1;
            }
        }

        quant::pde::PdeResult res = quant::pde::price_crank_nicolson(pp);
        if (json) {
            std::cout << "{\"price\":" << res.price << ",\"delta\":" << res.delta
                      << ",\"gamma\":" << res.gamma;
            if (res.theta.has_value()) {
                std::cout << ",\"theta\":" << *res.theta;
            } else {
                std::cout << ",\"theta\":null";
            }
            std::cout << "}\n";
        } else {
            std::cout << res.price << " (delta=" << res.delta << ", gamma=" << res.gamma;
            if (res.theta.has_value()) {
                std::cout << ", theta=" << *res.theta;
            }
            std::cout << ")\n";
        }
        return 0;
    } else if (engine == "digital") {
        if (argc < 10) {
            std::cerr << "digital <cash|asset> <call|put> <S> <K> <r> <q> <sigma> <T> [--json]\n";
            return 1;
        }
        std::string kind = argv[2];
        std::string type = argv[3];
        quant::digital::Params p{.spot = std::atof(argv[4]),
                                 .strike = std::atof(argv[5]),
                                 .rate = std::atof(argv[6]),
                                 .dividend = std::atof(argv[7]),
                                 .vol = std::atof(argv[8]),
                                 .time = std::atof(argv[9]),
                                 .call = (type == "call")};
        bool json = false;
        for (int idx = 10; idx < argc; ++idx) {
            std::string flag = argv[idx];
            if (flag == "--json")
                json = true;
            else {
                std::cerr << "Unknown flag " << flag << "\n";
                return 1;
            }
        }
        quant::digital::Type t =
            (kind == "cash") ? quant::digital::Type::CashOrNothing : quant::digital::Type::AssetOrNothing;
        double price = quant::digital::price_bs(p, t);
        print_scalar(price, json);
        return 0;
    } else if (engine == "asian") {
        try {
            return asian_cli(argc, argv);
        } catch (const std::exception& ex) {
            std::cerr << ex.what() << "\n";
            return 1;
        }
    } else if (engine == "lookback") {
        try {
            if (argc < 13)
                throw std::invalid_argument(
                    "lookback <fixed|float> <call|put> <S> <K> <r> <q> <sigma> <T> <paths> <steps> "
                    "<seed> [--no_anti] [--json]");
            const std::string_view kind = argv[2];
            if (kind != "fixed" && kind != "float")
                throw std::invalid_argument("Expected fixed or float");
            quant::lookback::McParams p{.spot = parse_finite(argv[4]),
                                        .strike = parse_finite(argv[5]),
                                        .rate = parse_finite(argv[6]),
                                        .dividend = parse_finite(argv[7]),
                                        .vol = parse_finite(argv[8]),
                                        .time = parse_finite(argv[9]),
                                        .num_paths = parse_count<std::uint64_t>(argv[10]),
                                        .seed = parse_count<std::uint64_t>(argv[12]),
                                        .num_steps = parse_count<int>(argv[11]),
                                        .opt = parse_option(argv[3]),
                                        .type = kind == "fixed" ? quant::lookback::Type::FixedStrike
                                                                : quant::lookback::Type::FloatingStrike};
            bool json = false;
            for (int idx = 13; idx < argc; ++idx) {
                const std::string_view flag = argv[idx];
                if (flag == "--no_anti")
                    p.antithetic = false;
                else if (flag == "--json")
                    json = true;
                else
                    throw std::invalid_argument("Unknown flag " + std::string(flag));
            }
            if (p.num_paths == 1 && p.spot > 0 && p.time > 0 && p.vol > 0)
                throw std::invalid_argument("Use at least two samples to report a lookback standard error");
            const auto res = quant::lookback::price_mc(p);
            if (json) {
                std::cout << std::setprecision(std::numeric_limits<double>::max_digits10)
                          << "{\"price\":" << res.value << ",\"std_error\":" << res.std_error
                          << ",\"ci_low\":" << res.ci_low << ",\"ci_high\":" << res.ci_high << "}\n";
            } else {
                std::cout << res.value << " (se=" << res.std_error << ", 95% CI=[" << res.ci_low << ", "
                          << res.ci_high << "])\n";
            }
            return 0;
        } catch (const std::exception& ex) {
            std::cerr << ex.what() << "\n";
            return 1;
        }
    } else if (engine == "heston") {
        if (argc < 15) {
            std::cerr << "heston <kappa> <theta> <sigma_v> <rho> <v0> <S> <K> <r> <q> <T> <paths> <steps> "
                         "<seed> [--json] [--mc [--heston-qe|--heston-euler|--heston-full-truncation] "
                         "[--no-anti] [--rng=counter|pcg64] [--ci]]\n";
            return 1;
        }
        try {
            quant::heston::Params h{parse_finite(argv[2]), parse_finite(argv[3]), parse_finite(argv[4]),
                                    parse_finite(argv[5]), parse_finite(argv[6])};
            quant::heston::MarketParams mkt{parse_finite(argv[7]), parse_finite(argv[8]),
                                            parse_finite(argv[9]), parse_finite(argv[10]),
                                            parse_finite(argv[11])};
            const auto paths = parse_count<std::uint64_t>(argv[12]);
            const int steps = positive_int(argv[13]);
            const auto seed = parse_count<std::uint64_t>(argv[14]);
            quant::heston::McParams mc_params{mkt, h, paths, seed, steps, true};
            bool show_ci = false;
            bool use_mc = false;
            bool json = false;
            std::string simulation_flag;
            for (int idx = 15; idx < argc; ++idx) {
                std::string flag = argv[idx];
                if (flag != "--mc" && flag != "--json")
                    simulation_flag = flag;
                if (flag == "--mc") {
                    use_mc = true;
                } else if (flag == "--json") {
                    json = true;
                } else if (flag == "--ci") {
                    show_ci = true;
                } else if (flag == "--no-anti") {
                    mc_params.antithetic = false;
                } else if (flag == "--heston-qe") {
                    mc_params.scheme = quant::heston::McParams::Scheme::QE;
                } else if (flag == "--heston-euler") {
                    mc_params.scheme = quant::heston::McParams::Scheme::Euler;
                } else if (flag == "--heston-full-truncation") {
                    mc_params.scheme = quant::heston::McParams::Scheme::FullTruncation;
                } else if (flag.rfind("--rng=", 0) == 0) {
                    mc_params.rng = parse_rng_mode(flag.substr(6));
                } else {
                    std::cerr << "Unknown flag " << flag << "\n";
                    return 1;
                }
            }
            std::cout << std::setprecision(std::numeric_limits<double>::max_digits10);
            if (!use_mc) {
                if (!simulation_flag.empty())
                    throw std::invalid_argument(simulation_flag + " requires --mc for Heston simulation");
                print_scalar(quant::heston::call_analytic(mkt, h), json);
                return 0;
            }
            using Scheme = quant::heston::McParams::Scheme;
            const bool truncated = mc_params.scheme == Scheme::FullTruncation;
            const bool qe = mc_params.scheme == Scheme::QE;
            const auto res = quant::heston::call_qe_mc(mc_params);
            const double analytic = quant::heston::call_analytic(mkt, h);
            const double err = std::abs(res.price - analytic);
            const double tolerance = std::max(1e-3, 5.0 * res.std_error);
            if (err > tolerance) {
                std::cerr << "warning: simulation and quadrature differ by " << err
                          << ". Check the time grid and the accuracy of the integral.\n";
            }
            if (res.std_error == 0 && mkt.time > 0 && h.sigma > 0 &&
                (h.v0 > 0 || (h.kappa > 0 && h.theta > 0)))
                std::cerr << "warning: the sample shows no variation. Rare payoffs may be missing.\n";
            const double half_width = quant::math::kZ95 * res.std_error;
            const double ci_low = res.price - half_width;
            const double ci_high = res.price + half_width;
            if (!std::isfinite(err) || !std::isfinite(ci_low) || !std::isfinite(ci_high))
                throw std::overflow_error("Nonfinite Heston comparison or sampling interval");
            if (json) {
                std::cout << "{\"price\":" << res.price << ",\"std_error\":" << res.std_error
                          << ",\"ci_low\":" << ci_low << ",\"ci_high\":" << ci_high
                          << ",\"analytic\":" << analytic << ",\"abs_error\":" << err << ",\"rng\":\""
                          << rng_name(mc_params.rng) << "\""
                          << ",\"scheme\":\""
                          << (qe          ? "qe"
                              : truncated ? "full-truncation"
                                          : "euler")
                          << "\""
                          << "}\n";
            } else {
                std::cout << res.price;
                if (show_ci) {
                    std::cout << " (se=" << res.std_error << ", approximate 95% sampling interval=[" << ci_low
                              << ", " << ci_high << "])";
                } else {
                    std::cout << " (se=" << res.std_error << ")";
                }
                std::cout << " (analytic=" << analytic << ", |err|=" << err
                          << ", rng=" << rng_name(mc_params.rng) << ", scheme="
                          << (qe          ? "QE-M"
                              : truncated ? "full-truncation Euler"
                                          : "clipped Euler")
                          << ")\n";
            }
            return 0;
        } catch (const std::exception& ex) {
            std::cerr << ex.what() << "\n";
            return 1;
        }
    } else if (engine == "risk") {
        if ((argc != 11 && argc != 12) || std::string_view(argv[2]) != "gbm" ||
            (argc == 12 && std::string_view(argv[11]) != "--json")) {
            std::cerr << "risk gbm <S> <mu> <sigma> <T_years> <position> <sims> <seed> <alpha> [--json]\n";
            return 1;
        }
        try {
            const auto res = quant::risk::var_cvar_gbm(
                parse_finite(argv[3]), parse_finite(argv[4]), parse_finite(argv[5]), parse_finite(argv[6]),
                parse_finite(argv[7]), parse_count<unsigned long>(argv[8]),
                parse_count<unsigned long>(argv[9]), parse_finite(argv[10]));
            std::cout << std::setprecision(std::numeric_limits<double>::max_digits10);
            if (argc == 12)
                std::cout << "{\"var\":" << res.var << ",\"cvar\":" << res.cvar << "}\n";
            else
                std::cout << "VaR=" << res.var << ", CVaR=" << res.cvar << "\n";
            return 0;
        } catch (const std::exception& ex) {
            std::cerr << ex.what() << '\n';
            return 1;
        }
    }
    std::cerr << "Unknown engine: " << engine << "\n";
    return 1;
}
