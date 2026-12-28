# Exercise checks

The final targeted run passed all 22 tests in each of two Release
builds on macOS arm64, with OpenMP disabled and enabled. One worker
ran the checks. The installed Python extension passed four binding
tests. The two build-tree extensions and the installed extension
produced identical example output on this host.

- The exact two-step put is worth 34 with early exercise and 24 at
  expiry alone. Both command-line builds returned 34.
- A backward regression must include paths whose future exercise can
  still change. A known finite set checks the eligible rows and stops.
  Another case makes the training and fresh valuation decisions
  disagree. The training decision controls the estimate.
- Paired errors scale with currency units. Zero volatility needs no
  regression. At expiry the intrinsic payoff is exact.
- Two small recurrences check the boundary conditions. Reaching the
  iteration cap on an earlier step must remain visible even when later
  steps converge. A log grid must contain the requested spot.

A preceding full run of the same solver passed 95 FAST tests with
OpenMP. Without OpenMP, 94 passed and one thread-invariance test
skipped. All seven SLOW tests passed in each build. The targeted runs
above followed further test edits. After a final import and whitespace
cleanup in the CLI test, that test passed again in both builds.

These checks use the software's model assumptions. A valid exercise
policy can still be suboptimal. The reported standard error is not an
error bound on the true American price.

## Integration checks

The standard Release build without Python bindings passed 90 FAST checks
and all seven SLOW checks. One FAST check of thread invariance skipped.
The installed-wheel check first caught missing analytic batch input
columns and the worker budget in the README. Restoring that contract
resolved the failure. A source archive rebuilt into a wheel, and its
installed suite and additional exercise checks passed on macOS arm64.
These are local builds, with no new release or timing claim.

The plotting test compares the five marker positions and all ten
endpoints with the committed CSV. The sample checks read the four
frozen inputs under the tracked data guard. An as-of failure previously
left intermediate files under the documentation tree. Both failure
cases now run with disposable output paths. The default export test
also uses its own copy, leaving existing local exports alone.

The staged build excluded three top-level CSVs not needed for the checks.
All tracked data inputs present in the isolated checkout passed the
repository policy test. The source distribution excludes data, generated
artifacts and coverage reports. No third-party data was obtained.

The [first Windows run](https://github.com/MateoBodon/quant-pricer-cpp/actions/runs/52232329561/job/161522968560)
failed on the pricing source after the metric comparison passed. The
summary used native backslashes for paths within the repository. With
the fix, the three source paths match in a local check using both
Windows and POSIX path classes. The snapshot and protocol checks passed
on macOS with the original path assertions and numerical tolerances.

The first Windows run also found native separators in the export.
The [next run](https://github.com/MateoBodon/quant-pricer-cpp/actions/runs/52233606969/job/161526952157)
passed the snapshot and still failed on the export directory. The export
now uses the same convention. The local path check covered the directory
and all four inputs in both path styles. Absolute paths outside the
repository kept their native separators. The snapshot, as-of, export
and data policy checks passed locally.
