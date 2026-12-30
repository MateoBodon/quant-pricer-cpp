# Round-trip precision for implied volatility

A seven-day European call at 20% annual volatility loses its entire
time value when `quant_cli bs` prints 10. Passing that output to
`quant_cli iv` gives 0.0001%. With five days left and a positive
interest rate, the printed price can fall below the exercise value.
The next command then emits invalid JSON with a successful exit code.

Preserve the price through the pipe. Recover the annual volatility
where the price carries enough information. Distinguish a lower bound,
an impossible price and an interval of prices that all round to the
same quote. Let Python callers use the put when the call can no
longer retain the premium.

## Acceptance

- Exercise the actual commands for both calls and puts. Reject
  malformed numbers, invalid option types and unresolved inversions
  without a result on standard output.
- Check the at-the-money identity, call–put symmetry, small premiums
  and extreme scales against independent prices. Preserve the stricter
  resolution rule for Heston prices.
- Give the scalar, risk and scenario interfaces the same starting
  premium. An expired option must have zero change in value under a
  volatility shock, including for a fractional short position.
- Show why the change from 14 to 15 days matters in the
  [rounded-price example](../product/IMPLIED_VOLATILITY.md).
  Recompute every plotted interval from the installed extension.
- Bound the approximation error for the [normal tail](../product/NORMAL_TAIL.md)
  separately from floating-point evaluation and inversion.
  Leave the historical validation reports and release timings intact.
