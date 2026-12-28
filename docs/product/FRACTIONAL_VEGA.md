# Can a vega check miss nine hours?

A synthetic call has **one day and nine hours** left. A simulated service
rounds the maturity to one day for vega alone. It leaves the price, position
value and every other Greek untouched.

| Long 3.5 calls | Position vega |
| --- | ---: |
| Library output at 1.375 days | 4.330163 |
| Injected output at 1 day | 3.219876 |
| Slope of position value at 1.375 days | 4.330163 |

The injected vega is **25.64% too low**. A price comparison still passes.
A call and put with the same inputs and quantity also retain equal vegas
because both suffer the same error. The unmodified library passed the
fractional-day tests.

## Reproduce the example

Follow the [README](../../README.md) to check out the tested revision and
install the Python extension. Run both checks from the repository root.

```bash
python tests/test_fractional_vega.py -v
```

The [test file](https://github.com/MateoBodon/quant-pricer-cpp/blob/e1eefdd32fd92a37b040dff6fec37b514e90b62e/tests/test_fractional_vega.py)
also contains the inputs and the price-bump calculation. In the same
environment, print the three figures above.

```python
import runpy

case = runpy.run_path("tests/test_fractional_vega.py")
call = case["panel"]()[12:13]
rounded = call.copy()
rounded[0, 7] = 1 / 365

for rows in (call, rounded):
    print(f'{case["metrics"](rows)[0, 4]:.6f}')
print(f'{case["sensitivity"](call)[0]:.6f}')
```

The second line of output uses only the vega column from the rounded
contract. The simulated service keeps all other columns from the original
contract. See the [portfolio column order](DERIVATIVES_SYSTEM_HUB.md).

## What the two checks measure

Vega is the derivative of signed position value with respect to annualized
volatility `σ`. A one-percentage-point increase means adding 0.01. For this
position the local estimate of the increase in value is **0.043302**.

The test evaluates the Black–Scholes formula separately. With spot `S`,
strike `K`, rate `r`, dividend yield `q`, years left `T` and signed
quantity `n`, the calculation is

```text
d₁   = (log(S / K) + (r − q + σ² / 2) T) / (σ √T)
vega = n S exp(−qT) exp(−d₁² / 2) √(T / (2π))
```

It also estimates the slope by repricing the **signed position value**
at `σ + h` and `σ − h`, then dividing the difference by `2h`, with
`h = 0.00001`. Using unit price instead would lose the position size
and the sign of a short.

The formula comparison uses absolute and relative tolerances of `1e-10`.
The slope comparison uses `2e-6` for both. Each accepts an absolute error
up to the absolute tolerance plus the relative tolerance times the
magnitude of its reference.

## Why the dates matter

The test generates 48 groups from six whole-day counts and four fractions
of a day, with two draws per combination. Each group has a call and a
put, then a second pair with spot multiplied by `exp(0.037 T)` and yield
raised by 0.037. These changes preserve the forward. Across 192 positions
there are both long and short quantities.

Rounding vega's maturity to the nearest day caused at least one slope
mismatch in **every group**. On the same panel reduced to whole days,
the adapter changed nothing. The earlier 60-position QuantLib check
also used whole days and missed this injected error.

A separate [continuous-time QuantLib comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/032cb979daad5b6b50f3c40934f22c8e1b48d12a/docs/agent_runs/20261227_054837_ticket-100_fractional-vega/COMMANDS.md)
kept the fractional maturities. The [recorded check](https://github.com/MateoBodon/quant-pricer-cpp/blob/032cb979daad5b6b50f3c40934f22c8e1b48d12a/docs/agent_runs/20261227_054837_ticket-100_fractional-vega/TESTS.md)
found an absolute difference below `2e-13` from the unmodified library on
that host. An external reference matters because a shared time error in
both price and vega could fool the slope check.

The opening call is row 12 counting from zero. After testing, Codex ranked
the original calls by `0.01 × abs(vega error) / abs(n S)`. This call had
the largest error relative to spot notional. The panel cannot
estimate how often a service makes this error. All maturities and
volatilities are positive. See [zero-volatility Greeks](DETERMINISTIC_GREEKS.md)
for the boundary conventions.

OpenAI Codex constructed the example, wrote the tests, ran the checks and
prepared this guide. The injected fault exists only in this test. The
experiment left the pricing code and released benchmarks unchanged.
