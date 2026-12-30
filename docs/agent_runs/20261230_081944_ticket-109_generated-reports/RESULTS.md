# Matching the loss on each date to its forecast

The risk report and a separate decimal calculation agreed on all
1,023 forecasts when deciding which losses exceeded the 99% threshold.
The [inputs](SOURCES.md) are changes in the European Central Bank’s
US dollar reference rate for one euro. Each forecast uses the
previous 250 changes, ending before the observation it tests.

There were 29 breaches from January 3, 2022 through December 31, 2025.
On November 6, 2024, the rate fell from 1.0897 to 1.0695 dollars per
euro. That was a 1.85% loss against a 0.82% threshold, the widest
gap in this period. The new chart identifies that day. The
[optional table](../../Design.md#daily-loss-forecasts) gives the
unrounded inputs to the comparison on each date.

## Reusing an output path

The [previous summary command](https://github.com/MateoBodon/quant-pricer-cpp/blob/f977de0fde8f8e7c52be25121e351bec252a17a5/scripts/risk_backtest.py)
accepted a returns file as its own output and replaced the returns
with JSON. The same invocation on a disposable copy now stops and
preserves the file.

A second replay used two sets of [benchmark files](../../RUNBOOK.md#timing-the-native-solvers).
The first recorded one and two threads. The second recorded one.
In the earlier version, the table changed to one thread while the
previous scaling plot stayed in place. The revised writer refused
to reuse the folder. In a fresh folder the single-thread run
produced the expected tables and no scaling plot.

The comparison used previously recorded timings to check the
reports. It makes no new speed estimate. These [regression checks](TESTS.md)
leave the published release measurements unchanged.
