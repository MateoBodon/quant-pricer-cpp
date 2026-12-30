# Sources for the coverage calculation

## Tests

[Paul Kupiec (1995)](https://fraser.stlouisfed.org/files/docs/publications/bog_feds/feds_1995-024.pdf)
compares a forecast breach probability with the fraction observed.
[Peter Christoffersen (1998)](https://users.ssc.wisc.edu/~behansen/718/Christoffersen1998.pdf)
compares interval forecasts using the pattern of adjacent outcomes.

[Yujian Chen’s ExactVaRTest](https://cran.r-project.org/web/packages/ExactVaRTest/vignettes/ExactVaRTest-intro.html)
describes finite distributions from a forward recursion, the
conditioning choices and the role of ties. The implementation here
counts runs. Its combined statistic follows [risk.cpp](../../../src/risk.cpp)
and includes the initial date in frequency. The first outcome is
free to vary when computing that tail.

## Exchange rates

The [European Central Bank](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)
publishes the input reference rates. The [euro study](https://github.com/MateoBodon/MateoBodon/tree/5b63f1cbd3ff3f01085e2fe29b451eed9f4ead51/guides/euro)
computes simple percentage changes in dollars per euro. It fits a
normal distribution to prior losses and counts dates above the
threshold. This analysis uses those derived counts and dates. The
ECB supplies the reference rates alone. See the
[terms for reuse](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html).

The original timing series starts on January 13, 2021 and ends
on December 31, 2025. Its first 250 changes supply the estimation
history. The scored period begins on January 3, 2022. Within that
period all reference dates enter in publication order. The separate
longer score comparison in the euro study does not enter this test.

Codex implemented the calculation, checked the historical examples
and prepared the interactive chart. No external package code or
raw observations are part of this change.
