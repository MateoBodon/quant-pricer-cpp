# Report checks

The [focused tests](COMMANDS.md) ran on macOS with Python 3.12 and
the existing C++ extension. They cover input validation, forecast
timing, measured pricing error and recovery after a failed write.
No pricing kernel changed.

## Forecasts

For the [ECB rates](SOURCES.md), a separate calculation used 42-digit
decimal arithmetic and the first two moments of the prior returns.
The largest absolute difference from an exported threshold or loss
was below 4 × 10⁻¹⁸ in return units. Dated and undated files gave
the same breach flags. Limiting the file to 251 returns gave one
forecast and no independence test.

The [input checks](../../../tests/test_var_report_fast.py) cover
a repeated column, an invalid calendar, a tie and a loss that must
stay outside its own forecast window. The plot and table use the
same zero-based session index.

## Sampling and sensitivities

The [sampling test](../../../tests/test_qmc_fast.py) recomputes
each European call estimate and checks the root mean square error
against the analytic price. The [Greeks test](../../../tests/test_greeks_reliability_fast.py)
compares the endpoints of the plotted intervals with the recorded
ones. It also rejects duplicate path counts.

## Saving a report

The [file tests](../../../tests/test_heston_series_fast.py) cover
a manifest link, a changed input and an interrupted replacement.
A forced plot error in the sampling test leaves both old tables,
the figure and the manifest intact. The [benchmark test](../../../tests/test_benchmark_protocol_fast.py)
checks that a retained timing file stops the reproduction driver
before a build. A process crash between renames and simultaneous
writers remain outside these guarantees.

The [data policy](../../../tests/test_data_policy_fast.py) and
[artifact location](../../../tests/test_artifacts_root_guard_fast.py)
checks ran in a sparse checkout. The full reproduction pipeline
was outside the scope of this report comparison.
