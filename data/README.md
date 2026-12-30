# Option data and regression inputs

<a name="data-directory"></a>

The [sample CSV](samples/spx_20240614_sample.csv) contains twelve
Black–Scholes examples across six strikes and two maturities. Its
date and symbol identify a test case. The model generated every row.

The [regression directory](regression/README.md) holds four frozen
tables for separate reporting checks. The source distribution excludes
both data directories.

## Normalized surface schema

The [CSV schema](../scripts/data/schema.md) defines the ten fields,
units and conversion rules. In particular, `mid_iv` is an annual
volatility in decimal units. A price target for Heston calibration is
a Black–Scholes price computed from that volatility. The script does
not use the midpoint of bid and ask as the target price.

<a name="swapping-datasets"></a>

<a name="run-a-calibration-check"></a>

## Check the pricing function before fitting a surface

An optimizer can stop at plausible parameters even when the formula
used to price each option is wrong. Check one contract first. Use a
[source installation](../README.md) and the
[developer packages](../docs/RUNBOOK.md).

```sh
python -IB python/examples/quickstart.py --diagnose-calibration
```

The last step compares the C++ library and the standalone Python
routine with a QuantLib reference. All three should give **7.6884163001**
for a one-year call at spot and strike 100, a 1% rate and no dividends.
The example sets `(kappa, theta, sigma, rho, v0)` to
`(1.5, 0.04, 0.5, −0.5, 0.04)`. The
[earlier Python routine](https://github.com/MateoBodon/quant-pricer-cpp/blob/2bc7c4f3be2d830a7a6443b155d2c1c8f9eb471c/scripts/calibrate_heston.py)
gave a negative price. Refit surfaces from that version before
using the parameters or errors.

## Fit one valuation date

Use a fresh output directory. With a CSV of your own in the
[required format](../scripts/data/schema.md), this command fits
annual implied volatilities. The file should cover one underlying
on one date. The schema has no symbol field, so verify the
underlying before combining files.

```sh
python scripts/calibrate_heston.py --input surface.csv \
    --metric vol --weight iv --output-dir build/fit \
    --skip-manifest
```

The fit needs at least five different combinations of strike and
maturity. A call and a put at the same strike and maturity give
two observations of the same implied volatility under put–call
parity. They count as one combination.

The optimizer minimizes squared, scaled residuals with two
penalties. The default weight divides each residual by the input
volatility with a floor of 0.001. For a price fit, `--weight vega`
divides by vega with a floor of 10⁻⁶. The `bidask` option divides
by the quoted spread with a floor of 0.0001 price units. Price
targets still come from `mid_iv`. The penalties discourage a negative
Feller margin and a correlation above 0.93 in magnitude.

### Reading a fit

Read the JSON and the contract table together. The table preserves
the option side. The historical column `market_iv` contains the
input `mid_iv` regardless of the source. For a small surface with
only one or two strikes in a typical expiry and side, the figure
lists the fitted contracts. A basis point of implied volatility
is 0.01 percentage points. For denser surfaces the figure plots
calls and puts separately. When there are too many expiries to
show individual smiles, the diagonal marks an exact fit.

- Inspect the bounds. In the order `(kappa, theta, sigma, rho, v0)`,
  the lower limits are `(0.05, 0.0005, 0.05, −0.95, 0.0005)`
  and the upper limits are `(8, 0.5, 2.5, −0.05, 0.5)`.
  Both `theta` and `v0` measure variance. With `v0 = 0.04`, the
  initial annual volatility is the square root of 0.04, or 20%.
- Check the Feller margin, `2κθ − σ²`. If it is negative,
  variance can reach zero under the model. The penalty allows
  this outcome.
- Check the error units. A volatility RMSE of 0.01 means one
  volatility percentage point. The field `rmspe_vol_pct` measures
  relative error. Neither measures performance on unseen contracts.

Use `--fast` to check the mechanics. It retains up to three
strikes at each end of every expiry and both option sides when
available. It can skip the entire middle of a smile. Only a full
fit applies the broad rejection thresholds of 0.5 for volatility
RMSE and 50% for relative price RMS error. Even a full fit that
passes both checks may be poor for a specific application.

## Fit several dates

Keep the asset and the fitting method fixed when comparing dates.
The input files have no ticker, so check the underlying before
combining them. Each file must contain one valuation date. Two
files for the same date would compete for the same fitted curve,
so both commands reject that input.

Run the [plotting command](../scripts/heston_series_plot.py) to get
the figure, its table and the fit for each date. Keep your input
and output directories separate.

```sh
python scripts/heston_series_plot.py \
    --input-dir surfaces --pattern '*.csv' \
    --output-csv build/series.csv \
    --output-png build/series.png \
    --skip-manifest
```

The [table command](../scripts/calibrate_heston_series.py) runs
the same fits without drawing the comparison. Both commands
start each date from the same four guesses, using seed 7. They
minimize errors in Black–Scholes prices, scaled by the input
volatilities as described above. To fit volatility directly,
add `--metric vol` to either command.

### Reading the comparison

When several estimates agree, check the limits first. The fit
allows the correlation to rise only as far as −0.05. If several
estimates reach that ceiling, the chart cannot tell you whether
the prices would favor a weaker negative correlation or a positive
one.

For up to three dates, the figure lists the estimates and labels
any that reach a limit. Longer series show a point for each date.
Diamonds identify estimates at a limit.

The error panel starts at zero and shows the unweighted root
mean squared error in implied volatility, in percentage points.
The parameter panels use separate scales. Each spans at least
2% of the magnitude of the midpoint between its lowest and
highest estimates. For values centered on 0.50, that leaves
at least 0.01 in view. Use the CSV to compare the last few digits.

If a parameter changes sharply, compare the contracts and the
fit errors on both dates. Then try another seed, keeping it the
same for both fits. If the new parameters are quite different
but the fitted prices barely change, those contracts give you
little reason to prefer one set of parameters.

### Repeating a run

An earlier script could replace the first date’s fit before failing
on the second. The previous summary then referred to a mixture of
runs. Rebuild a suspect series from the original surfaces. If an
output replaced an input, restore the input first.

The commands now prepare the whole report before replacing files.
They reject colliding paths, including an output that would overwrite
an input or the manifest. A failed fit or plot leaves the preceding
report in place. Wait for a successful exit before opening the files.
Use separate output directories and manifests for simultaneous runs.

The plotting command puts each date’s files in `series_runs` beside
the comparison CSV. The table command defaults to
`docs/artifacts/heston/table_runs`. Use `--artifacts-dir` to
choose another directory. Both CSVs name each date’s JSON, table
and figure. The column `sigma_v` in the plot’s table corresponds to
`sigma` in the table command.

For an [older checkout](https://github.com/MateoBodon/quant-pricer-cpp/tree/a90e0a8e59298ca807ebb8ba76256cae137dda3c/scripts),
the plotting command defaulted to volatility loss and three starts
with seed 41. The table command used price loss and four starts
with seed 11. Both added the file’s position in the input list,
starting at zero, to the seed. To check an old fit, use its original
source, loss, restart count and position. The order of dates in an
old manifest can differ from the order of the input paths.
Use the filename saved in each row.

<a name="provenance--licensing"></a>

## Provenance and licensing

The commands record filenames in the results and the command line
in the manifest. For private work, choose an output directory outside
the checkout. Use `--skip-manifest` or set `QUANT_MANIFEST_PATH`
to a private absolute path. Use only inputs you have permission to
process. Keep licensed exports, credentials and private results
out of version control. A change of format does not grant
redistribution rights. The
[tracking policy](../TRACKING_POLICY.md) describes local storage and
review requirements.
