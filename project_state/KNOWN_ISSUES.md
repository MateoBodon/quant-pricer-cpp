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
The [historical benchmark](../benchmarks/bench_mc.cpp) requested the
control. Its barrier precision figures refer to the old calculation.

## Scheduled barrier inputs

Earlier builds ignored schedules on knock-ins active at inception
and used the scalar rate for knock-out rebates. Recompute affected
prices from the corrected source. The [schedule example](../docs/Validation.md#scheduled-rates-and-barrier-rebates)
uses the same step convention as the path generator. The approximation
can miss changes within a step. Rebate settlement at the end of a
crossing step can also differ from immediate payment.

## Unresolved numerical issues

- **Heston calibration.** The [standalone script](../scripts/calibrate_heston.py)
  can produce a negative call price. Its optimizer can report success
  for parameters outside the stated bounds. See the
  [single-contract check](../data/README.md). The C++ analytic engine
  uses a separate characteristic function.
- **Asian options.** [Both averaging settings](../src/asian.cpp) use
  the arithmetic mean. Floating strike uses the positive part of
  initial spot minus that mean. The geometric control uses a price
  inconsistent with the observation dates. With one observation,
  spot and strike 100, rate and yield zero, volatility 20% and one
  year left, the controlled call returned 4.59637 with near-zero
  standard error. The payoff equals a European call worth 7.96557.
  Use a fixed strike, arithmetic averaging and `use_geometric_cv = false`
  (`--no_cv` in the CLI).
- **Lookbacks.** The [simulation](../src/lookback.cpp) observes extrema
  at grid dates, including inception. Brownian bridge ordering does
  not recover extrema between dates. The second path in an antithetic
  pair draws new shocks, so the flag does not produce opposite paths.
- **Risk backtests.** The [exception test](../src/risk.cpp) interprets
  `alpha` as the exception probability. The VaR functions interpret it
  as confidence. With 95% confidence and five exceptions in 100 trials,
  the frequency likelihood ratio statistic should be zero. The
  [existing test](../tests/test_risk.cpp) checks the tail conversion
  using the statistic the function returned, about 530.
  The independence likelihood also overcounts transitions. For
  `0010110101` the statistic was −2.479 against 2.863 from the four
  observed transition counts. Do not use those statistics or p-values
  to assess coverage.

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

- **Open** — In the exponential branch of Heston QE, a sign error can
  collapse the positive part of the variance mixture to zero. See the
  [one-step calculation](../docs/agent_runs/20261228_004910_ticket-100_boundary-review/RESULTS.md).
  The historical pricing bias remains unresolved. Use the analytic
  implementation for European reference prices.
- WRDS live runs are gated by environment variables (`WRDS_ENABLED=1` + credentials); MARKET tests skip without them (`wrds_pipeline/tests/test_wrds_pipeline.py`).
- RESOLVED (2025-12-23): WRDS pipeline previously lacked explicit as-of guards for `quote_date` mismatches in calibration/OOS; hard checks and poison FAST tests added. Run log: `docs/agent_runs/20251223_183500_ticket-02_wrds-asof-checks/`.
- RESOLVED (2025-12-25): Headline synthetic scripts previously allowed implicit defaults; now require frozen protocol configs and record hashes in manifest/metrics snapshot. Run log: `docs/agent_runs/20251225_221338_ticket-04_freeze-validation-grid/`.
- RESOLVED (2025-12-29): Removed WRDS dateset schema drift by requiring `panel_id` and recording sample/live mode + date ranges in WRDS provenance. Run log: `docs/agent_runs/20251229_103451_ticket-03_wrds-panel-single-source/`.
- Live/local WRDS outputs must not be committed; keep them outside the repo or under gitignored paths such as `artifacts/_local/` (data-policy guard enforces restricted-column rules).
- Local WRDS runs should avoid touching `docs/artifacts/manifest.json`; store local provenance in `artifacts/_local/wrds_local/manifest_local.json` (ignored).
- RESOLVED (2025-12-26): Script defaults are now canonicalized under `docs/artifacts/` (eliminating the split-root confusion). Commit: `45581772b4f9953fc2ae8d4c501b918237097fc3`. Run log: `docs/agent_runs/20251226_HHMMSS_ticket-01_unify-artifacts-root/`.
