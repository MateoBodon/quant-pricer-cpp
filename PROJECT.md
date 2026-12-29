# Scope of quant-pricer-cpp

<a name="quant-pricer-cpp-project-intent"></a>

<a name="project-profile"></a>

<a name="goals"></a>

<a name="non-goals"></a>

<a name="quickstart"></a>

The library prices derivatives and measures the sensitivity of model
values to their inputs. Its portfolio functions reprice European calls
and puts under changes in spot, volatility, rates, dividends and time.
The caller chooses the shocks. The calculation assigns no probability
to them and includes no order execution.

Start with the [source installation](README.md), then follow the
[portfolio example](docs/product/DERIVATIVES_SYSTEM_HUB.md) to trace
a change in value to individual positions.

<a name="architecture-and-invariants"></a>

## Numerical methods

European formulas provide reference values for simulations and
finite-difference grids. For an American option, a small tree isolates
the exercise decision. For a knock-out option, the barrier can make
a positive payoff impossible. These [numerical checks](docs/Validation.md)
separate mistakes in the contract from sampling or grid error.

The [engine guide](docs/Design.md) maps the models to the implementation.
The [C++ reference](https://mateobodon.github.io/quant-pricer-cpp/)
covers the public headers. Python calls the same library through
[pybind11](python/pybind_module.cpp).

<a name="links"></a>

<a name="current-product-state"></a>

## Distribution and evidence

The [GitHub release](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)
introduced portfolio risk and scenario analysis. Later corrections
to sensitivities, early exercise and barrier simulation require a
source build. The version string alone cannot distinguish them.

The [results guide](docs/Results.md) links each comparison to the
original inputs or measurements and explains which conclusions they
support. For a change to the library, follow the [contributor guide](CONTRIBUTING.md).
