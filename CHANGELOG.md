# Changelog

## v0.4.0

- feat(portfolio,risk): add a public C++ vectorized vanilla portfolio engine and installed Python `bs_portfolio_risk` API with quantity-weighted price, value, delta, gamma, vega, theta, and rho surfaces.
- feat(stress): add `bs_portfolio_scenarios` for deterministic multi-factor exact repricing with spot, volatility, rate, dividend, and elapsed-time shocks; aggregate-only mode avoids the potentially large scenario-by-position allocation.
- perf(portfolio): fuse shared Black-Scholes analytic terms across price and six Greeks; the final installed-wheel Apple M3 Pro/Python 3.12 benchmark measures 20.18x risk-batch and 27.92x aggregate scenario speedups versus existing scalar binding orchestration.
- test(portfolio): add native validation/identity coverage plus independent QuantLib 1.42.1 parity across mixed call/put, carry, moneyness, volatility, maturity, long/short, and scenario cases, with deterministic concurrent replay.
- build(release): prepare the 0.4.0 wheel/source distribution and retain the installed-wheel contract, release tag gates, source distribution checks, deterministic manifest, and explicit rule that PyPI and TestPyPI availability are not asserted.
- docs(release): make portfolio risk and exact stress the README and Pages lead, publish the frozen evidence hub and benchmark visualization, and retain the broader v0.3.7 numerical and packaging story.

## Unreleased

- [Check a loss forecast](docs/Coverage.md) against the exact
  distribution of the breach count, the transition statistic and
  their combined test. The optional `scripts/coverage_exact.py`
  reads the daily report or calculates the false alarm rate for
  a given number of forecasts. The C++ tests still report the
  chi-square approximation.

- The [Asian price check](docs/Asian.md) computes
  bounds for two averaging schedules. Run `asian_samples` to see
  individual C++ estimates. The Python sampling chart now shows
  pricing error in place of dispersion. The measurements CSV keeps
  the standard deviations and adds price and error bounds.
- The [barrier solver](docs/product/BARRIER_PUT.md) now differentiates
  the correct contract and uses one price for scalar and Greek calls.
  Rebuild the extension for `BarrierPdeParams`, `barrier_pde_greeks`
  and `bs_delta_put`. The analytic and grid engines now agree on the
  timing of rebates and the treatment of a barrier hit at inception.
  The `barrier bs` and `barrier pde` commands reject malformed inputs
  and preserve double precision in printed prices.

