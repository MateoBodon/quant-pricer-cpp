# Sources

The [earlier barrier payoff](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/src/mc_barrier.cpp#L189-L203),
[original comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/tests/test_barrier.cpp#L30-L53)
and [benchmark inputs](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/benchmarks/bench_mc.cpp#L127-L169)
establish which configurations used the stock control. The
[numerical results](../../Results.md) link each historical finding to
its recorded data or code. The portfolio figure uses the
[seven original timings per method](../../artifacts/portfolio_risk_benchmark_v1.json).

The documentation review drew on [NumPy's array examples](https://numpy.org/doc/stable/user/basics.broadcasting.html),
[the SciPy root-finding reference](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.brentq.html),
[QuantLib's documentation](https://www.quantlib.org/docs.shtml) and
[W3C guidance for charts](https://www.w3.org/WAI/tutorials/images/complex/).
These informed the presentation of shapes, tolerances, navigation and
text alternatives. No outside code, figures or datasets were imported.
