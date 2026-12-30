# Methods and sources

The [previous command](https://github.com/MateoBodon/quant-pricer-cpp/blob/2475fffdf065a18882c106cfd18f0e208dca243d/src/main.cpp#L431-L493)
and [solver](https://github.com/MateoBodon/quant-pricer-cpp/blob/2475fffdf065a18882c106cfd18f0e208dca243d/src/black_scholes.cpp)
give the comparison before this change.

Michael Tehranchi’s [bounds for implied volatility](https://arxiv.org/abs/1512.06812)
and the [root-finding analysis](https://arxiv.org/abs/2302.08758)
by Jaehyuk Choi, Jeonggyu Huh and Nan Su give context for using
total standard deviation and a logarithmic residual. Peter Jäckel’s
[Let’s Be Rational](https://doi.org/10.1002/wilm.10395) and
[QuantLib’s Black formula](https://codebrowser.dev/quantlib/quantlib/ql/pricingengines/blackformula.cpp.html)
are alternative treatments. The [current solver](../../../src/black_scholes.cpp)
brackets by doubling and checks the repriced premium or its distance
from the upper bound after converting back to annual units.

The NIST Digital Library of Mathematical Functions covers
[Mills’ ratio](https://dlmf.nist.gov/7.8) and
[continued fractions](https://dlmf.nist.gov/7.9). The
[calculation here](../../product/NORMAL_TAIL.md) uses the standard
normal convention. It fits a polynomial with
[mpmath’s Chebyshev approximation](https://mpmath.org/doc/1.3.0/calculus/approximation.html)
and checks the coefficients as exact binary fractions.

The examples use the pricing equations alone. The test cases and
coefficients were calculated for this implementation.
