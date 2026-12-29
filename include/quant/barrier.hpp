/// @file
/// Contract terms for European and barrier options.
#pragma once

/// Option contracts, pricing engines and numerical methods.
namespace quant {

/// A call gives the holder the right to buy. A put gives the right to sell.
enum class OptionType { Call, Put };

/// An up barrier triggers at or above the level. A down barrier triggers at or below it.
/// A hit activates an in option and cancels an out option.
enum class BarrierType { UpOut, DownOut, UpIn, DownIn };

/// Barrier direction, activation or cancellation on a hit, level and cash rebate.
struct BarrierSpec {
    BarrierType type;
    double B;
    double rebate{0.0};
};

} // namespace quant
