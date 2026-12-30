/// Sobol points with Joe–Kuo direction numbers and an optional digital shift.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace quant::qmc {

/// Generate indexed Sobol points in up to 64 dimensions, with an optional digital shift.
class SobolSequence {
  public:
    static constexpr std::size_t kMaxSupportedDimension = 64;
    static constexpr std::size_t kMaxBits = 64;

    static constexpr std::uint64_t kDefaultShiftSeed = 0x9E3779B97F4A7C15ULL;
    /// An unshifted generator starts in the first open cell. For inverse-normal paths,
    /// apply a fixed or seed-selected shift to avoid a common extreme in every dimension.
    SobolSequence(std::size_t dimension, bool scrambled = false, std::uint64_t seed = 0);

    std::size_t dimension() const { return dimension_; }

    /// Index in binary order. For Gray order use index = n ^ (n >> 1).
    /// Each output is the midpoint of a 52-bit cell in the open unit interval.
    void generate(std::uint64_t index, double* out) const;
    std::vector<double> generate(std::uint64_t index) const;

  private:
    struct DirectionRow {
        std::array<std::uint64_t, kMaxBits> values{};
    };

    std::size_t dimension_;
    std::vector<DirectionRow> directions_;
    std::vector<std::uint64_t> scramble_; // digital shift per dimension
};

} // namespace quant::qmc
