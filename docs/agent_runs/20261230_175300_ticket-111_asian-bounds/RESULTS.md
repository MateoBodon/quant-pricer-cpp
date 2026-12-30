# Sampling error and the price of the average

The first 16 shifted Sobol estimates of the 64-fixing call averaged
5.112217. The distance from that mean to the calculated price was
between 2.76 and 3.35 estimated standard errors. That observation
prompted the second sample. Its mean, 5.112464, fell inside the
price range. The [figure](../../Asian.md) shows both intervals on
the same scale.

## Reference calculations

The bounds use the at-the-money contract in the
[benchmark](../../../benchmarks/bench_mc.cpp). The columns below
give the gap between the bounds in millionths of a price unit.
The last entry, 49, means a gap of about 0.000049. Grid size
counts divisions before the two extra tail cuts.

| Grid | 12 dates | 64 dates |
| ---: | ---: | ---: |
| 128 | 2,284 | 12,576 |
| 256 | 571 | 3,142 |
| 512 | 143 | 785 |
| 1,024 | 36 | 196 |
| 2,048 | 9 | 49 |

The figure uses resolution 2,048. The companion measurements for
the 12-date call use 1,024. The mean-preserving approximations bound
the expected payoff in exact arithmetic. A finite-precision check
of the total mass and first moment runs at every compression.

## C++ estimates

Both methods used 4,096 antithetic pairs per estimate. The run
used the geometric control. The original seeds were 1 through 16.
Before checking again, the follow-up fixed seeds 17 through 528
and kept all 512 outcomes for each method.

The numbers in parentheses give the estimated standard error (SE)
of each mean. To get it, divide the sample standard deviation of
the individual estimates by the square root of their count.

| First 16 runs | Mean (SE) |
| --- | ---: |
| Pseudorandom | 5.111686 (0.000411) |
| Shifted Sobol | 5.112217 (0.000084) |

| Next 512 runs | Mean (SE) |
| --- | ---: |
| Pseudorandom | 5.112599 (0.000136) |
| Shifted Sobol | 5.112464 (0.000022) |

To judge the error of a single run, compare each estimate with
the same candidate price. Vary that price within the bounds. Over the 512
later runs, the root mean square error was between 0.0030650 and
0.0030671 for pseudorandom draws and between 0.0004894 and 0.0004908
for shifted Sobol. Both methods used the same number of pairs.
The endpoints are rounded outward.

## Python estimates

The [12-fixing script](../../../scripts/qmc_vs_prng_equal_time.py)
uses 12 replicates per point by default. It draws complete paths
without the antithetic pairs or geometric control used above.
The chart takes the upper RMSE bound from the measurements CSV.

| Pseudorandom paths | RMSE range |
| ---: | ---: |
| 8,192 | 0.071820 to 0.071841 |
| 16,384 | 0.068126 to 0.068143 |

The sample deviation increased slightly while the error decreased.
The means moved from 5.337907 to 5.346987, closer to the reference
near 5.37809. This pair illustrates the difference between the
two measures. The complete [command](../../Results.md#measuring-pricing-error)
retains all six path counts, both methods and both contracts.

The historical projections and v0.4.0 release files are unchanged.
Codex implemented the independent price calculation, ran the
comparisons and prepared the figure and guide.
