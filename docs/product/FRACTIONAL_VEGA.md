# How much volatility risk remains before expiry?

Vega measures the change in value per unit change in annualized
volatility. One percentage point means a change of 0.01. For the first
order change in position value, multiply the reported vega by 0.01.
The [portfolio API](DERIVATIVES_SYSTEM_HUB.md) already includes the
quantity and its sign.

## Why the fraction of a day matters

Let `S` be spot, `K` strike, `r` the continuously compounded rate,
`q` the continuous dividend yield, `σ` volatility, `T` years to expiry
and `n` signed quantity. For positive volatility and time, a European
call and put with these inputs have the same Black–Scholes vega.

```text
d₁   = (log(S / K) + (r − q + σ² / 2) T) / (σ √T)
vega = n S exp(−qT) exp(−d₁² / 2) √(T / (2π))
```

At the forward strike, `K = S exp((r − q)T)`, the first term in the
numerator cancels the carry. This leaves `d₁ = σ √T / 2`. After dividing
by discounted spot and quantity, the remaining factor is

```text
vega / (n S exp(−qT)) = exp(−σ²T / 8) √(T / (2π))
```

For a nonzero position near expiry this scales with the square root
of time. A few hours can be a large fraction of the remaining life.
Away from the forward strike, changing time also changes how far the
option lies from that strike in units of volatility.

## Check the derivative

After [building the extension](../../README.md), run

```bash
python -IB tests/test_fractional_vega.py -v
```

The [test](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/tests/test_fractional_vega.py)
compares reported vega with the formula above and with the centered
slope of the signed position value `V`.

```text
slope = (V(σ + h) − V(σ − h)) / (2h)     h = 0.00001
```

The formula check uses absolute and relative tolerances of `1e-10`.
The slope check uses `2e-6` for each. The allowed error is the absolute
tolerance plus the relative tolerance times the absolute reference.

The test measures time in years of 365 days. It keeps eighths of a day
in the input and covers both long and short positions. A separate
negative control rounds time for vega alone. That change exists only
in the test. Whole-day maturities cannot detect it.

A common time error in both price and vega could still pass a slope
check. A [separate QuantLib calculation](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/agent_runs/20261227_054837_ticket-100_fractional-vega/COMMANDS.md)
kept the fractional times. The [recorded comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/agent_runs/20261227_054837_ticket-100_fractional-vega/TESTS.md)
found an absolute difference below `2e-13` on that host across the
192 test positions. For zero volatility or expiry, use the
[boundary conventions](DETERMINISTIC_GREEKS.md).
