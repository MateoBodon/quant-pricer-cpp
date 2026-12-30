# Mathematical sources

[Fusai, Marazzina and Marena (2011)](https://doi.org/10.1137/09076115X)
write the sum of future observations as a nested product in
section 3.2 of *Pricing Discretely Monitored Asian Options by
Maturity Randomization*. The [price check](../../Asian.md) uses
that recursion for fixed, equally spaced dates. The maturity
stays fixed.

[Jourdain and Pagès](https://arxiv.org/abs/1910.00799) discuss
discrete approximations and convex order. The price check uses
the conditional mean, the chord of a convex function and a
separate allowance for the unbounded upper interval. Its proof
specializes those inequalities to the normalized sum.

The inputs come from the repository's
[C++ benchmark](../../../benchmarks/bench_mc.cpp) and
[Python comparison](../../../scripts/qmc_vs_prng_equal_time.py).
The figure shows model calculations. The Sobol direction numbers
retain their [original license](../../../LICENSE.sobol).
