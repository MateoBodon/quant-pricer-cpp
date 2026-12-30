# Exchange rates for the report check

The [European Central Bank](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)
publishes the US dollar value of one euro on each reporting day.
The [download](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip)
is an updated history. Select January 13, 2021 through December 31, 2025
inclusive and put the rows in chronological order. This gives 1,274 rates.
The first rate is needed to calculate the first of 250 changes before
the start of 2022.

The [calculation](COMMANDS.md#preparing-the-returns-file) converts
successive levels into simple returns, then measures losses against
rolling forecasts. The ECB supplies only the reference rates. They
are indicative and exclude the interest earned or paid on a position.
The changes and risk estimates are calculated here. The ECB describes
its [terms for reuse](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html).

## Checking the selected observations

The full archive changes when new dates arrive. To compare the
selected observations, format each row as an ISO date, a comma,
the USD value read as a decimal and a newline. The [conversion script](COMMANDS.md#preparing-the-returns-file)
prints the SHA-256 digest of those lines. The check used this digest.

```text
1568831b5b63b5df28187b8da10099b74c2abb9e3d65b45b5413b23a08f4dee9
```

If it differs, check for a revision to the data or a change in the
way the ECB writes decimal places before comparing the reports.
