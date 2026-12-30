/// Individual prices for the 64-fixing call in benchmarks/bench_mc.cpp.
#include "quant/asian.hpp"

#include <iomanip>
#include <iostream>
#include <limits>
#include <string_view>

int main(int argc, char** argv) {
    using namespace quant::asian;
    const bool repeat = argc == 2 && std::string_view(argv[1]) == "--repeat";
    if (argc > 1 && !repeat) {
        std::cerr << "Usage: asian_samples [--repeat]\n";
        return 2;
    }
    // Keep the original seeds first. The follow-up adds 32 groups of 16.
    const std::uint64_t last = repeat ? 528 : 16;
    std::cout << std::setprecision(std::numeric_limits<double>::max_digits10);
    std::cout << "seed,prng,shifted_sobol\n";
    for (std::uint64_t seed = 1; seed <= last; ++seed) {
        McParams p{100, 100, .02, 0, .20, 1, 4096, seed, 64};
        const double ordinary = price_mc(p).value;
        p.qmc = Qmc::SobolScrambled;
        std::cout << seed << ',' << ordinary << ',' << price_mc(p).value << '\n';
    }
    return std::cout.flush() ? 0 : 1;
}
