# Heston estimates and the order of the input files

The [earlier plotting command](https://github.com/MateoBodon/quant-pricer-cpp/blob/a90e0a8e59298ca807ebb8ba76256cae137dda3c/scripts/heston_series_plot.py)
added the file’s position to the restart seed. Reversing two files
therefore changed the estimates for a given date. The table was
sorted by date, but the run record kept the inputs in argument order.

In the [two-date check](COMMANDS.md#input-order), the difference in
the fitted volatility of variance was only about 5.4 × 10⁻⁸. The
old figure expanded that small difference to fill most of a panel.
The size of this discrepancy depends on the surface and the starting
points. It gives no upper bound for a different fit.

The revised commands reuse the same starts for each date. Reversing
the files left all five estimates unchanged. The single-date,
table and plotting commands also produced the same daily fit when
the table included an earlier date. The [guide](../../../data/README.md#reading-the-comparison)
explains how to read a parameter at a limit.

## Files left by a failed run

A failed second fit used to leave three files from the new first
fit beside the previous summary. The listed table, figure and
parameter file could therefore disagree with that summary. In a
separate test, the table command accepted its input as its output
and replaced the input before recording its digest.

With the revised commands, the failed rerun left the previous
report and manifest unchanged. The overlapping paths produced an
error before calibration. Each replacement uses a rename within
one filesystem. Readers should wait for the command to finish.
A process interruption during installation or a second writer
can still leave a mix of files.

All comparisons used local copies of the same mathematical surface.
They check the reporting tools. A series of actual estimates would
also depend on the underlying, the available contracts and the
quality of their quotes.
