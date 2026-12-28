# Decision

Keep the fractional-time example beside the existing zero-volatility
diagnostic. The response being challenged was a simulated service that
rounded the maturity for only one output. The unmodified pricing extension
passed. No native pricing defect was identified on this panel.

At 1.375 days the selected long call has vega 4.330163 per unit of volatility.
Using one day gives 3.219876. The change is about 25.64%. The example was
selected after testing, from synthetic cases generated with a fixed seed.
It was chosen to illustrate scale. See the [worked example](../../product/FRACTIONAL_VEGA.md).

OpenAI Codex wrote the test, guide and review. Production code, the existing
test protocols and all published benchmark artifacts remain unchanged.
