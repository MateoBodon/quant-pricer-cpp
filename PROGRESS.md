# Progress Log

## 2026-12-30

[Ticket 112](docs/tickets/ticket-112_exact-coverage.md) compares
the 5% frequency test with the probability that a correct model
will fail it. The [euro study](docs/Coverage.md) separates a
high breach count from the timing of those breaches. It also
reports a follow-up prompted by the concentration in 2022.

[Ticket 111](docs/tickets/ticket-111_asian-bounds.md) gives the
12-date and 64-date Asian calls separate reference ranges. The
[first 16 estimates](docs/Asian.md) prompted a check
with fresh seeds. The follow-up mean fell inside the calculated
range. The report keeps the earlier projections separate from
pricing error at each measured path count.

[Ticket 110](docs/tickets/ticket-110_barrier-greeks.md) started
with two barrier puts whose prices added up correctly while their
deltas had the same sign. The [worked example](docs/product/BARRIER_PUT.md)
checks each hedge against the reflected price. Separate regressions
cover payoffs that fall between grid points, the discount to the
first hit and a missing Python parameter type.

[Ticket 109](docs/tickets/ticket-109_generated-reports.md) follows
a loss from the input row to the chart and the saved forecast.
A second check uncovered a scaling plot that survived a later
one-thread run. The benchmark writer now checks the destination
before replacing files. The reporting commands prepare their tables
and figures together so that a failed plot leaves the earlier
results intact.

