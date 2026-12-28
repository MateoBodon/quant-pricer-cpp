# ticket-100 · Exercise, carry and tail deltas

**Scope** — Correct scalar and portfolio sensitivities at zero volatility.
Keep the price formulas, positive-volatility portfolio path, expiry rule,
existing acceptance thresholds and historical release evidence unchanged.

A one-year zero-volatility call with spot 98, strike 100, rate 5% and yield
1% pays out despite spot being below strike. Its delta is about 0.99005 and
its calendar theta is about −3.78590. The v0.4.0 API returned 0 and +3.78590.

## Acceptance

- Check every column against the deterministic cash flows, with an absolute
  or relative tolerance of `1e-10`. Report exact ties separately.
- Check parity, near-zero continuity away from the kink, the right derivative
  at the kink, expiry and Mills bounds on far-tail put deltas.
- Require finite deterministic Greeks for the large-strike counterexample
  in native and installed-wheel tests. Check large spot, equal carry and a
  representable midpoint slope in native tests.
- Run the existing QuantLib evaluator and installed-wheel checks. Preserve
  the tracked artifacts even when the FAST protocol check generates plots.

See the [run record](../agent_runs/20261227_040042_ticket-100_deterministic-greeks/RESULTS.md) and
[API conventions](../product/DERIVATIVES_SYSTEM_HUB.md#api-contract).
