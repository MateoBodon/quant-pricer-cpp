# Local test record

- The v0.4.0 library failed all four new native regressions. The revision
  passed all 16 selected Black-Scholes and portfolio tests, including Mills
  bounds for C++ put deltas at d1 of 9, 12 and 20. Large-input cases cover
  strike, spot, equal carry and a finite half-slope at the exercise boundary.
- An earlier FAST run let the QuantLib script write its bucket summary and
  distribution plot to default paths. The plot changed. The original bytes
  were restored and the protocol guard now redirects and checks both outputs
  in its temporary directory.
- The revised Release build without OpenMP passed 73 FAST checks and skipped
  the OpenMP RNG test. A separate clean OpenMP build passed all 74 FAST
  checks without skips. Tracked artifacts were unchanged after both runs.
- The installed local wheel passed the portfolio example, wheel contract,
  large-strike smoke test and 480-position diagnostic. The existing QuantLib
  test covered 60 positive-volatility positions and 72 scenario cells. Its
  zero shock was exact and 32 concurrent runs returned identical scenario
  arrays by numerical equality. The comparison does not distinguish signed zero.
- All runs used one host. Hosted cross-platform CI, the official release
  artifact pipeline and live market tests are outside this regression.
  The release version and benchmark claims are unchanged.
