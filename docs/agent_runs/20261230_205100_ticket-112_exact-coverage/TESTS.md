# Verification of the finite probabilities

## All short binary histories

[Direct likelihood tests](../../../tests/test_coverage_exact_fast.py)
enumerate every ordering from two through eight observations at
four confidence levels. They fit the mean to each sequence and
multiply probabilities one observation at a time. All 2,032 cases
agreed on the three exact tails, including histories with unused
transition rows and histories that start or end in a breach.

The first draft removed the wrong state from two transition
margins. With breach probability 0.2, the sequences `010`, `011`
and `110` must all give a combined tail of 29/125. The correction
restored that tie. The tests also verify a nearby probability
where the tie really does break.

A separate boundary case exposed a precision loss when subtracting
two large logarithms. For zero breaches in 250 trials, the
chi-square decision changes between confidence 0.9923465205317571
and 0.9923465205317574. Both decisions now agree with the direct
zero-breach calculation. The reader sees the full assumed rate.

The input checks include a loss equal to the threshold, a difference
smaller than a double can represent, missing rows, duplicates,
out-of-order and invalid dates, inconsistent flags, missing
confidence and conflicting options.

## Independent comparisons

The locally installed C++ routine agreed on the three statistics
and approximate p-values for the short histories, all four calendar
years and the continuous euro series. The largest absolute
difference in the euro statistics was below 0.00000000000004.

A second calculation appended one outcome at a time, grouping
partial sequences by their endpoints, count and number of adjacent
breaches. All reduced integer fractions matched for the full euro
history, each year and the three tied cases. This calculation used
the counts and endpoints without access to the run-counting code.

For the annual maximum, a bounded product of four polynomials and
a separate inclusion-exclusion calculation gave the same numerator
and denominator. With 29 breaches, two years can both reach 14 but
three cannot. The [four-loop enumeration](../../Coverage.md) gives
the same displayed probability.

The browser export, the table from the reporting script and a
decimal calculation agreed on all 1,023 dates and decisions.
The report rejected a previously installed extension that lacked
the current interface marker. A direct check of that extension on
the euro sequence gave the same statistics. The accepted report
used the extension built from the parent revision.

## Build and presentation

The local release build registered 156 FAST checks. Of these,
155 passed and the OpenMP thread test skipped because the build
disabled OpenMP. The data policy check passed. No release metric
or archived forecast changed.

The first mobile rendering clipped a p-value column at 320 pixels.
GitHub also gave the tables less space than the documentation site.
The revised tables use shorter headings and scientific notation to
keep both probabilities visible. The command prints the statistics
as well. The rendered guide and
chart worked at 320, 390 and 1,366 pixels. The chart checks compared
all five periods with the count distribution, including each
rejection region and the last bar’s probability. They also covered
touch input, arrow keys, browser history and reopening a selected
year.
