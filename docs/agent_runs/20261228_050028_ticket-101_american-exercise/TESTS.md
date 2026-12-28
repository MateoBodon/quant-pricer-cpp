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
