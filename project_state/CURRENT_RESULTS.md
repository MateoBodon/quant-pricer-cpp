---
generated_at: 2026-01-25T21:13:43.226947+00:00
git_sha: 653b9e8e07364e5c682dabed5bae856a850c1136
results_commit_sha: 653b9e8e07364e5c682dabed5bae856a850c1136
manifest_git_sha: 653b9e8e07364e5c682dabed5bae856a850c1136
branch: codex/ticket-09-refresh-metrics-ax162s
commands:
  - python3 -m venv .venv
  - . .venv/bin/activate && python -m pip install -r requirements-dev.txt
  - cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DPython3_EXECUTABLE=$PWD/.venv/bin/python3
  - cmake --build build -j
  - PATH=$PWD/.venv/bin:$PATH ctest --test-dir build -L FAST --output-on-failure
  - PATH=$PWD/.venv/bin:$PATH REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh
---

# Current Results

## Unreleased regression checks

The [euro loss study](../docs/Coverage.md) uses 1,023 forecasts from
2022 through 2025. With independent breaches at 1%, the probability
of 29 or more is about one in a million. With the count fixed at
29, the two observed adjacent pairs give a two-sided independence
p-value of 0.629. The C++ statistics and historical metrics are
unchanged.

The [64-fixing Asian call](../docs/Asian.md) has a
calculated price between 5.112449 and 5.112499. The first 16 shifted
Sobol runs averaged 5.112217. The next 512 averaged 5.112464. The
[Python report](../docs/Results.md#measuring-pricing-error) prices
a different contract with 12 fixings.

The [barrier put](../docs/product/BARRIER_PUT.md) at spot 100 has
delta +0.099973 before activation. The old grid reported −0.601929.
The revised 201-node calculation gives +0.099970. A separate
[first-hit check](../docs/agent_runs/20261230_143700_ticket-110_barrier-greeks/RESULTS.md)
shows why a stable price alone does not establish gamma accuracy.

The [loss report](../docs/Design.md#daily-loss-forecasts) and a
separate decimal calculation agreed on every breach in the
[exchange rate check](../docs/agent_runs/20261230_081944_ticket-109_generated-reports/RESULTS.md).
A replay of two sets of timing files also confirmed that the
report writer now preserves the first set when asked to reuse
its directory. The archived measurements below are unchanged.

Reversing the two input files in the [Heston comparison](../data/README.md#fit-several-dates)
used to change the optimizer’s starting points. On the same machine
the revised command returned identical estimates in either order.
The [regression](../tests/test_heston_series_fast.py) changes only
the date on a copy of the mathematical input.

The [seven-day call](../docs/product/IMPLIED_VOLATILITY.md) at
spot 100, strike 90, zero rates and no dividends now recovers
the 20% annual volatility used to price it. The old command
printed 10, giving 0.0001% after inversion. Rounding to cents
would still leave a range from zero to about 28.90%.

[Position risk and scenario analysis](../tests/test_portfolio.cpp)
now start from the same price as the single-option calculation.
With one day left, both retain the put premium of about 3.84 × 10⁻²⁵
at the inputs above. At expiry, a change in volatility alone leaves
the value of a fractional holding unchanged.

At seven days the [Heston calls](../docs/Results.md#heston-prices-across-strikes)
now fall from 0.004485 at strike 106 to 0.000202 at 108. The earlier
build gave 0.000774 and 0.002076. The [QuantLib comparison](../docs/Validation.md#heston-prices-and-simulation-error)
checks the levels as well as the ordering.

For a one-year call at spot and strike 100, 64 steps gave nearly
the same root mean square price error with QE-M and full-truncation
Euler, 0.0664 and 0.0670 respectively. Clipping negative Euler
proposals raised that error to 0.1609. Each method used 16 runs of
8,192 antithetic pairs. The [other cases and methods](../docs/Results.md#the-effect-of-a-negative-variance-step)
give different gaps. These comparisons leave the dated release
measurements below intact.

[The European call comparison](../docs/Validation.md#sobol-sampling-and-the-first-path)
keeps all 64 observation dates. One fixed Sobol estimate fell from
6,926.72 to 7.98206 against an analytic 7.96557. With 16 independent
digital shifts, the root mean square error per run was 0.03543 in
forward order and 0.00161 with a bridge. The bridge uses the first
draw for the terminal value, the only stock price this payoff needs.

[Risk checks](../docs/Design.md#expected-shortfall) cover the tail
mass at a loss threshold and the frequency and sequence of breaches.
The [sampling review](../docs/agent_runs/20261229_121000_ticket-104_sampling-and-risk/RESULTS.md)
records the paired path and observation-date checks. The new native
benchmark counts antithetic pairs per second and estimates uncertainty
from separate runs. The snapshot below keeps its original counters.

[Barrier Monte Carlo](../docs/Validation.md#knock-out-calls-and-the-stock-control)
now ignores the terminal stock adjustment. For the one-year call with
spot and strike 100 and a knock-out at 95, the old default returned
0.01105. On the same paths the corrected result is 4.03112 with
standard error 0.08053, against 4.09880 analytically. Two zero-rebate
contracts that can never pay now return exactly zero even with `--cv`.
The [schedule checks](../docs/Validation.md#scheduled-rates-and-barrier-rebates)
cover a knock-in active at inception and a rebate paid before expiry.
The [known issues](KNOWN_ISSUES.md) identify other calculations that
remain unreliable.

[American exercise](../docs/agent_runs/20261228_050028_ticket-101_american-exercise/RESULTS.md) now
includes time zero. In the deterministic one-step check the price rose
from zero to the exact payoff of 25. In a separate two-step tree the
extra decision date adds 9 over the better endpoint. These are model
identities. The historical benchmark snapshot below is unchanged.

The [boundary review](../docs/agent_runs/20261228_004910_ticket-100_boundary-review/TESTS.md)
adds five pairs of large-input call and put checks, two unequal-rate
forward ties and an installed fractional vega check. Local FAST passed
77 of 77 with Python enabled. The fresh public checkout also passed the
smaller README demonstration.

The [deterministic Greek regression](../docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/RESULTS.md)
compares a source build of v0.4.0 and the candidate on exactly the same inputs.
Away from the exercise boundary, 248 of 448 positions failed at least one
check before the fix and none failed afterward. The other 32 rows exercise
explicit boundary conventions. This diagnostic leaves the historical metrics
snapshot below unchanged.

## Metrics snapshot (latest committed)
Source: `docs/artifacts/metrics_summary.md` (generated at **2026-01-25T21:13:43.226947+00:00**).
Results commit SHA: `653b9e8e07364e5c682dabed5bae856a850c1136`.
Manifest git SHA recorded in snapshot: `653b9e8e07364e5c682dabed5bae856a850c1136` (code SHA captured in `docs/artifacts/manifest.json` at snapshot time).

The statuses and field names below reproduce the historical summary.
“OK” means the summary could read its inputs. In particular, the QMC
ratio uses projected replicate dispersion. The label “RMSE” does not
establish accuracy against an independent reference. The nominal
interval endpoints in the Greeks CSV remain unchanged. See the
[assessment of these records](../docs/Results.md).

Status overview (from `docs/artifacts/metrics_summary.md`):
- tri engine agreement: ok
- qmc vs prng equal time: ok
- pde order: ok
- ql parity: ok
- benchmarks: ok
- wrds: ok (sample bundle regression harness)

## Highlight metrics (from snapshot)
- Tri-engine agreement: max|MC-BS|=0.00754518, max|PDE-BS|=0.00058701, MC CI covers BS=True.
- QMC vs PRNG: median RMSE ratio=4.76346 (asian median=3.06425; call median=6.46267).
- PDE order: slope=-2.0124, rmse_finest=0.00115728.
- QL parity: max diff=0.861583 cents, median=0.798752 cents, p95=0.855300 cents.
- Benchmarks: MC paths/sec (1t)=1.27500e+07, eff@max=0.953402.
- WRDS: median iv_rmse=0.00120828 (sample bundle regression harness).

## Vectorized portfolio risk and exact stress (v0.4.0)

The library now exposes a public C++ and installed Python Black-Scholes
portfolio engine:

- `bs_portfolio_risk` returns position price/value/Greeks plus
  quantity-weighted portfolio totals from a contiguous `(n,8)` matrix;
- `bs_portfolio_scenarios` exact-reprices five-factor scenario shocks and avoids
  the dense scenario-by-position matrix in aggregate-only mode;
- 60 mixed call/put QuantLib cases and 72 scenario cells passed the frozen
  independent evaluator. Worst absolute price error was `3.91e-14`, worst
  Greek error was `3.40e-12`, and worst portfolio scenario P&L error was
  `2.66e-13`;
- the final installed-wheel benchmark on Apple M3 Pro measured `20.18x` risk
  and `27.92x` scenario speedups, `20.25M` positions/s and `32.13M` cells/s;
- exact v0.4.0 wheel and source-distribution hashes, installed smoke, sanitizer,
  regression, resource, and limitation evidence are linked from
  `docs/product/DERIVATIVES_SYSTEM_HUB.md`.

These are deterministic Black-Scholes valuation/stress claims only. They do not
support a forecast, market-risk model, hedge, P&L, return, or trading claim.

## Key artifact locations
- Historical numerical tables and selected plots: `docs/artifacts/`.
- Manifest metadata: `docs/artifacts/manifest.json`.
- Metrics snapshot: `docs/artifacts/metrics_summary.md` and `docs/artifacts/metrics_summary.json`.
- Portfolio-risk product hub: `docs/product/DERIVATIVES_SYSTEM_HUB.md`.
- Independent portfolio/QuantLib parity: `docs/artifacts/portfolio_risk_quantlib_parity_v1.json`.
- Installed-wheel performance/resource receipt: `docs/artifacts/portfolio_risk_benchmark_v1.json`.
- v0.4.0 wheel/sdist release receipt: `docs/artifacts/portfolio_risk_release_v040.json`.
- Original Black–Scholes sample outputs: [regression inputs](../data/regression/README.md).
- Fresh sample runs can write `docs/artifacts/wrds/` and a local validation archive.

## Reading the snapshot

The manifest and metric fields retain the original paths. Sample dates
are test labels. They cannot support market claims. For the method and
limits see [validation](../docs/Validation.md) and the
[sample guide](../docs/WRDS_Results.md).
