# What the test covers

Both tests passed. The signed native vega agrees with a scalar formula
and the centered slope of the same position value. The largest absolute
difference from the slopes was 1.12e−7 or less. A separate continuous-time
QuantLib check differed by less than 2.0e−13 on this host.

Rounding the maturity of the returned vega alone left the original
position values intact and triggered a discrepancy in all 48 fractional
groups. The same adapter left the rounded control panel unchanged.
The earlier unmodified 60-position and 72-scenario-cell reference passed.
The 480 deterministic rows remain a separate regression.

A check that uses prices from the same implementation can miss correlated
faults. Keep the independent checks. Do not use this panel to estimate
how often an error occurs or to certify other payloads.