- The [VaR report](docs/Design.md#daily-loss-forecasts) now places
  observations on their dates and can save the loss and threshold
  for each session with `--observations-csv`. Both risk commands
  reject ambiguous dates and duplicate return columns.
- Use a [fresh directory](docs/RUNBOOK.md#timing-the-native-solvers)
  for each benchmark. Reusing one could pair a new table with a plot
  from an earlier run. With `CLEAN_ARTIFACTS=0`, the reproduction
  script stops before the build if the benchmark folder is occupied.
- The [sampling comparison](docs/Results.md#measuring-pricing-error)
  now reports the European call’s root mean square pricing error
  separately from the variation across runs. The Greeks command
  rejects repeated path counts.

- The [Heston series commands](data/README.md#fit-several-dates)
  now use the same loss and starting points as a single fit.
  The plot previously defaulted to volatility loss. Pass
  `--metric vol` to keep that choice. Both commands now use seed 7
  with four starts on every date. The table command saves daily
  files under `table_runs` by default.
- The calibration commands reject overlapping paths and finish
  every fit and figure before replacing an earlier report.
  The comparison shows when an estimate reaches a fitting limit.

- `quant_cli bs` and `iv` preserve full precision for the next
  command. Both reject malformed numbers and invalid option types.
  A failed inversion exits with an error and leaves standard output
  empty. The [solver](docs/product/IMPLIED_VOLATILITY.md) accepts
  zero volatility at a distinct lower bound and resolves small
  positive premiums without a fixed annual volatility floor.
  Python now exposes `bs_iv_put` alongside `bs_iv_call`. Use the
  out-of-the-money option when the other price has rounded to its
  exercise value.

- Portfolio risk and scenario analysis use the same premium as the
  single-option functions. Scenario gains and losses now apply the
  signed quantity to the price change. A contract whose price stays
  fixed contributes zero, even with fractional holdings.

- The [validation guide](docs/ValidationHighlights.md) compares four
  strikes. New reports show both errors, explain the sampling assumptions
  and identify incomplete source labels. If a required comparison fails,
  the generator stops before replacing earlier reports.

- Reprice Heston contracts from earlier builds. The fixed integration
  rule could reverse [call prices across strikes](docs/Results.md#heston-prices-across-strikes).
  The library now bounds the Fourier tail separately. Batch failures
  raise an exception on the calling thread. Prices near a discounted
  bound can be returned even when implied volatility is unavailable.
- The QE simulation keeps positive variance draws and preserves
  the forward using Andersen’s martingale correction. It can reject
  grids where a finite second moment cannot be established.
  `--heston-full-truncation` adds an Euler comparison. The existing
  `--heston-euler` still clips each negative proposal. Supply `--mc`
  for any simulation flag. Without it, the CLI now rejects those
  flags instead of silently returning an analytic price.
- [Simulation reports](scripts/heston_qe_vs_analytic.py) now take an
  explicit `--paths` count literally and give one row per seed.
  Signed errors replace the old single-run bias fields. The summary
  gives RMSE only for repeated runs. The estimates retain warnings
  and the summary counts the runs that triggered them.
- Refit parameters from the [standalone calibration](data/README.md).
  It now checks every retained contract, includes puts, enforces
  parameter bounds and requires convergence. The plots identify
  the option sides and show which inputs entered the fit.
- [The rolling VaR report](scripts/report.py) accepts a returns CSV
  and writes a chart. The [retired PDF command](https://github.com/MateoBodon/quant-pricer-cpp/blob/2bc7c4f3be2d830a7a6443b155d2c1c8f9eb471c/scripts/report.py)
  requested an unsupported Heston flag and silently omitted failed
  prices. Use the [calibration commands](data/README.md) for option
  tables and figures.

- Reprice earlier Sobol simulations. The [first two coordinates](docs/Validation.md#sobol-sampling-and-the-first-path)
  could be identical. Fixed and seed-selected digital shifts now keep
  the first point away from the corner. For a stochastic price based
  on one net, standard error and interval endpoints are `NaN` in the
  library and `null` in CLI JSON. Estimate variation across independent shifts.
- European simulation now integrates scheduled inputs at knots and
  resolves exercise close to the strike. Calendar theta differentiates
  the discounted payoff with the draw fixed. The CLI identifies the
  samplers for price and sensitivities separately. A single PCG64
  worker now uses the same seed with or without OpenMP. Earlier
  OpenMP runs with one worker will change. Check `actual_threads`
  when the runtime can limit the number of workers.
- [Small price changes near the strike](docs/Design.md#small-price-changes-near-the-strike)
  now survive rounding in scalar and portfolio prices and in Asian,
  lookback and barrier payoffs.
- [Asian calls](docs/Design.md#asian-calls) use the selected average
  and the terminal stock for floating strikes. The geometric control
  now matches the discrete observation dates. Lookbacks use opposite
  shocks in each pair.
- [Expected shortfall](docs/Design.md#expected-shortfall) now uses
  the exact tail fraction. Recompute earlier results. Coverage tests
  take confidence, count each transition once and reject invalid
  inputs. Rebuild the Python extension before running the report.
- The [benchmark guide](docs/RUNBOOK.md#timing-and-sampling-error)
  distinguishes pairs per second, variability across seeds and error
  against a reference. The gamma diagnostic includes the full
  likelihood-ratio weight. `scripts/demo.sh` now uses a prebuilt
  executable and writes no files. It replaces the [older report
  generator](https://github.com/MateoBodon/quant-pricer-cpp/blob/99dd95b03d0c2062fcb86e4217ca16709b139a8e/scripts/demo.sh).

- Barrier Monte Carlo uses scheduled rates, yields and volatilities
  for an initial knock-in and scheduled rates through the payment
  step for a knock-out rebate. Earlier builds used scalar inputs in
  those cases. Reprice affected contracts.

- Barrier Monte Carlo now ignores `control_variate`. The barrier CLI
  warns when given `--cv`. Reprice earlier knock-outs that used the
  control. Vanilla Monte Carlo still honors the flag.
- The [portfolio guide](docs/product/DERIVATIVES_SYSTEM_HUB.md) shows
  the contribution of each position to a stress loss. The risk API
  returns a unit price, a signed position value and **five** Greeks.
  The original v0.4.0 entry miscounted the Greeks.
- The Python quickstart uses fixed Heston parameters and no longer
  starts the standalone calibration or writes reports automatically.
  That script can return [invalid prices](data/README.md).
- American options now handle expiry and zero volatility directly.
  A binomial model rejects invalid risk-neutral probabilities.
- Least-squares Monte Carlo fits and values a stopping rule on separate
  paths. `num_paths` counts simulation units **in each phase**. A unit is
  a pair when antithetics are enabled. Stochastic runs need at least two
  units. The standard error describes valuation conditional on the fit.
  Check the new inception decision, fit status and stopping counts.
- The American grid solver now checks complementarity at every time
  level, enforces endpoint conditions in the requested units and reports
  unfinished solves. Use `checked_price()` in C++. Python's `.price` raises
  for an unfinished solve. The CLI exits unsuccessfully and uses a null
  JSON price. C++ callers should rebuild against the new result types.
- Greek plots now use the reported interval endpoints on separate scales
  for different units. The CLI keeps `gamma_pathwise` as the JSON key for
  the mixed gamma estimator. Correct the method labels in the reference.
- Read the archived sample explicitly with `--frozen-regression`.
  The regression readers require four unchanged inputs. Metrics reports
  now use forward slashes for repository paths on every platform.
  Source packages exclude data, generated calculations and coverage reports.
- The API site now links to the current guides. Retire superseded plots
  and coverage pages from the current tree. The original release and its
  numerical receipts remain available.

- Prevent further deterministic theta overflow when the discounted legs
  fit individually but multiplying them by the rates does not. Add direct
  checks for nonzero carry at exact forward ties.
- Include the fractional-day vega test in the installed-wheel suite and in
  FAST builds with Python enabled. Pin both demonstrations to one checkout.

- Correct zero-volatility delta and calendar theta for European calls and puts.
  At the forward strike, sensitivities now use midpoint slopes and the
  right-hand volatility derivative. Expiry keeps the intrinsic delta convention.
- Discount deterministic cash flows before multiplying by rates and maturity
  to avoid intermediate overflow on large positions.
- Preserve small C++ scalar put deltas by evaluating the lower normal tail directly.
- Verify deterministic portfolio Greeks in the installed-wheel suite and
  keep QuantLib test output out of the tracked evidence directory.

## v0.3.7

- build(wheels): install only the `python` CMake component into Python wheels, keeping native static libraries, headers, and CMake package metadata in the separate `cpp` install component so macOS wheel repair inspects only Mach-O payloads.
- release: supersede v0.3.6 after its macOS lane exposed the mixed native/Python install payload; pricing behavior, Python 3.8 support, and accepted Heston evidence are unchanged.

## v0.3.6

- test(artifacts): make the metrics snapshot gate restore the committed summary bytes after exercising regeneration, so ordinary CTest runs cannot invalidate the later release reproducibility check.
- build(wheels): set the macOS universal2 deployment floor to 11.0, matching the documented availability of the shipped C++20 semaphore and jthread implementation.
- release: supersede v0.3.5 after its validation-pack lane exposed the tracked-artifact mutation; pricing behavior, Python 3.8 wheel support, and accepted Heston evidence are unchanged.

## v0.3.5

- build(wheels): pin cibuildwheel v3.4.1, the latest line that still builds the declared Python 3.8 surface; v4.x intentionally rejects Python 3.8 selectors, and restore the executable bit on the release reproduction entrypoint.
- release: supersede v0.3.4 after its wheel preflight exposed the action/support mismatch; pricing behavior, the manylinux_2_28 compiler baseline, and accepted Heston evidence are unchanged.

## v0.3.4

- build(wheels): move the Linux wheel baseline from manylinux2014/GCC 10 to manylinux_2_28 x86_64 so the shipped C++20 `std::counting_semaphore` implementation compiles against a conforming libstdc++; refresh cibuildwheel to v4.1.0.
- test(python): replace a sub-50 ms shared-runner timing assertion with a 512-row threaded-path parity contract; performance claims remain bound to the frozen benchmark artifacts rather than noisy CI wall-clock samples.
- build(release): validate the committed metrics snapshot before artifact regeneration, then exclude that commit-binding guard from the post-generation FAST replay; the regenerated summary still hard-fails on missing or malformed required artifacts.
- release: supersede v0.3.3 after its platform-wheel lane exposed the legacy compiler mismatch; pricing behavior and accepted Heston evidence are unchanged.

- docs(portfolio): reorganize the public README around the pricing surface, C++/Python quickstarts, architecture, frozen validation evidence, reproducibility, and explicit release boundaries
- docs(heston): add a provenance note for the verified next-release calibration-grid candidate and its bounded 14.2x compact-input measurement
- feat(protocol): freeze synthetic validation grid + tolerances; headline scripts now require `--scenario-grid` + `--tolerances` and record protocol hashes in the manifest/metrics snapshot
- feat(heston,mc): Andersen QE variance paths, deterministic counter RNG, CLI/pybind confidence intervals for MC Greeks
- ops(gpt-bundle): hard-gate empty run logs and include base commit diffs + commit lists in GPT bundles
- ops(gpt-bundle): fail on empty commit ranges unless `--allow-empty-diff`, and prefer merge-parent base on main merge commits
- ops(artifacts): default script output paths now point at `docs/artifacts/` to keep manifest entries canonical
- ops(artifacts): reproduce_all now builds full QL parity/bench/WRDS sample evidence before metrics snapshot, and metrics generation hard-fails when required artifacts are missing; validation pack is emitted at the end of the run
- ops(artifacts): enforce canonical manifest usage in metrics summaries and add a FAST guard against `artifacts/` writes (tests now emit to temp outputs)
- ops(artifacts): allow `QUANT_MANIFEST_PATH` overrides and scrub absolute external paths from the canonical manifest
- ops(artifacts): preserve metrics summary `generated_at` when the content is unchanged for stable CURRENT_RESULTS sync
- test(artifacts): isolate protocol/config guard runs to temp manifests and fail if canonical manifest contains absolute paths outside the repo
- ops(data-policy): enforce `# SYNTHETIC_DATA` markers for sample CSVs, regenerate synthetic WRDS sample data, and skip comment lines in sample loading
- dev(test): add `requirements-dev.txt` and document test dependencies (matplotlib included)
- wrds(cache): add WRDS parquet cache support and a bulk cache builder script for real-data slices
- wrds(local): document local WRDS OptionMetrics parquet stash and include a manifest in the validation bundle
- wrds(local): require explicit WRDS_LOCAL_ROOT / dateset config for local mode, keep sample artifacts as default, and scrub repo-relative paths in committed artifacts
- wrds(validity): hard-fail as-of correctness checks for calibration/OOS and add poison FAST coverage (with `WRDS_SAMPLE_PATH` override)
- wrds(panel): make `wrds_pipeline_dates_panel.yaml` the canonical panel config and log `panel_id` in WRDS provenance
- wrds(panel): require `panel_id` in dateset configs (no legacy `dataset_id`) and record data mode + date ranges in WRDS provenance
- docs(project_state): refresh project_state docs and generated indices

## v0.3.3

- feat(heston,python): add native and Python `heston_put_analytic` pricing plus `heston_calls_analytic_batch(markets, params)` and `heston_puts_analytic_batch(markets, params)` for contiguous `(n, 5)` matrices; scalar and batch puts share discounted put-call parity, with elementwise scalar parity and fail-closed input validation, and the installed module exposes native-derived `__version__` metadata.
- feat(heston,python): add broadcast batch price/implied-volatility metrics and `heston_call_metrics_grid`, returning a contiguous candidate-major `(p,m,2)` grid from compact market and parameter matrices with overflow-before-allocation guards.
- perf(python,heston): bound analytic batch execution to a process-wide four-worker budget with one worker per 32 rows; concurrent callers share the same cap and small batches stay on the caller thread.
- test(python): run one shared installed-wheel contract across cibuildwheel and pull-request CI, covering scalar analytics, batch parity, concurrency determinism, documented validation, and the quickstart.
- build(release): build and validate one source distribution, rebuild and install a wheel from it, keep internal Project OS/run material out of the archive, and merge collision-free platform wheel artifacts under one guarded TestPyPI publisher.
- build(provenance): validate the complete downloaded release set with Twine and emit a separate deterministic manifest binding artifact hashes, version, source commit, and tested runtime before any guarded upload. This is local/CI release-candidate evidence only; PyPI and TestPyPI availability are not asserted.

## v0.3.2

- feat(wrds): multi-date OptionMetrics panel (vega-weighted RMSE/MAE, OOS bps, Δ-hedged PnL) with aggregated CSV/PNG artifacts, manifest updates, and deterministic sample bundle.
- bench: refreshed Google Benchmark harness + plots (OpenMP throughput, equal-time Asian/Barrier, PDE −2 slope) and wired the data into the docs + manifest.
- docs(parity): added `scripts/ql_parity.py` to diff quant-pricer against QuantLib (vanilla/barrier/American) with published CSV/PNG + manifest entry.
- docs(pages): Pages workflow now copies `docs/artifacts/` + coverage HTML, injects `<base href='/quant-pricer-cpp/'>`, disables Jekyll, and README badges link to the live Results and coverage pages.
- build/release: bumped the project/pybind/setup versions to 0.3.2 so wheels, CMake, and docs advertise the new release.

## v0.3.1

- test(cli): added `cli_smoke_fast` to exercise every quant_cli engine under JSON output and committed the full gcovr HTML bundle so `/coverage/` on gh-pages stays live.
- chore(release): new `scripts/package_validation.py` plus a release workflow that runs `scripts/reproduce_all.sh` (sample WRDS bundle) and uploads `docs/validation_pack.zip` alongside `docs/artifacts/manifest.json`.
- build: bumped the CMake/project/python package versions to 0.3.1 so wheels + docs advertise the new release.

## v0.3.0

- feat(python): pybind bindings now expose Heston characteristic function/implied vol plus PDE + MC stats; `python/examples/quickstart.py` demonstrates the helpers.
- feat(heston): Added public `characteristic_function` and `implied_vol_call` APIs with unit tests (phi(0)=1, BS parity).
- ci(packaging): cibuildwheel workflow now builds Linux/macOS/Windows wheels and runs a smoke test; consumer CMake example builds in CI to guard install export.
- build: bumped project + Python package version to 0.3.0, documented `pip install pyquant-pricer`, and added `python/scripts/cibw_smoke.py`.

## v0.2.0

- Advanced MC: Sobol (optional Owen/digital shift) + Brownian bridge; antithetic/control variates; mixed Γ estimator
- Barriers: Reiner–Rubinstein analytics, Brownian-bridge MC crossing, absorbing-boundary PDE
- American options: PSOR (finite-difference LCP) and Longstaff–Schwartz MC with polynomial basis
- PDE: Crank–Nicolson with Rannacher start, Dirichlet/Neumann boundaries; Δ/Γ via 3‑point central, optional Θ via backward differencing
- Reproducible demo: artifacts include qmc_vs_prng_equal_time.png, pde_order_slope.png, barrier_validation.png, american_convergence.png, onepager.pdf, manifest.json
- CLI: modern flags (--sampler/--bridge/--steps/--threads/--json) with legacy positional retained
- Docs: API hosted via GitHub Pages (Doxygen); README artifacts index and usage
- Consumer example: examples/consumer-cmake with find_package support
