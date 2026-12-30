# Numerical and reader checks

The parent build reproduced the loss of precision on both commands.
The revised [command tests](../../../tests/test_cli_fast.py) exercise
the printed output, invalid quotes and option types. The
[native tests](../../../tests/test_black_scholes.cpp) cover the
price bounds, the at-the-money identity, a small spread at a large
price scale and tiny out-of-the-money premiums.

An initial zero-volatility check failed. It discounted the payoff
of a rounded terminal forward. The implementation now discounts
each leg before subtraction away from the forward strike. The
revised test checks that convention and the value against an
independent high-precision calculation. Earlier solver attempts
also lost an in-the-money spread when both discounted legs
rounded to the same value.

The first Release build on Apple silicon ran the FAST suite with
OpenMP disabled. Of 146 tests, 145 passed. The random-number test
for thread invariance was skipped. The
[exact coefficient check](../../../tests/test_mills.py) passed.
An independent calculation of the residual gave the same two
bounds.

The [initial hosted run](https://github.com/MateoBodon/quant-pricer-cpp/actions/runs/52698737952)
failed the same put comparison on Windows and in the Linux
coverage and sanitizer jobs. The fix shares the scalar price
function and keeps the original tolerance. The [new cases](../../../tests/test_portfolio.cpp)
also require exact starting prices and zero change for an expired
holding under a volatility shock. The local follow-up passed the
focused pricing and portfolio checks, including the comparison
with QuantLib.

The [Python checks](../../../tests/test_python_heston_analytic_binding_fast.py)
include the one-day put, a small positive implied volatility and
the stricter Heston test near zero. The installed wheel ran the
[contract suite](../../../python/scripts/cibw_test_suite.py)
and the portfolio, early exercise and price precision examples
in a fresh environment. The first check installed the previous
local wheel, which has the same version string. The corrected run
verified the installed extension against the new wheel byte for byte
before exercising the binding.

The chart covers 30 expiries at each of three price increments.
An independent decimal calculation checked the quotes and limits.
The first display rounded two exclusive upper limits to 20%.
The revised display retains an extra digit there. A separate
rounding error in the table at six days was corrected by retaining
more precision in the stored values. The browser checks compared
every selection at widths from 320 to 1,366 pixels, including
keyboard use, touch input and reloading a shared selection.
