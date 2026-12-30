# Implied volatility from a rounded price

With a stock at 100 dollars and a strike of 90, a seven-day
European call is worth 10.00004397 under Black–Scholes at
**20% annual volatility**. Assume no interest or dividends.
Round that price to **10.00** and any volatility from zero to
about **28.90%** fits the quote.

[Change the expiry or the number of decimal places](https://mateobodon.github.io/quant-pricer-cpp/docs/images/implied-volatility.html)

## The first cent of time value

If the stock stayed at 100 until expiry, the call would pay 10.
That is also its price today at zero volatility.

All the information about volatility is in the amount above 10.
For this call the put at the same strike is worth exactly that
amount by put–call parity. At seven days, the put is worth about
0.000044 dollars. Both options lose all their visible time value
when you round their prices to cents.

Keep volatility at 20% and extend the time to expiry. Between
14 and 15 days, the time value crosses half a cent. The printed
price rises by a cent and suddenly rules out zero volatility.

| Days left | Rounded price | Annual volatility range |
| ---: | ---: | ---: |
| 7 | 10.00 | 0% to 28.90% |
| 14 | 10.00 | 0% to 20.43% |
| 15 | 10.01 | 19.74% to 22.43% |
| 30 | 10.07 | 19.71% to 20.22% |

The ranges use a 365-day year and round halfway prices up. The upper
limit is excluded. Percentages in the table are rounded.

## Recover the range

At 15 days a price of 10.01 stands for every value from 10.005 up
to, but excluding, 10.015. Price increases with volatility before
expiry. Invert the two endpoints to get the range.

```python
import pyquant_pricer as qp

terms = (100, 90, 0, 0, 15 / 365)
for price in (10.005, 10.015):
    vol = qp.bs_iv_call(
        *terms, price
    )
    print(f"{vol:.2%}")
```

For the seven-day quote of 10.00, the same calculation would start
at 9.995. Raise that endpoint to 10, the lowest possible price under
the model. Use the whole range if the quote was rounded. When the
full price is available, pass it directly to the solver.

[Install the Python extension](../../README.md#run-the-corrected-source)
and [build the native commands](../../README.md#native-tests).
From the repository root, pass a seven-day price straight back to
the solver and check the values behind the figure.

```sh
t=0.019178082191780823  # 7 / 365
p=$(build/quant_cli bs 100 90 0 0 .2 "$t" call)
build/quant_cli iv call 100 90 0 0 "$t" "$p" --json
python -IB python/examples/quote_precision.py --check
```

The `iv` command returns about 0.20 in annual decimal units. The
[Python example](../../python/examples/quote_precision.py) checks
every price and both limits in the figure against the installed
extension. Running it without `--check` prints the seven-day
ranges at three levels of precision.

## When the price leaves no room for an estimate

The [earlier command](https://github.com/MateoBodon/quant-pricer-cpp/blob/2475fffdf065a18882c106cfd18f0e208dca243d/src/main.cpp#L431-L493)
printed six significant digits. It turned the seven-day price into
10. Its inverse returned the old lower cutoff, 0.0001%. In a second
case, with five days left and a 5% interest rate, the printed price
of 10.0616 fell below the discounted exercise value of 10.06162273.

The current commands keep all the digits needed to reconstruct
the stored price. They cannot recover digits already lost to
rounding.

## Recover the premium from the put

Return to the original zero-rate call, now with just one day
left. The put is worth about 3.84 × 10⁻²⁵ dollars. Adding that
to 10 gives exactly 10 in double precision. Invert each price
separately to see the difference.

```python
import pyquant_pricer as qp

t = 1 / 365
s = (100, 90, 0, 0)
call = qp.bs_call(*s, 0.20, t)
put = qp.bs_put(*s, 0.20, t)
c = qp.bs_iv_call(*s, t, call)
p = qp.bs_iv_put(*s, t, put)
print(f"{c:.2%}")
print(f"{p:.2%}")
```

The call gives **0.00%** and the put gives **20.00%**. The put is
out of the money, so its entire price is time value. This works
only if you still have the small premium. A put quoted as 0.00
to the nearest cent has lost it too.

## Price bounds and numerical checks

Let `A` be the discounted stock price `S exp(−qT)` and `B` the
discounted strike `K exp(−rT)`. Rates and dividend yields are
continuously compounded. For positive time and positive, finite
discounted amounts, the price at zero volatility is the lower
bound. The upper bound is approached only at infinite volatility.

| Option | Lower bound | Upper bound |
| --- | --- | --- |
| Call | `max(A − B, 0)` | `A` |
| Put | `max(B − A, 0)` | `B` |

The [solver](../../src/black_scholes.cpp) treats the supplied price as
exact. It returns zero at the computed lower bound when the two
bounds are distinct. Near the forward strike, subtracting the rounded
values of `A` and `B` can lose their difference. The solver uses the
same calculation as the zero-volatility pricer, recovering the small
difference before rounding. A price even one representable step below
that bound is inadmissible. If the two bounds round to the same number,
there is no finite estimate.

For an interior price the solver works in total standard deviation,
`σ√T`. It compares the distance to the nearer bound, brackets the
answer, then uses Newton steps with bisection as a fallback. It checks
the price again after converting to annual volatility. The
[normal-tail calculation](NORMAL_TAIL.md) explains how it retains a
small difference between nearly equal terms.

The C++ and Python functions return `NaN` for invalid inputs or
a root that cannot be resolved. The command exits with an error
and leaves standard output empty. Heston has a stricter
[resolution check](../../src/heston.cpp#L470-L484) because its price
can include integration error. A model price can still be useful when
it is too close to a bound to infer volatility reliably.
