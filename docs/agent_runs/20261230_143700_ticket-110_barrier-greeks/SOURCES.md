# Numerical references

[Giles and Carter](https://people.maths.ox.ac.uk/~gilesm/files/giles_carter.pdf)
analyze how Rannacher time stepping affects convergence of prices
and their derivatives near a nonsmooth payoff. The barrier solver
starts with implicit half steps before switching to Crank–Nicolson.

The QuantLib [analytic barrier engine](https://codebrowser.dev/quantlib/quantlib/ql/pricingengines/barrier/analyticbarrierengine.cpp.html)
provides a comparison for the image terms and rebate conventions.
Its [concentrating mesher](https://codebrowser.dev/quantlib/quantlib/ql/methods/finitedifferences/meshers/concentrating1dmesher.cpp.html)
illustrates how to vary spacing in a finite-difference grid. The
[local mesh](../../Design.md#continuous-barriers) treats the
surviving payoff interval and cash separately.

The [NIST Digital Library of Mathematical Functions](https://dlmf.nist.gov/3.5#v)
describes Gaussian quadrature. The nodes and weights for the short
interval were computed with `mpmath.gauss_quadrature(12, "legendre")`
at 80 decimal digits. The [implementation](../../../src/bs_barrier_rr.cpp)
stores the positive half of the symmetric rule.
