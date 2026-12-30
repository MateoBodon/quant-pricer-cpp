# Sources for the numerical checks

- Frances Kuo and Stephen Joe supply the [Sobol direction numbers](https://web.maths.unsw.edu.au/~fkuo/sobol/).
  The first coordinate is constructed directly. Dimensions 2 through
  64 use `new-joe-kuo-6.21201`. The [distribution notice](../../../LICENSE.sobol)
  accompanies the code, native installation and Python wheel.
- [SciPy’s Sobol engine](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.qmc.Sobol.html)
  provides an independent implementation using the same direction data.
  The [comparison](../../../tests/check_sobol.py) checks the point
  order and the leading 52 bits of the direction numbers.
- [NIST, Digital Library of Mathematical Functions, equation 7.9.1](https://dlmf.nist.gov/7.9#E1)
  gives the continued fraction for the scaled complementary error
  function. The [pricing routine](../../../src/lognormal.hpp)
  uses its normal-tail form to evaluate two nearby Mills ratios.
- Carlo Acerbi and Dirk Tasche, [On the coherence of Expected
  Shortfall, equation 3.3](https://arxiv.org/pdf/cond-mat/0104295#page=7),
  give the correction for an atom at the quantile. The
  [risk tests](../../../tests/test_risk.cpp) include ties and
  fractional observations.
- [OpenMP 5.1, section 6.10](https://www.openmp.org/spec-html/5.1/openmpse67.html)
  specifies the thread limit. Microsoft lists the [environment variables
  supported by its runtime](https://learn.microsoft.com/en-us/cpp/parallel/openmp/reference/openmp-environment-variables?view=msvc-170).
  The CLI enforces a positive limit before setting the thread count.
