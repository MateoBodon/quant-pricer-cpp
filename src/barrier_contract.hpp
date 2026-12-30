#pragma once

#include "lognormal.hpp"
#include "quant/barrier.hpp"
#include "quant/black_scholes.hpp"

#include <cmath>
#include <optional>
#include <stdexcept>

namespace quant::barrier_detail {

inline double finite_price(double price) {
    if (!std::isfinite(price))
        throw std::overflow_error("Non-finite barrier price");
    return price;
}

struct Values {
    double price;
    double delta;
    double gamma;
};

struct Contract {
    OptionType option;
    BarrierSpec barrier;
    double spot, strike, rate, dividend, vol, time;

    bool up() const { return barrier.type == BarrierType::UpOut || barrier.type == BarrierType::UpIn; }
    bool knock_in() const { return barrier.type == BarrierType::UpIn || barrier.type == BarrierType::DownIn; }

    Values vanilla() const {
        const bool call = option == OptionType::Call;
        const bs::Params p{spot, strike, rate, dividend, vol, time};
        auto delta = call ? bs::delta_call : bs::delta_put;
        return {call ? bs::call_price(p) : bs::put_price(p), delta(spot, strike, rate, dividend, vol, time),
                bs::gamma(spot, strike, rate, dividend, vol, time)};
    }

    // At a hit, use the state after activation or cancellation. With zero volatility
    // the stock follows a monotone path, so the crossing time is known exactly.
    std::optional<Values> resolved() const {
        if ((option != OptionType::Call && option != OptionType::Put) ||
            (!up() && barrier.type != BarrierType::DownOut && barrier.type != BarrierType::DownIn))
            throw std::invalid_argument("Unknown barrier or option type");
        if (!std::isfinite(spot) || !std::isfinite(strike) || !std::isfinite(barrier.B) ||
            !std::isfinite(barrier.rebate) || !std::isfinite(rate) || !std::isfinite(dividend) ||
            !std::isfinite(vol) || !std::isfinite(time) || spot <= 0 || strike <= 0 || barrier.B <= 0 ||
            barrier.rebate < 0 || vol < 0 || time < 0) {
            throw std::invalid_argument("Invalid barrier contract or market inputs");
        }
        if (up() ? spot >= barrier.B : spot <= barrier.B)
            return knock_in() ? vanilla() : Values{barrier.rebate, 0., 0.};
        if (vol > 0 && time > 0)
            return std::nullopt;

        const double carry = rate - dividend;
        const double terminal = spot * std::exp(carry * time);
        if (up() ? terminal < barrier.B : terminal > barrier.B)
            return knock_in() ? Values{barrier.rebate * std::exp(-rate * time), 0., 0.} : vanilla();
        if (knock_in())
            return vanilla();
        if (barrier.rebate == 0)
            return Values{0., 0., 0.};
        // Value on the crossing branch is R (S / B)^(r / (r - q)).
        const double tau = lognormal::log_ratio(barrier.B, spot) / carry;
        const double value = barrier.rebate * std::exp(-rate * tau);
        const double delta = value * (rate / carry) / spot;
        return Values{value, delta, delta * (rate / carry - 1.) / spot};
    }
};

} // namespace quant::barrier_detail
