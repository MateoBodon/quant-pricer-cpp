---
generated_at: 2025-12-22T19:13:19Z
git_sha: 5265c6de1a7e13f4bfc8708f188986cee30b18ed
branch: feature/ticket-00_project_state_refresh
commands:
  - date -u +%Y-%m-%dT%H:%M:%SZ
  - git rev-parse HEAD
  - git rev-parse --abbrev-ref HEAD
  - python3 -V
  - c++ --version
  - cmake --version
  - uname -a
  - rg --files
  - rg --files -g '*.py'
  - rg --files tests
  - rg -n "argparse|click|typer" scripts wrds_pipeline python tests tools
  - python3 tools/project_state_generate.py
---

# Known Issues

## Barrier options near a hit

Recalculate older barrier hedges and rebates. A grid could apply
a knock-out slope to the matching knock-in, miss a narrow payoff
or report zero sensitivities next to the barrier. Earlier Python
builds exposed `barrier_pde_price` without the parameter class it
required. Rebuild from source to use `BarrierPdeParams`.

The revised [log grid](../docs/Design.md#continuous-barriers)
still needs refinement and a domain check. In the
[low-volatility example](../docs/Validation.md#barrier-rebates-and-grid-resolution)
even 801 nodes give the wrong sign for gamma. With a positive
knock-out rebate and negative rates, the discount formula can
require the square root of a negative number. The analytic
engine raises an error in that case. Use the grid and check
convergence instead.

## Reports from different runs

An earlier loss summary could overwrite the input CSV if the two
paths matched. An earlier benchmark could leave a scaling chart
beside a table with a single thread count. Recover any overwritten
inputs from a separate copy. Regenerate the [benchmark report](../docs/RUNBOOK.md#timing-the-native-solvers)
in a fresh directory and compare the raw filenames with the manifest.

Use a separate manifest for each active run. The loss, sampling,
Greeks, calibration and benchmark commands can restore files
after an ordinary write error. A crash between file replacements
or two writers using the same destination can still mix results.

## Reusing calibration reports

Earlier commands could overwrite an input surface or mix an old
summary with a newer daily fit. If a rerun failed or two output
paths coincided, recover the original inputs before
[rebuilding the series](../data/README.md#repeating-a-run).

The current commands stage the report and replace its files one
at a time. Use one writer per destination, including the manifest.
After a crash during replacement, rebuild the report in a fresh
directory. The input schema cannot establish whether two surfaces
refer to the same asset.

## Inferring volatility near the price bounds

An earlier `bs` command could erase the time value of a call or
round it below the discounted exercise value. Reprice from the
original inputs if available. Otherwise [invert the range](../docs/product/IMPLIED_VOLATILITY.md)
consistent with the recorded precision. At full precision a price
can still round to a bound. Use the out-of-the-money contract when
its price retains more information. If the bounds coincide, the
inverse returns `NaN`.

The v0.4.0 release used a separate calculation for portfolio risk.
When reproducing the low-order digits of a position price or a
scenario change, use the same build for both. The archived timings
apply to that release.

## January 2026 validation archive

GitHub shows only `max` for the first highlight in the archived
summary. Read the [detailed table](../docs/artifacts/metrics_summary.md#tri-engine-agreement)
for the two price errors and the sampling check. New reports use
one row per method.

Earlier versions could overwrite a report even when a required
comparison returned a parse error. Check the recorded statuses before
using a prior report. Missing source columns could also cause the
calibration input to be labeled as a sample. Check the provenance of
the pricing rows independently in that case.

## Barrier Monte Carlo on earlier builds

At [998539ea](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/src/mc_barrier.cpp#L189-L203),
the stock control changed the expected payoff of a knock-out.
With spot equal to strike and zero rates, dividends and rebate,
it turned the call into a put on surviving paths. The simulation
returned 0.0111 against an analytic call price of 4.0988.

The corrected solver ignores the flag for every barrier. On earlier
builds set `control_variate` to false in C++ and Python and omit `--cv`
in the barrier CLI. Recompute affected results. The [example and
regression check](../docs/Validation.md#knock-out-calls-and-the-stock-control)
explain why a narrow sampling interval cannot establish accuracy.
The [historical benchmark](https://github.com/MateoBodon/quant-pricer-cpp/blob/99dd95b03d0c2062fcb86e4217ca16709b139a8e/benchmarks/bench_mc.cpp) requested the
control. Its barrier precision figures refer to the old calculation.

## Scheduled barrier inputs

Earlier builds ignored schedules on knock-ins active at inception
and used the scalar rate for knock-out rebates. Recompute affected
prices from the corrected source. The [schedule example](../docs/Validation.md#scheduled-rates-and-barrier-rebates)
uses the same step convention as the path generator. The approximation
can miss changes within a step. Rebate settlement at the end of a
crossing step can also differ from immediate payment.

## Earlier estimates to recompute

- **Sobol prices.** Earlier direction numbers repeated the first
  coordinate. A separate problem at the first point could dominate an
  entire simulation. [The 64-step call](../docs/Validation.md#sobol-sampling-and-the-first-path)
  shows both effects. Rebuild before repricing. A single run now
  returns a point estimate without a sampling interval.
- **Asian options.** The old arithmetic control used the wrong price
  for a discrete geometric average. Geometric and floating payoffs
  also used the wrong inputs. Reprice using the [actual observation
  dates](../docs/Design.md#asian-calls). For a single fixing the
  controlled price went from 4.59637 to the European value 7.96557.
- **Numerical precision.** At very low positive volatility, rounding
  the stock before subtracting the strike could erase a payoff. Reprice
  [near-strike options](../docs/Design.md#small-price-changes-near-the-strike)
  when the simulated moves approach floating-point resolution. A zero
  sampling error alone cannot establish price accuracy.
- **PCG64 streams.** Previous OpenMP builds added a seed offset even
  with one worker. The [one-worker replay](../docs/RUNBOOK.md#timing-and-sampling-error)
  now follows the serial convention. Multiple workers still use
  separate starting seeds.
- **Lookbacks.** The earlier paired path used fresh draws. Recompute
  paired estimates and errors with opposite shocks. Only the grid
  dates and inception enter the maximum or minimum.
- **Risk.** Recalculate [expected shortfall](../docs/Design.md#expected-shortfall)
  using the correct tail fraction. Earlier [coverage tests](../docs/Design.md#var-coverage)
  treated confidence as the probability of a breach and overcounted
  transitions. Five breaches in 100 observations at 95% confidence now
  give a frequency statistic of zero to rounding precision, down from
  about 530. For `0010110101` the independence statistic changes from
  −2.479 to 2.863.

## Remaining numerical limits

- **Loss forecasts.** The C++ coverage tests report asymptotic
  p-values. With 250 independent forecasts and a 1% breach rate,
  the nominal 5% frequency test rejects 9.48% of the time.
  The [exact check](../docs/Coverage.md) covers 2 to 2,048 scored
  observations. Verify the confidence against the forecast settings.
  The daily CSV has no confidence field.

- **Sampling error.** A run in which no path exercises can report
  zero error even though the option has value. Check the exercise
  region and an independent price before relying on a narrow interval.
- **Greek conventions.** With term structures, theta holds the
  effective rates and volatility fixed. Roll the curves explicitly for
  a dated scenario. See [sensitivity units](../docs/Greeks.md).
- **Heston integration.** A [comparison of two quadrature rules](../docs/Heston.md)
  can miss a feature shared by both orders. The solver refuses
  unresolved integrals and can run out of panels near perfect
  correlation. Volatility inversion also fails when rounding can
  erase the time value. Request prices alone in that case.
- **Time-step bias.** The [simulation](../docs/Validation.md#the-size-of-a-time-step)
  reports sampling error for a chosen grid. The QE moment check
  can reject safe grids near a branch threshold or a pole.
- **Heston calibration.** The [optimizer](../data/README.md) restricts
  correlation to a negative range. Its penalty permits a negative
  Feller margin. A converged fit can still land at a limit or change
  sharply when the selection of contracts changes.

## Earlier findings

- **Historical intervals.** The old Monte Carlo Greeks chart doubled
  each arm of the interval. Use the [CSV](../docs/artifacts/mc_greeks_ci.csv)
  for the recorded bounds. The CLI field `gamma_pathwise` represents a
  mixed estimator. Future plots name it accordingly.
- **Historical timing.** The PDE wall-time run reports calls worth
  essentially zero in breach of a positive lower bound. The equal-time
  comparison extrapolates replicate dispersion. See the
  [record review](../docs/Results.md) before interpreting either series.

- **Corrected in source after v0.4.0** — A later exercise could exclude
  a path from an earlier decision. The current [stopping rule](../docs/agent_runs/20261228_050028_ticket-101_american-exercise/RESULTS.md)
  uses every eligible path and compares immediate exercise with the
  training estimate. The fresh estimate can still fall below intrinsic
  value through policy error or sampling noise.
- **Finite grid** — A small PSOR residual can coexist with a poor price.
  Vary the boundary, domain width, node count and time grid. A result
  that failed to converge is available as a diagnostic iterate only.

- **Fixed in source after v0.4.0** — Zero-volatility delta ignored carry,
  theta had the opposite calendar sign and C++ scalar put delta lost small tails.
  The revised source discounts deterministic flows before scaling. Extreme
  inputs can still overflow the forward, discounts or other intermediate values.
  At an exact forward tie gamma is undefined. The API retains a zero sentinel,
  so avoid interpreting that value as a finite curvature. See
  [ticket-100](../docs/tickets/ticket-100_deterministic-greeks.md).

- **Heston on earlier builds.** The fixed integration rule could
  [reverse nearby call prices](../docs/Results.md#heston-prices-across-strikes).
  The [old exponential draw](../docs/agent_runs/20261228_004910_ticket-100_boundary-review/RESULTS.md)
  could erase positive variance. The standalone Python fit could
  return a negative call price. Reprice or refit with the current
  source before using those estimates.
- WRDS live runs are gated by environment variables (`WRDS_ENABLED=1` + credentials); MARKET tests skip without them (`wrds_pipeline/tests/test_wrds_pipeline.py`).
- RESOLVED (2025-12-23): WRDS pipeline previously lacked explicit as-of guards for `quote_date` mismatches in calibration/OOS; hard checks and poison FAST tests added. Run log: `docs/agent_runs/20251223_183500_ticket-02_wrds-asof-checks/`.
- RESOLVED (2025-12-25): Headline synthetic scripts previously allowed implicit defaults; now require frozen protocol configs and record hashes in manifest/metrics snapshot. Run log: `docs/agent_runs/20251225_221338_ticket-04_freeze-validation-grid/`.
- RESOLVED (2025-12-29): Removed WRDS dateset schema drift by requiring `panel_id` and recording sample/live mode + date ranges in WRDS provenance. Run log: `docs/agent_runs/20251229_103451_ticket-03_wrds-panel-single-source/`.
- Live/local WRDS outputs must not be committed; keep them outside the repo or under gitignored paths such as `artifacts/_local/` (data-policy guard enforces restricted-column rules).
- Local WRDS runs should avoid touching `docs/artifacts/manifest.json`; store local provenance in `artifacts/_local/wrds_local/manifest_local.json` (ignored).
- RESOLVED (2025-12-26): Script defaults are now canonicalized under `docs/artifacts/` (eliminating the split-root confusion). Commit: `45581772b4f9953fc2ae8d4c501b918237097fc3`. Run log: `docs/agent_runs/20251226_HHMMSS_ticket-01_unify-artifacts-root/`.
