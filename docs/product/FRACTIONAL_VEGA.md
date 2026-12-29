# Vega in the last hours before expiry

<a name="how-much-volatility-risk-remains-before-expiry"></a>

At the money, an option with six hours left can have about half the
volatility exposure of one with a full day left. Rounding both
maturities to a day would hide the difference. Rounding the first
down to zero would erase its vega altogether.

Consider a European option with spot and strike both 100, a 20%
annual volatility and zero interest and dividend rates. The
Black–Scholes formula gives the same vega for a call and a put.

| Time left | Vega per option |
| --- | ---: |
| 24 hours | 2.08813 |
| 6 hours | 1.04408 |

Vega is the derivative with respect to annual volatility in decimal
units. For a move from 20% to 21%, multiply by 0.01. Six hours before
expiry, that gives a gain of about 0.01044 for one long option. For a
short position the sign reverses. The [portfolio API](DERIVATIVES_SYSTEM_HUB.md)
already includes the signed quantity.

## Why the fraction of a day matters

Let `S` denote spot, `K` strike, `T` years remaining, `σ` annual
volatility, `r` the continuously compounded rate, `q` the continuous
dividend yield and `n` the signed quantity. For positive time and
volatility, the position's vega is

```text
d₁   = (log(S / K) + (r − q + σ² / 2) T) / (σ √T)
vega = n S exp(−qT) exp(−d₁² / 2) √(T / (2π))
```

At the forward strike, `K = S exp((r − q)T)`, the log price ratio
cancels the carry. Then `d₁ = σ √T / 2` and

```text
vega = n S exp(−qT) exp(−σ²T / 8) √(T / (2π))
```

Near expiry, both exponential factors are close to one. Reducing
the remaining time by a factor of four roughly halves the square
root term. Away from the forward strike the same rule of thumb can
fail. Time also affects how far the strike lies from the forward
in units of volatility.

## Check the derivative

With the [Python extension](../../README.md) installed, calculate the
two entries using a 365-day year.

```python
import pyquant_pricer as qp

for hours in (24, 6):
    years = hours / (24 * 365)
    print(f"{qp.bs_vega(100, 100, 0, 0, .20, years):.5f}")
```

For the signed portfolio calculation, run

```sh
python -IB tests/test_fractional_vega.py -v
```

The [test](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/tests/test_fractional_vega.py)
checks the formula and a centered difference of position value `V`.

```text
h = 0.00001
slope = (V(σ + h) − V(σ − h)) / (2h)
```

The formula check allows `1e-10` in absolute and relative error. The
slope check uses `2e-6` for each. Each tolerance is the absolute
allowance plus the relative allowance times the magnitude of the
reference. As a negative control, the test rounds time for vega alone.
The positions include eighths of a day so the test can detect that change.

If both value and vega use the same rounded maturity, the slope check
can still pass. A [separate QuantLib calculation](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/agent_runs/20261227_054837_ticket-100_fractional-vega/COMMANDS.md)
kept the fractional times. Its [recorded differences](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/agent_runs/20261227_054837_ticket-100_fractional-vega/TESTS.md)
were below `2e-13` in absolute value across the 192 positions on that
host. At expiry or zero volatility, use the
[boundary conventions](DETERMINISTIC_GREEKS.md).
