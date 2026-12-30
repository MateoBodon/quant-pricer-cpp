# Option pricing guide

<span id="quant-pricer-cpp"></span>

Start with a price you can check by hand, then use the same input
conventions to price a portfolio. [Install the Python extension](../../README.md)
to run the examples below. You can also build the C++ command-line
program from the same source.

<a name="when-the-price-is-right-and-the-hedge-is-wrong"></a>

## A call below the strike

A one-year European call has strike 100, spot 98, a 5% continuously
compounded interest rate and a 1% dividend yield. Set volatility to
zero. The terminal price equals the forward,
`98 × exp(0.04) ≈ 101.99946`. Discount the excess over 100 by
`exp(−0.05)` to get today's price.

```python
import pyquant_pricer as qp

# Spot, strike, rate, dividend yield, volatility, years
contract = (98, 100, 0.05, 0.01, 0, 1)
print(f"{qp.bs_call(*contract):.6f}")
print(f"{qp.bs_delta_call(*contract):.6f}")
```

The price is **1.901941** and delta is **0.990050**. If the second
line prints zero, check which build of the extension Python loaded.
The [zero-volatility calculation](../product/DETERMINISTIC_GREEKS.md)
shows where the slope changes. The [interactive chart](https://mateobodon.github.io/quant-pricer-cpp/docs/images/zero-volatility.html)
compares delta with a fresh price after a move.

## Recover volatility from a price

Use `bs_iv_call(spot, strike, rate, dividend, years, price)` with
the full call price. For a put, use `bs_iv_put` with the same
argument order. A price rounded to cents can leave a wide
[range of possible volatilities](https://mateobodon.github.io/quant-pricer-cpp/docs/images/implied-volatility.html).
The [worked example](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/product/IMPLIED_VOLATILITY.md)
inverts both endpoints for a call near expiry.

## Price a book

For a list of calls and puts, `quant::portfolio::price_risk`
returns each price and the sensitivity of the whole book. Use
`quant::portfolio::scenario_pnl` to reprice under a specific shock.
The [portfolio guide](../product/DERIVATIVES_SYSTEM_HUB.md) works through
a loss on a short put and gives the corresponding NumPy inputs.

For a contract with only a few hours left, [keep the fractional day](../product/FRACTIONAL_VEGA.md)
when calculating volatility risk. For a contract the holder can exercise
early, the [American option guide](../product/AMERICAN_EXERCISE.md)
compares a tree, a fitted exercise rule and a finite-difference grid.

## Check a numerical result

A small sampling error can hide a biased estimate. For a knock-out call,
one adjustment even changed the payoff into a put. The
[validation guide](../Validation.md) gives a check you can reproduce
and explains which settings to use on older builds.

For a European call, a [second example](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#sobol-sampling-and-the-first-path)
shows why one Sobol point can dominate an entire average. Compare
the estimate with the analytic price, then change the order in which
the simulation fills in the path.

The [Heston comparison](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Results.html#heston-strike-check)
starts with two calls whose prices came out in the wrong order.
You can [repeat the calculation](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#heston-reference)
at other strikes and compare three ways to simulate variance.