[Ticket 108](docs/tickets/ticket-108_heston-series.md) addresses
a mismatch in the [Heston reports](data/README.md#fit-several-dates).
The commands now use a common set of starting points and keep
the input files, fitted parameters and dates in the same order.
A failed fit leaves the previous report available.

[Ticket 107](docs/tickets/ticket-107_implied-volatility.md) follows
a price from the command line back to implied volatility.
The [rounding example](docs/product/IMPLIED_VOLATILITY.md) compares
14 and 15 days to expiry. The [normal-tail calculation](docs/product/NORMAL_TAIL.md)
bounds the approximation error in the two terms used for small
premiums. Portfolio risk and scenario analysis now start with the
same option price. A change in volatility leaves a contract that
has already expired at its original payoff.

The [January comparison](docs/ValidationHighlights.md) gives the
pricing errors at each strike. The [report generator](scripts/generate_metrics_summary.py)
now puts the two methods on separate rows and distinguishes model
checks from measurements of simulation speed. [Ticket 106](docs/tickets/ticket-106_validation-archive.md)
also covers missing inputs and the protection of prior reports.

[Ticket 105](docs/tickets/ticket-105_heston-pricing.md) corrects
the reversed Heston call prices and the variance draw. The
[pricing comparison](docs/Results.md#heston-prices-across-strikes)
checks neighboring strikes and the [simulation](docs/Validation.md#the-size-of-a-time-step)
repeats each grid across seeds. Adding full truncation to the
existing Euler comparison closes most of the base-case gap at
64 steps. The original two-method estimates are unchanged by
adding this comparison.

The standalone [fit](data/README.md) checks parameter bounds, prices
calls and puts and retains the option side in the output. The
[run record](docs/agent_runs/20261230_000420_ticket-105_heston-pricing/RESULTS.md) gives the earlier failures,
the numerical limits and the inputs for the new checks.

## 2026-12-29

[Ticket 104](docs/tickets/ticket-104_sampling-and-risk.md) traced
almost all of a mispriced 64-step call to one pair of paths. The
[reproduction](docs/Validation.md#sobol-sampling-and-the-first-path)
compares 16 runs with a known price. Separate estimates now supply
the uncertainty for randomized Sobol pricing. The same review
corrected discrete averages, opposite shocks for lookbacks, short
maturity theta, expected shortfall and exception counts. The
[checks](docs/agent_runs/20261229_121000_ticket-104_sampling-and-risk/TESTS.md)
distinguish local measurements from the archived results. No
benchmark table or release asset was replaced.

The Windows CLI check showed that the OpenMP runtime could supply
more workers than the configured limit. The CLI now applies that
limit before requesting workers. An independent comparison also
found [a reversal in Heston call prices](docs/Results.md#heston-prices-across-strikes).
The Heston integrator needs a separate correction.

[Ticket 103](docs/tickets/ticket-103_pricing-guide.md) removed a stock
adjustment from barrier Monte Carlo. Applied only to surviving paths,
it could turn a call payoff into a put. The [pricing guide](docs/Validation.md)
reproduces the error and gives a check with an exact answer on every path.
The same review found that two barrier calculations ignored schedules.
Initial knock-ins and knock-out rebates now use the same midpoint
convention as the simulated paths.

The [portfolio example](docs/product/DERIVATIVES_SYSTEM_HUB.md) now
traces a change in book value to each option. The [interactive chart](https://mateobodon.github.io/quant-pricer-cpp/docs/images/zero-volatility.html)
compares delta with full repricing across an exercise boundary.
The [checks](docs/agent_runs/20261229_101154_ticket-103_pricing-guide/TESTS.md)
cover those examples and identify separate [numerical limits](project_state/KNOWN_ISSUES.md).
The old benchmark files remain unchanged.

## 2026-12-28

[Ticket 102](docs/tickets/ticket-102_exercise-tables.md) puts the exercise
decision beside each payoff and pairs each grid price with its signed
error in the [American exercise guide](docs/product/AMERICAN_EXERCISE.md).
The [checks](docs/agent_runs/20261228_111638_ticket-102_exercise-tables/TESTS.md)
cover the narrow layout and the unchanged numerical example.

[Ticket 101](docs/agent_runs/20261228_050028_ticket-101_american-exercise/RESULTS.md) corrects American
exercise decisions, the sampling unit and the grid boundary conditions.
A one-year put worth 25 at exercise could return zero. The rule now
checks immediate exercise before valuing it on fresh paths.
[Checks](docs/agent_runs/20261228_050028_ticket-101_american-exercise/TESTS.md) include a grid remap
that preserved the price when currency units changed.

The [guide](docs/product/AMERICAN_EXERCISE.md) gives the exact two-step
example. The [numerical records](docs/Results.md) flag the doubled Greek
intervals and a timing run with invalid prices. The plotting code now
uses the reported endpoints. Four frozen sample tables moved into
[regression inputs](data/regression/README.md). Source distributions
exclude data and generated reports. The original manifest and numerical
records describe the earlier run. The Windows build caught a path
separator mismatch in the snapshot and a separate export. Both now
record repository paths with forward slashes. The export test checks
the full path to each input.

A [follow-up to ticket-100](docs/agent_runs/20261228_004910_ticket-100_boundary-review/RESULTS.md)
handles an extreme theta cancellation, adds direct unequal-rate tie checks
and includes fractional vega in the wheel and Python-enabled FAST suites.
The [reader checks](docs/agent_runs/20261228_004910_ticket-100_boundary-review/TESTS.md)
include a fresh public checkout, a new environment and the illustrated
API guides at three widths. The existing release remains unchanged.

Older progress entries below now use generic local storage labels.

## 2026-12-27

[ticket-100](docs/tickets/ticket-100_deterministic-greeks.md) corrects deterministic
Greeks and tail cancellation. A new cash-flow regression covers 480 synthetic
positions. Independent review caught an intermediate overflow in the first
patch. The revision adds large-input tests in C++ and the installed wheel.
The positive-volatility evaluator and published artifacts remain unchanged.
[Verification](docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/RESULTS.md).

The [reader guide](docs/product/DETERMINISTIC_GREEKS.md) follows one call from price to delta. The clean build, example and [browser checks](docs/agent_runs/20261227_050318_ticket-100_reader-guide/TESTS.md) cover the corrected source on this branch.

The [fractional-day check](docs/product/FRACTIONAL_VEGA.md) complements the integer-day reference. A deliberately rounded vega fails a position-value slope test. The unmodified extension passed all 192 rows. [Test scope](docs/agent_runs/20261227_054837_ticket-100_fractional-vega/TESTS.md).

## 2026-01-26
Normalized tracking policy: moved local-only ignores into `.gitignore`, cleared `.git/info/exclude`, ensured scaffold dirs/READMEs, tracked missing agent run logs, and untracked zip bundles from the index. Run log: `docs/agent_runs/20260126_192914_ticket-00_tracking-policy-normalization/`.
gpt-bundle now outputs to `artifacts/_local/gpt_bundles/` and supports dirty-tree-safe bundling via stash wrapper with `--no-stash` override; docs note added for the scratch bundle path.

## 2025-12-20
Rebuilt the `project_state/` documentation set and generated AST-derived indices for Python modules. Added a helper generator script (`tools/project_state_generate.py`) and recorded the run under `docs/agent_runs/20251220T211115Z_project_state_rebuild/`. Bundle: `docs/gpt_bundles/project_state_20251220T211115Z_36c52c1.zip`.

Hardened artifact completeness for metrics snapshots (QL parity, benchmarks, WRDS sample) and refreshed the reproducible artifacts/validation pack via `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`. Run log: `docs/agent_runs/20251220_221500_ticket-01_artifact-completeness/`.

## 2025-12-21
Built a real-data WRDS cache for SPX (2010-01-04 → 2025-08-29 available) under `<local-cache>` and added cache support + builder script. Run log: `docs/agent_runs/20251221_003701_wrds_cache_build/`.

Documented the local WRDS raw data stash under `<local-data>`, verified panel-date coverage, and bundled the legacy local WRDS manifest (now `artifacts/_local/wrds_local/manifest_local.json`) into the validation pack. Run log: `docs/agent_runs/20251221_010900_wrds_local_data_integration/`.

Enforced explicit-only WRDS local mode, defaulted local outputs to the legacy local path (now `artifacts/_local/wrds_local/`), and regenerated the sample-only artifact bundle (with repo-relative paths) via `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`. Run log: `docs/agent_runs/20251221_202201_ticket-06_wrds-local-guardrails/`.

Generated a local WRDS artifacts bundle under the legacy local path (now `artifacts/_local/wrds_local/`) using `WRDS_LOCAL_ROOT=<local-data>` and `wrds_pipeline_dates_panel.yaml`. Run log: `docs/agent_runs/20251221_205619_ticket-06_wrds-local-bundle/`.

Completed the Ticket-06 checklist: reran `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`, `ctest --test-dir build -L FAST --output-on-failure`, and `WRDS_USE_SAMPLE=1 python -m wrds_pipeline.pipeline --fast` (via python shim), verified sample bundle labeling/no absolute paths, and generated a new GPT bundle. Run log: `docs/agent_runs/20251221_213044_ticket-06_checklist-merge/`. Bundle: `docs/gpt_bundles/20251221T213754Z_ticket-06_20251221_213044_ticket-06_checklist-merge.zip`.

Cleaned tracked `.venv` from git history, added the legacy local WRDS path to `.gitignore`, and preserved the local manifest at `artifacts/_local/wrds_local/manifest_local.json` (untracked). Run log: `docs/agent_runs/20251221_230023_ticket-06_venv-cleanup/`.

## 2025-12-22

Ran the Ticket-06 checklist: `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh` (FAST tests failed due to missing matplotlib), `ctest --test-dir build -L FAST --output-on-failure` (same failures), and `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast` (python shim required because `python` is not on PATH). Regenerated metrics/manifest artifacts, updated `project_state/CURRENT_RESULTS.md` + `project_state/KNOWN_ISSUES.md`, added `.agent/` to `.gitignore`, and added a `gpt-bundle` Makefile target. Run log: `docs/agent_runs/20251222_001445_ticket-06_checklist-final/`. Bundle: `docs/gpt_bundles/20251222T002413Z_ticket-06_20251222_001445_ticket-06_checklist-final.zip`.

Hardened `gpt-bundle` to require run log files and ticket presence, added Ticket-06b to sprint tickets, and marked the prior `ticket-06_checklist-final` bundle as FAIL due to missing run logs (process-only). Run log: `docs/agent_runs/20251222_014941_ticket-06b_bundle-integrity/`. Bundle: `docs/gpt_bundles/20251222T015729Z_ticket-06b_20251222_014941_ticket-06b_bundle-integrity.zip`.

Proved `gpt-bundle` hard-gate behavior with REQUIRED_PATHS + self-test (missing-file + missing-ticket), marked Ticket-06b FAIL, added Ticket-06c, and reverted unrelated Heston artifact churn. Run log: `docs/agent_runs/20251222_032810_ticket-06c_bundle-hardgate-tests/`. Bundle: `docs/gpt_bundles/20251222T033950Z_ticket-06c_20251222_032810_ticket-06c_bundle-hardgate-tests.zip`.

Implemented the data-policy guard (`scripts/check_data_policy.py` + FAST test), removed tracked Heston fit CSV surfaces, and sanitized WRDS sample data columns to avoid raw quote headers. Updated `project_state/KNOWN_ISSUES.md`. Run log: `docs/agent_runs/20251222_044808_ticket-07_data-policy-guard/`.

Marked Ticket-07 as **FAIL**: FAST remained red due to missing matplotlib and the sample data could bypass the guard by renaming columns. Run log: `docs/agent_runs/20251222_044808_ticket-07_data-policy-guard/`.

Completed Ticket-07b: enforced `# SYNTHETIC_DATA` markers in the data-policy guard, regenerated synthetic WRDS sample CSV (with comment-skipping loader), added `requirements-dev.txt` + CONTRIBUTING install note, and made FAST green with the sample pipeline smoke. Checklist verification (negative guard test + clean data scan) recorded. Run log: `docs/agent_runs/20251222_175224_ticket-07b_data-policy-guard-fix/`. Bundle: `docs/gpt_bundles/20251222T185123Z_ticket-07b_20251222_175224_ticket-07b_data-policy-guard-fix.zip`.

Rebuilt the `project_state/` documentation set and refreshed generated indices (`project_state/_generated/*`). Produced bundle: `docs/gpt_bundles/project_state_20251222T192635Z_5265c6d.zip`. Run log: `docs/agent_runs/20251222_142116_ticket-00_project_state_rebuild/`.

Canonicalized artifact-root usage in the FAST pipeline by routing parity/greeks/Heston series tests to temp outputs, adding `artifacts_root_guard_fast`, and enforcing canonical manifest usage in `scripts/generate_metrics_summary.py`. Regenerated sample-mode artifacts + validation pack via `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`, verified no new files under `artifacts/`, and re-ran the WRDS sample smoke. Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`, `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast`. Run log: `docs/agent_runs/20251222_204744_ticket-01_unify-artifacts/`.

## 2025-12-23

Ran a local WRDS single-date smoke using `WRDS_LOCAL_ROOT=<local-data>` with `--trade-date 2024-06-14` and `--fast`, writing outputs to the legacy local path (now `artifacts/_local/wrds_local/`). Run log: `docs/agent_runs/20251223_030719_ticket-01_wrds-local-smoke/`.

Documented canonical-manifest handling for local WRDS runs in `project_state/KNOWN_ISSUES.md`. Run log: `docs/agent_runs/20251223_044441_ticket-01_wrds-manifest-note/`.

Finalized ticket-01 by merging `codex/ticket-01-unify-artifacts` into `main` and generating the GPT bundle `docs/gpt_bundles/20251223T054424Z_ticket-01_20251223_054210_ticket-01_finalize.zip`. Run log: `docs/agent_runs/20251223_054210_ticket-01_finalize/`.

Hardened `gpt-bundle` to fail on empty run logs (min-size check) and to include base commit diffs + commit lists in bundles, marked ticket-01 FAIL in the sprint list, added ticket-01b, and updated CHANGELOG. Regenerated the ticket-01 bundle using `BASE_SHA=cf1d770d18d26b8db15c0638c692ac50f5f2747e` and the implementation run log, and generated the ticket-01b bundle for this run. Tests: `python3 -m compileall scripts/gpt_bundle.py`; `make gpt-bundle TICKET=ticket-01b RUN_NAME=_gpt_bundle_emptytest_20251223_062606` (expected fail on empty run logs). Run log: `docs/agent_runs/20251223_062006_ticket-01b_bundle-integrity/`. Bundles: `docs/gpt_bundles/20251223T063041Z_ticket-01_20251222_204744_ticket-01_unify-artifacts.zip`, `docs/gpt_bundles/20251223T063041Z_ticket-01b_20251223_062006_ticket-01b_bundle-integrity.zip`.

Verified the regenerated ticket-01 bundle contains the implementation run log and DIFF.patch includes scripts/tests changes; confirmed empty-run hard-gate and no secrets/raw WRDS columns in diffs/logs. Finalized the ticket-01b bundle: `docs/gpt_bundles/20251223T170537Z_ticket-01b_20251223_062006_ticket-01b_bundle-integrity.zip`. Run log: `docs/agent_runs/20251223_062006_ticket-01b_bundle-integrity/`.

Added WRDS as-of correctness hard checks (quote_date vs trade_date/next_trade_date), poison sample fixtures, and a FAST poison gate with `WRDS_SAMPLE_PATH` override. Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast`. Run log: `docs/agent_runs/20251223_183500_ticket-02_wrds-asof-checks/`.

Canonicalized the WRDS panel config to `wrds_pipeline_dates_panel.yaml`, added explicit `panel_id` + dateset hash provenance, and removed the legacy `wrds_pipeline/dateset.yaml`. Panel id is logged on dateset runs and stored in `docs/artifacts/manifest.json` under `runs.wrds_dateset[].panel_id` (with `dateset_inputs`). Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast`, `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`. Run log: `docs/agent_runs/20251223_202102_ticket-03_wrds-panel-single-source/`.

Synced `project_state/CURRENT_RESULTS.md` to the latest committed metrics snapshot (generated at 2025-12-23T22:28:29.174703+00:00, manifest sha `eb8b83464526fd2f5a4a82dcfc044d488cfb1c9c`), added a FAST guard in `tests/test_metrics_snapshot_fast.py` to detect CURRENT_RESULTS drift, and enforced `gpt-bundle` META validation for `git_sha_after` commit ancestry. Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast`. Run log: `docs/agent_runs/20251223_220845_ticket-03b_current-results-sync/`.

## 2025-12-25

Frozen the synthetic validation protocol by adding committed scenario-grid and tolerance configs, wiring all headline scripts to require `--scenario-grid` + `--tolerances`, and recording protocol hashes in `docs/artifacts/manifest.json` plus the metrics snapshot. Added FAST guardrails to fail closed without protocol provenance and updated `scripts/reproduce_all.sh` to pass the canonical configs (and preserve metrics_summary for FAST tests). Updated `project_state/CONFIG_REFERENCE.md`, `project_state/CURRENT_RESULTS.md`, `project_state/KNOWN_ISSUES.md`, and `CHANGELOG.md`. Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`, `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast`. Artifacts: `docs/artifacts/manifest.json`, `docs/artifacts/metrics_summary.json`, `docs/artifacts/metrics_summary.md`, `docs/validation_pack.zip`, plus refreshed CSV/PNG outputs under `docs/artifacts/`. Run log: `docs/agent_runs/20251225_221338_ticket-04_freeze-validation-grid/`.

## 2025-12-26

Hardened `gpt-bundle` to fail on empty commit ranges (unless `--allow-empty-diff` is passed), prefer merge-parent base selection on main merge commits, and added a FAST empty-diff guard test. Regenerated the ticket-04 bundle with an explicit base and produced the ticket-04b review bundle. Tests: `python3 -m compileall scripts/gpt_bundle.py`, `python3 tests/test_gpt_bundle_empty_diff_fast.py`, `BASE_SHA=8d59bea91a2430dee879202ffce5e1529963c59f python3 scripts/gpt_bundle.py --ticket ticket-04b --run-name _gpt_bundle_empty_diff_20251226_070038 --timestamp TESTEMPTY070038Z`, `BASE_SHA=ed1afa725f908765c1b28b07fbc716127f7d0dab make gpt-bundle TICKET=ticket-04 RUN_NAME=20251225_221338_ticket-04_freeze-validation-grid`, `ctest --test-dir build -L FAST --output-on-failure` (FAST green; one skipped). Bundles: `docs/gpt_bundles/20251226T070044Z_ticket-04_20251225_221338_ticket-04_freeze-validation-grid.zip`, `docs/gpt_bundles/20251226T082814Z_ticket-04b_20251226_065320_ticket-04b_bundle-diff-repair.zip`. Run log: `docs/agent_runs/20251226_065320_ticket-04b_bundle-diff-repair/`.

Implemented ticket-05 QuantLib parity grid summary: `scripts/ql_parity.py` now emits bucket columns plus per-row abs/rel errors, a per-bucket summary CSV, and an error distribution plot; `scripts/generate_metrics_summary.py` now reports max/median/p95 for parity and enforces bucket columns. Refreshed artifacts + validation pack via `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh` (FAST + SLOW ran; MARKET skipped). Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`. Run log: missing (placeholder removed during doc cleanup).

Canonicalized default output paths for script CLIs to `docs/artifacts/` (QMC vs PRNG, parity checks, Greeks reliability, American consistency, Heston calibration/series, report), refreshed the reproducible artifacts + validation pack via `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`, and synced `project_state/CURRENT_RESULTS.md` to the latest metrics snapshot (generated at 2025-12-26T20:16:23.004584+00:00). Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`. Run log: missing (placeholder removed during doc cleanup).

## 2025-12-29

Hardened WRDS dateset provenance by requiring `panel_id` (no legacy `dataset_id`), recording data mode + date ranges in manifest entries, and wiring panel ids into per-date summaries. Updated `project_state/CONFIG_REFERENCE.md`, `project_state/KNOWN_ISSUES.md`, and `CHANGELOG.md`. Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `WRDS_USE_SAMPLE=1 python -m wrds_pipeline.pipeline --fast`, `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`. Artifacts: `docs/artifacts/manifest.json`, `docs/artifacts/metrics_summary.json`, `docs/artifacts/metrics_summary.md`, `docs/validation_pack.zip`, plus refreshed WRDS outputs under `docs/artifacts/wrds/`. Run log: `docs/agent_runs/20251229_103451_ticket-03_wrds-panel-single-source/`.

Synced `project_state/CURRENT_RESULTS.md` to the latest metrics snapshot (generated at 2025-12-29T17:49:04.557055+00:00; manifest sha `21eeba68923846a4c6015f697b741f4f22ef0f25`), expanded the FAST guard to check tri-engine/PDE/QL parity headline metrics, and hardened `gpt-bundle` to require META `git_sha_after` to match HEAD. Regenerated QL parity artifacts with the frozen protocol configs (fast) to restore required bucket columns, then refreshed the metrics snapshot. Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast`. Artifacts: `docs/artifacts/manifest.json`, `docs/artifacts/metrics_summary.json`, `docs/artifacts/metrics_summary.md`, `docs/artifacts/ql_parity/ql_parity.csv`, `docs/artifacts/ql_parity/ql_parity.png`. Run log: `docs/agent_runs/20251229_173638_ticket-03b_meta-integrity/`.

## 2025-12-30

Reviewed the ticket-04b merge checklist: confirmed gpt-bundle empty-diff guard behavior, FAST registration of `gpt_bundle_empty_diff_fast`, documented bundle paths in `PROGRESS.md`/`docs/CODEX_SPRINT_TICKETS.md`, and verified DIFF/run logs contain no secrets or raw WRDS data. Run log: `docs/agent_runs/20251230_093720_ticket-04b_merge-review/`.

Canonicalized manifest handling to avoid temp-path pollution: added `QUANT_MANIFEST_PATH` override + canonical-path scrubbing in `scripts/manifest_utils.py`, isolated FAST tests that invoke artifact scripts to write to temp manifests, added a manifest absolute-path guard to `tests/test_artifacts_root_guard_fast.py`, and made `scripts/generate_metrics_summary.py` preserve `generated_at` when the summary content is unchanged. Regenerated artifacts + validation pack via `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh` (FAST + SLOW ran; MARKET skipped) and ran `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast`. Synced `project_state/CURRENT_RESULTS.md` to the latest metrics snapshot (generated at 2025-12-30T11:10:31.082595+00:00; manifest sha `8b260859ab74faf2aff148493780e25281c9ce29`). Tests: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build -j`, `ctest --test-dir build -L FAST --output-on-failure`, `REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh`, `WRDS_USE_SAMPLE=1 python3 -m wrds_pipeline.pipeline --fast`. Run log: `docs/agent_runs/20251230_104323_ticket-01_unify-artifacts-root/`.

Added explicit `results_commit_sha` + `manifest_git_sha` fields to `project_state/CURRENT_RESULTS.md` and enforced them in `tests/test_metrics_snapshot_fast.py`; reran FAST tests. Run log: `docs/agent_runs/20251230_104323_ticket-01_unify-artifacts-root/`.

### Done
- ticket-08b: finalized docs sanity guard + runbooks/backlog; run log at `docs/agent_runs/20260125_000055_ticket-08b_finish-docs-sanity-guard/`.
- ticket-08c: landed ticket-08b docs sanity guard + runbooks/backlog/runlog cleanly; added ticket file/run log and made FAST tests pass using a local venv.
- ticket-09_refresh-metrics-ax162s: refreshed AX162-S metrics snapshot (generated_at 2026-01-25T21:13:43.226947+00:00, manifest sha 653b9e8e07364e5c682dabed5bae856a850c1136); tri-engine max|MC-BS|=0.00754518/max|PDE-BS|=0.00058701; QMC median RMSE ratio=4.76346 (asian 3.06425; call 6.46267); PDE slope=-2.0124 rmse=0.00115728; QL parity max diff=0.861583 cents; benchmarks MC paths/sec(1t)=1.27500e+07 eff@max=0.953402; WRDS median iv_rmse=0.00120828. Run log: `docs/agent_runs/20260125_205850_ticket-09_refresh-metrics-ax162s/`.
- 2026-01-25: ticket-09d_closeout-metrics-ax162s: logged closeout run, verified ticket-09 run log + GPT bundle tracking, generated review bundle, and ran FAST tests. Run log: `docs/agent_runs/20260125_234515_ticket-09d_closeout-metrics-ax162s/`.
- ticket-10_wrds-local-realdata-metrics: added WRDS real-data metrics exporter + FAST guard, updated runbook commands for sample/local AX162-S runs, and ran full repro/test pipeline. Run log: `docs/agent_runs/20260126_021900_ticket-10_wrds-local-realdata-metrics/`.
- ticket-10a_finish-wrds-exporter-tracked: tightened WRDS real-data exporter safety checks, added FAST negative guard, and de-noised unrelated artifacts. Run log: `docs/agent_runs/20260126_031500_ticket-10a_finish-wrds-exporter-tracked/`.
- ticket-10b_generate-realdata-metrics-and-resume-snippet: ran local WRDS pipeline with pyarrow + explicit local dateset, exported metrics + resume snippet under the legacy local path (now `artifacts/_local/wrds_local/wrds_local_20260126_040817`); run log at docs/agent_runs/20260126_040139_ticket-10b_generate-realdata-metrics/.
- 2026-01-26: added `pyarrow` to `requirements-dev.txt` and clarified WRDS local root + parquet dependency in `docs/RUNBOOK.md`.
- ticket-10b_finish_track_runlog_and_clean_manifest: tracked the ticket-10b run log + dateset clone, reran FAST/local WRDS export to the legacy local path (now `artifacts/_local/wrds_local/wrds_local_20260126_051959`), updated RUNBOOK guidance for AX162-S/worker_default, and generated bundle `docs/_bundles/gpt_bundle_20260126_043248_ticket-10b_finish_track_runlog_and_clean_manifest.zip`.
- ticket-10c_tracking-policy-wrds-local: routed WRDS local defaults + manifests to `artifacts/_local/wrds_local`, updated RUNBOOK/README/WRDS_Results/KNOWN_ISSUES + ticket-10b docs, moved the legacy local output folder into scratch, and kept `docs/artifacts/manifest.json` clean. Run log: `docs/agent_runs/20260126_204606_ticket-10c_tracking-policy-wrds-local/`.
- 2026-01-26: ticket-10c_tracking-policy-wrds-local finalized: removed legacy local ignore, tracked WRDS exporter + FAST test + ticket files, refreshed WRDS docs to `artifacts/_local`, ran FAST tests, and generated GPT bundle `artifacts/_local/gpt_bundles/gpt_bundle_20260126_221408_ticket-10c_tracking-policy-wrds-local.zip`.
## 2026-07-14

### Done
- Ticket-99: rebuilt the public README around the supported C++20/Python pricing surface, install/use examples, architecture, frozen validation snapshot, reproducibility, and explicit release limitations. Added a bounded evidence note for the verified Heston calibration-grid candidate without advertising it as v0.3.2 or PyPI availability. Run log: `docs/agent_runs/20260714_220933_ticket-99_portfolio-presentation/`.

## 2026-07-15 Vectorized Portfolio Risk and Stress v0.4.0

Selected the largest disjoint product gap after reviewing the consumed-model
ledger: cross-position risk rather than another SSVI/Heston/PDE/MC experiment.
Added public C++ portfolio types and installed Python `bs_portfolio_risk` and
`bs_portfolio_scenarios` APIs, exact five-factor repricing, aggregate-only
memory control, native and independent QuantLib tests, examples, v0.4.0 release
surfaces, and deterministic performance/resource receipts. The first unfused
risk batch missed its frozen 10x gate at 9.94x; fused shared analytic terms
passed without relaxing the gate. Final installed-wheel evidence: 20.18x risk,
27.92x scenario, 20.25M positions/s, 32.13M cells/s; worst independent price,
Greek, and portfolio-scenario errors were 3.91e-14, 3.40e-12, and 2.66e-13.
ASan/UBSan and installed-wheel checks passed. Full FAST: 89 passed, one existing
skip, and only the two pre-existing locked SSVI hedge failures caused by their
intentional CMake hash boundary. Implementation commit: `60c4e9da`.
