# Testing a 99% loss forecast

From 2022 through 2025, the euro fell further against the dollar than
the model’s 99% loss threshold on **29 of 1,023 reporting days**.
A forecast with 99% coverage would average about ten breaches.
Fourteen came in 2022 alone.

How those 29 days were distributed matters. Pick 29 reporting dates
at random and about one draw in five will include at least two pairs
of consecutive dates, as happened here. Only **one draw in fifty**
will put 14 or more in a single year. The annual totals prompted
that second comparison.

[Compare the four years](https://mateobodon.github.io/quant-pricer-cpp/docs/images/euro-coverage.html)
· [Inspect the daily forecasts](https://github.com/MateoBodon/MateoBodon/tree/5b63f1cbd3ff3f01085e2fe29b451eed9f4ead51/guides/euro)

## Losses above the threshold

The [European Central Bank](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)
publishes the dollar value of one euro. Each loss is the percentage
fall since the last reference rate. A gain counts as a negative loss.

Before each new rate, the model takes the mean of the previous
250 losses and adds about 2.326 sample standard deviations.
That gives the 99th percentile under a normal model. A loss has
to exceed the unrounded threshold to count as a breach.

| Year | Days | Breaches |
| --- | ---: | ---: |
| 2022 | 257 | 14 |
| 2023 | 255 | 1 |
| 2024 | 256 | 9 |
| 2025 | 255 | 5 |
| Total | 1,023 | 29 |

The frequency test compares the forecast with a model that fits the
breach rate to the data. The reference calculation assumes the breaches
are independent and each day has a 1% chance of a breach. Under those
assumptions, a result at least as extreme as 29 breaches in 1,023
forecasts occurs about **once in a million**. Even zero breaches would
give a smaller likelihood ratio than 29.

## Consecutive breaches and yearly totals

The first pair of breaches came on Friday, June 10, 2022 and the
following Monday. The ECB published no rate between them. The second
pair came on July 5 and 6. The other years had no consecutive breaches.

Each row groups days by whether the loss was within the threshold
or above it. The columns show what happened on the next reporting
day. All 1,022 transitions count, including three across calendar
years.

| After | Within | Above |
| --- | ---: | ---: |
| Within | 966 | 27 |
| Above | 27 | 2 |

The day after a breach, the euro crossed the threshold **2 times
in 29**. After other days it crossed **27 times in 993**. To
judge that difference, hold the total at 29 and give every
placement among the 1,023 dates equal weight.

The test looks for dependence in either direction. With these
particular counts, two groups of placements give a statistic at
least as large as the observed one.

- **18.7%** contain two or more adjacent pairs.
- **44.2%** contain no adjacent pairs at all.

Together, those groups give the **62.9%** p-value. Looking only
for an excess of adjacent pairs would give the smaller figure,
18.7%. The two-sided test also counts the absence of successive
breaches in this example.

A separate, exploratory calculation looks across years. With
the same 29 breaches, how often would **any** of the four years
contain at least 14? Just **2.01%** of placements meet that condition.
The calculation accounts for the different numbers of reporting days
in each year. Because the pattern was already visible, this comparison
cannot establish that it will persist.

## A year without a breach

Can a clean record count against a model? Consider a test of
250 **forecasts**. Here 250 is the number of outcomes we check,
regardless of how much history the model uses for each estimate.

```sh
python3 scripts/coverage_exact.py --alpha 0.99 --trials 250
```

A 5% test should flag at most 5% of histories when its assumptions
hold. The usual chi-square (χ²) approximation flags **zero**
breaches as evidence that the forecast was too cautious. Yet the
chance of getting through 250 days without a breach is 0.99 raised
to the 250th power, or **8.11%**.

| Test | Reject at | False alarms |
| --- | --- | ---: |
| χ² | 0 or 7+ | 9.48% |
| Exact | 7+ | 1.37% |

Both tests flag seven or more breaches. Adding every history with
zero breaches takes the rejection rate straight from 1.37% to
9.48%. The exact test stays below 5% because the next group of
equally extreme outcomes is too large to include.

Over 1,023 forecasts, both rules flag four or fewer breaches and
18 or more. Either way, 29 is unusually high.

## Run the test on daily forecasts

With Python 3.12, the
[calculator](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/scripts/coverage_exact.py)
uses only the standard library. To repeat the euro calculation,
save [the interactive study](https://github.com/MateoBodon/MateoBodon/blob/5b63f1cbd3ff3f01085e2fe29b451eed9f4ead51/guides/euro/losses.html)
using **Download raw file**. Open it in a browser, choose
**Breach dates** and download **Daily forecasts, 2022–25 (CSV)**.
Put `euro-daily.csv` in the repository root and run

```sh
python3 scripts/coverage_exact.py --alpha 0.99 \
  --by-year --observations-csv \
  euro-daily.csv
```

For your own series, use the daily CSV from
[report.py](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/Design.md#daily-loss-forecasts).
Give the calculator the same confidence you used to make the
forecasts. The file does not record that setting. At 99% confidence,
pass `0.99`. The implied breach rate is 1%.

Supply 2 to 2,048 scored rows in order. The calculator checks that
session numbers are consecutive, loss is minus return and the breach
flag agrees with the threshold. Dates, if present, must increase.
Check the trading or publication calendar separately for missing
observations. The daily file already excludes the estimation window.

The optional `--by-year` breakdown needs dates. It groups existing
forecasts without restarting the window in January. The full result
uses every adjacent pair, including the ones that cross years.

## Reading the three tests

The command reports a likelihood-ratio statistic and two p-values
for each test. The first p-value uses the chi-square approximation in the
[C++ routine](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/src/risk.cpp).
The second counts outcomes under the stated reference model, including
ties. These results use all 1,023 forecasts.

| Test | χ² p | Exact p |
| --- | ---: | ---: |
| Count | 1.43e−6 | 1.00e−6 |
| Pairs | 0.254 | 0.629 |
| Sum | 4.68e−6 | 1.50e−6 |

- **Count.** [Kupiec’s frequency test](https://fraser.stlouisfed.org/files/docs/publications/bog_feds/feds_1995-024.pdf)
  uses the count across all dates. The exact calculation weights each
  count by its binomial probability.
- **Pairs.** [Christoffersen’s independence test](https://users.ssc.wisc.edu/~behansen/718/Christoffersen1998.pdf)
  compares one fitted breach rate for the next date with separate
  rates after a breach and after a day within the threshold. The
  exact calculation fixes the observed count. A constant history
  gives no information about the difference between the two rates.
- **Sum.** Quant Pricer adds the frequency statistic for all dates
  to the independence statistic for adjacent pairs. Both the count
  and the placement vary under the independent 1% model. The first
  day matters here. A [conditional calculation](https://cran.r-project.org/web/packages/ExactVaRTest/vignettes/ExactVaRTest-intro.html)
  that holds the first day fixed uses one fewer observation for
  frequency and can give a different result.

The exact probabilities describe the specified model. Estimating
volatility from overlapping windows does not guarantee independent
breaches. For the size of the losses and the cost of forecasting too
high, see the [comparison of six forecasts](https://github.com/MateoBodon/MateoBodon/tree/5b63f1cbd3ff3f01085e2fe29b451eed9f4ead51/guides/euro).

## Counting the placements

The calculator avoids listing every sequence. Group histories by
the number of breaches, the first and last outcomes, and how many
uninterrupted runs of breaches they contain. Those four numbers
determine all four transition counts.

For example, the euro history starts and ends within the threshold.
The 29 breaches form 27 runs. Each run contributes one transition
into a breach and one out. That leaves two transitions between
breaches. Splitting 29 breaches into 27 nonempty runs takes 26 cuts
in 28 possible gaps. The other 994 dates form 28 nonempty runs,
with 27 cuts in 993 gaps. Multiplying the two numbers of choices
counts all histories in this group.

The code orders likelihood ratios as fractions before taking logs.
This keeps equal scores together even when different breach counts
produce the same ratio.

For the exploratory annual calculation, count the placements with
at most 13 breaches in every year and subtract them from the total.
For each way to divide 29 breaches among four years, the number
of placements is the product of the ways to choose dates in each year.

```python
from itertools import product
from math import comb, prod

days = [257, 255, 256, 255]
below = 0
for counts in product(
    range(14), repeat=4
):
    if sum(counts) != 29:
        continue
    pairs = zip(days, counts)
    below += prod(
        comb(n, hits)
        for n, hits in pairs
    )

total = comb(sum(days), 29)
p = (total - below) / total
print(f"{p:.4%}")
```

The calculation gives **2.0116%**. Every group of 29 dates counts
once, including placements in which two years each have at least
14 breaches.
