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

The standalone [Heston calibration script](../scripts/calibrate_heston.py)
can report convergence even when the model produces impossible prices.
Use a full checkout, the [developer dependencies](../docs/RUNBOOK.md),
NumPy 2 and the [Python extension](../README.md). The following
diagnostic reads no market data and writes no calibration output.

```sh
python -IB python/examples/quickstart.py --diagnose-calibration
```

The last step calls `scripts/calibrate_heston.py` for a one-year
European call at spot and strike 100, with a 1% rate and zero
dividends. It sets `(kappa, theta, sigma, rho, v0)` to
`(1.5, 0.04, 0.5, −0.5, 0.04)`.

The call on one share cannot cost more than the share, and its
payoff cannot be negative. This example returns a negative price.
A run with `--fast` on the sample also returned a negative
mean-reversion speed while the optimizer reported success.
Do not rely on the fitted parameters, error measures or plots.

The [native Heston engine](../src/heston.cpp) uses a separate pricing
implementation. For analytic prices with parameters you supply, use
the [Python example](../python/examples/quickstart.py).
The calibration script labels the input column `market_iv` in its
output and uses “market” in its legend even for a model-generated file.

<a name="provenance--licensing"></a>

## Provenance and licensing

Use only inputs you have permission to process. Keep licensed exports,
credentials and private results outside tracked paths. A change of
format does not grant redistribution rights. The
[tracking policy](../TRACKING_POLICY.md) describes local storage and
review requirements.
