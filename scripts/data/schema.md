# Option surface CSV format

<a name="option-surface-schema"></a>

Use one row per contract. A calibration surface should cover one
valuation date. Express spot, strike and option prices in the same
currency and use decimal rates and volatilities.

The ten fields appear in this order in the sample.

1. `date` gives the valuation date in YYYY-MM-DD format.
2. `ttm_years` gives calendar days to expiry divided by 365.
3. `strike` is the exercise price.
4. `mid_iv` is annual Black–Scholes implied volatility. Enter 0.23 for 23%.
5. `put_call` takes the value `call` or `put`.
6. `spot` is the underlying price on the valuation date.
7. `r` is the continuously compounded annual interest rate.
8. `q` is the continuous annual dividend or funding yield.
9. `bid` is the bid price for the option.
10. `ask` is its ask price.

## Converting an export

The [CSV adapter](cboe_csv.py) reads a local file and writes a sorted
CSV and a JSON record of the conversion. Before using its output, check
the following assumptions against the input.

- The adapter treats an implied volatility above 1 as a percentage and
  divides it by 100. A decimal volatility above 100% would therefore
  need separate handling.
- If the magnitude of any rate in a column exceeds 1, the adapter
  divides the whole column by 100. Missing rates and yields become zero.
- A missing spot can take the median spot. The adapter filters out
  nonpositive bid or ask prices and, by default, maturities shorter
  than one day. Check for crossed quotes and consistent dates separately.

The [sample and pricing check](../../data/README.md) explain why the
standalone Heston calibration results are unreliable.
Its price targets come from `mid_iv`, while the optional `bidask`
weighting uses the spread. Keep the original input and conversion
record together in permitted local storage.
