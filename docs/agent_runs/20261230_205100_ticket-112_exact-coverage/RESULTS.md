# Frequency and timing of euro losses

For the original 99% rolling forecast, the frequency test rejects
under either reference distribution. The adjacent-pair test gives
little evidence of first-order dependence. The
[guide](../../Coverage.md) explains the difference.

## Full history

There are 1,023 forecasts and 29 breaches. The first and last days
in every calendar year fall within the threshold. The full series
adds three transitions between days within the threshold to the
sum of the annual tables.

| Transition | Within | Above |
| --- | ---: | ---: |
| After a day within the threshold | 966 | 27 |
| After a breach | 27 | 2 |

The frequency statistic is 23.244372, the independence statistic
is 1.299264 and their sum is 24.543636. The corresponding p-values
under the finite reference laws are about 0.000001002, 0.6288
and 0.000001498.

Of all placements of 29 breaches, 44.2112% have no adjacent pair,
37.1246% have exactly one and 18.6642% have two or more. For the observed table, every arrangement except those
with exactly one pair enters the two-sided tail.

## Two different questions about dates

The frequency calculation and the diagnostic for adjacent dates
used the existing euro results. Both the annual counts and the
false alarm problem at 250 days were known before implementation.

The annual comparison came later. With 29 dates chosen uniformly
without replacement, the chance of at least 14 falling in any one
of the four calendar years is 0.0201156533. The counts are 14, 1,
9 and 5 among 257, 255, 256 and 255 dates. The years have different
lengths. A comparison confined to 2022 after selecting it as the
largest year would give a smaller probability.

This follow-up describes the concentration in the observed years.
It uses the same dates as the adjacency test. Neither statistic
establishes what caused the losses.

## Probability model

Each specified breach indicator is an independent Bernoulli trial
under the reference law. For the independence test alone, condition
on the observed count. Otherwise let the count vary. Count an
outcome when its statistic equals or exceeds the observed statistic.

The 5% frequency rule with 250 trials and a 1% breach
rate rejects on seven or more breaches under either calculation.
Only the chi-square approximation also rejects on zero. Its
rejection probability is 0.094759964 compared with 0.013701448
for the inclusive exact rule. No randomization splits a tied group.

The script compares likelihood ratios with integers. The reported
log statistics and chi-square p-values are floating-point values.
The nominal chi-square rejection region uses the 95th percentile
for one degree of freedom in ratio units. The constant is rounded
to 50 decimal places. Decimal confidence inputs can contain up to
16 places. At high precision, rounding the supplied confidence
before calculating a discrete tail can change the ordering of
otherwise tied scores.
