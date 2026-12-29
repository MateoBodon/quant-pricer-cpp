# The stock adjustment changed the knock-out payoff

An unconditional adjustment with mean zero can acquire a nonzero mean
on paths that survive a barrier. In the [illustrated contract](../../Validation.md#knock-out-calls-and-the-stock-control)
it turned the surviving call payoff into a put. The earlier default
gave 0.01105048. Removing the adjustment gave 4.03111514 with standard
error 0.08053190. The analytic price is 4.09879748.

The [barrier solver](../../../src/mc_barrier.cpp) now ignores the flag
for every barrier. The [header](../../../include/quant/mc_barrier.hpp)
describes the convention. The [CLI](../../../src/main.cpp) warns when
a caller requests `--cv` for barrier Monte Carlo. Two
[regressions](../../../tests/test_barrier.cpp) cover the exact zero
payoffs and the previous default. Vanilla Monte Carlo is unchanged.

## Discounting a rebate

An independent check found that an already active knock-in ignored
scheduled inputs and a knock-out rebate used the scalar rate.
Both now use the path engine’s [midpoint convention](../../Design.md).
The [rebate example](../../Validation.md#scheduled-rates-and-barrier-rebates)
compares the crossing step with the maturity date.

## Reading the portfolio results

The [portfolio guide](../../product/DERIVATIVES_SYSTEM_HUB.md) shows
why a short put contributes 654.37 to a loss of 1,186.35. The figure
uses the archived v0.4.0 timings for the scenario workload. Both paths
returned aggregate changes. The separate risk benchmark gave the batch
more outputs to compute. The original files and inputs are unchanged.

## Reproducing the examples

The [calculator](https://mateobodon.github.io/quant-pricer-cpp/docs/images/zero-volatility.html)
shows why delta can overstate a loss. It uses the zero-volatility
formula in the browser. The Python examples exercise the native library.

The quickstart no longer launches a calibration against the first local
file it finds. The optional `--diagnose-calibration` check exposes a
negative price from the standalone script without fitting parameters
or writing reports. See [known issues](../../../project_state/KNOWN_ISSUES.md)
for the remaining calibration, Asian, lookback and risk backtest limits.

OpenAI Codex implemented the correction and prepared the examples,
documentation and local checks. No historical release or benchmark
was regenerated.
