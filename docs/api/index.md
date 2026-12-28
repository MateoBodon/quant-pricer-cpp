# quant-pricer-cpp

Exercising a put today pays **25**. Committing to hold it until expiry
is worth **24** today. Why would anyone wait?

The holder can decide again next year. In the [two-step tree](../product/AMERICAN_EXERCISE.md),
the stock either halves or doubles. Exercise after the fall and wait
after the rise. That choice raises the put's value to **34**.
The [build instructions](../../README.md) include a Python example
that checks each decision against the C++ price.

## When the price is right and the hedge is wrong

Take a one-year call at zero volatility. Spot is 98, strike is 100,
the interest rate is 5% and the dividend yield is 1%. The stock starts
below the strike but will finish above it. Raising spot to 99 adds
0.99005 to the price. The v0.4.0 library returned a delta of zero.

@image html forward-boundary.svg "The call starts to gain value at spot 96.08. Its slope at 98 is 0.99005."

[Move spot across the boundary](https://mateobodon.com/work/quant-pricer)
or [derive the corrected sensitivities](../product/DETERMINISTIC_GREEKS.md).
With positive volatility, the [time left to expiry](../product/FRACTIONAL_VEGA.md)
helps explain why two otherwise similar positions can have different vegas.

## Price a book

Use `quant::portfolio::price_risk` or Python’s `bs_portfolio_risk` for
local sensitivities. For a shock large enough to cross a strike, reprice
with `quant::portfolio::scenario_pnl` or `bs_portfolio_scenarios`.
The [portfolio guide](../product/DERIVATIVES_SYSTEM_HUB.md) gives column
order, units and signs.

## Check a numerical result

A solver can meet its tolerance and still overprice a call by 31%.
The [validation guide](../Validation.md) shows what a finer grid changes.
The [results](../Results.md) explain which archived comparisons hold.
The experimental Heston simulation has a known variance update error.
Use the analytic method as the reference.

Codex implemented and checked the exercise and sensitivity corrections
and prepared the current guides.
