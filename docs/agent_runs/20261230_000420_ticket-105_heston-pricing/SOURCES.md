# Pricing and simulation references

- The [QuantLib account of transform integration](https://hpcquantlib.wordpress.com/2020/05/17/optimized-heston-model-integration-exponentially-fitted-gauss-laguerre-quadrature-rule/)
  discusses a Black–Scholes control and the frequency dependence
  of the integral. The [derivation here](../../Heston.md#the-fourier-price)
  uses the expected integrated variance for the control.
- [NIST, Digital Library of Mathematical Functions, section 3.5](https://dlmf.nist.gov/3.5)
  describes Gauss quadrature. The code compares two rules on a
  panel. The estimate from their difference is separate from the
  bound on the omitted tail.
- Leif Andersen, [Simple and efficient simulation of the Heston
  stochastic volatility model](https://www.risk.net/journal-of-computational-finance/2160370/simple-and-efficient-simulation-of-the-heston-stochastic-volatility-model),
  gives the quadratic-exponential approach. The [stock update](../../Heston.md#the-stock-update)
  uses the martingale correction with equal endpoint weights.
- Roger Lord, Remmert Koekkoek and Dick van Dijk, [A comparison
  of biased simulation schemes for stochastic volatility models](https://repub.eur.nl/pub/18571),
  compare ways to treat negative Euler proposals.
- The [QuantLib Python package](https://pypi.org/project/QuantLib/1.42.1/)
  supplies the reference engines. The [checker](../../../python/examples/check_heston.py)
  specifies the models, rates, dates, contracts and thresholds.
  It requires no market data.
