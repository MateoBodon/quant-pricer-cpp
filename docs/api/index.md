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

## A put that activates at 120

For this [knock-in put](../product/BARRIER_PUT.md), delta at 100 is
positive until the stock reaches 120. If the stock later returns to 100,
delta is negative. [Compare the two histories](https://mateobodon.github.io/quant-pricer-cpp/docs/images/barrier-put.html)
or use the Python extension to price the contract before activation.

```python
import pyquant_pricer as qp

p = qp.BarrierPdeParams()
p.spot, p.strike = 100, 105
p.rate, p.dividend = 0.02, 0
p.vol, p.time = 0.25, 1
p.barrier.type = qp.BarrierType.UpIn
p.barrier.B = 120
p.grid.num_space = 201
p.grid.num_time = 200
p.grid.s_max_mult = 4
z = qp.barrier_pde_greeks(
    p, qp.OptionType.Put
)
print(f"{z.price:.6f}")
print(f"{z.delta:+.6f}")
print(f"{z.gamma:.6f}")
```

The 201-node grid gives **1.176174**, **+0.099970** and **0.006068**
for price, delta and gamma. Use `barrier_pde_price` with the same
arguments for price alone. If the stock has hit 120 and since fallen
back below it, use the ordinary put functions for the active contract.
The solver takes the current price and assumes no earlier hit.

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

## Test a loss forecast

A 99% loss forecast should be exceeded about once in 100 days.
The euro’s loss against the dollar exceeded that threshold on
14 of 257 days in 2022 and just one of 255 days in 2023.
[Compare the years](https://mateobodon.github.io/quant-pricer-cpp/docs/images/euro-coverage.html)
or [test the breach count](../Coverage.md) against its exact
distribution.

## Check a numerical result

A small sampling error can hide a biased estimate. For a knock-out call,
one adjustment even changed the payoff into a put. The
[validation guide](../Validation.md) gives a check you can reproduce
and explains which settings to use on older builds.

For a European call, the [first Sobol point](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#sobol-sampling-and-the-first-path)
once dominated the average. Compare the estimate with the analytic
price, then change the order in which the simulation fills in the path.

An [Asian call](../Asian.md) depends on every fixing.
You can still bound its price without simulating a path. The example
uses those bounds to interpret two sets of estimates.

The [Heston comparison](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Results.html#heston-strike-check)
starts with two calls whose prices came out in the wrong order.
You can [repeat the calculation](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#heston-reference)
at other strikes and compare three ways to simulate variance.
