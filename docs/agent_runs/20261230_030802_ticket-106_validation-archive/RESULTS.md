# The four-strike comparison

The largest absolute error against Black–Scholes was 0.00754518 for
Monte Carlo and 0.00058701 for finite differences. The maxima occur
at different strikes. On this run every Monte Carlo error was smaller
than one reported standard error.

GitHub interpreted the absolute value signs in the original overview
as table separators and displayed only `max`. The
[guide](../../ValidationHighlights.md) gives each strike a row and
links to the intact detail table. The generator puts one method per
row in the new summary.

The revised report distinguishes the January checks from a new run.
It explains why the sampling ratios repeat across projected budgets.
An absent source label no longer identifies a file as sample data.
A failed comparison stops the command before either report or the
manifest changes.

The original calculations, stored results and January report remain
unchanged. Codex checked the comparisons and revised the report,
documentation and regression tests.
