# A finite difference between two overflowing terms

At zero volatility a call with spot `1e308`, strike `9.5e307`, rate 2, yield 1.99 and 0.01 years remaining has two finite discounted legs. Multiplying each by its rate overflows. The previous source returned negative infinity on the review machine. The correct calendar theta is about **8.841295 × 10³⁰⁶**.

The [patch](https://github.com/MateoBodon/quant-pricer-cpp/commit/e1eefdd32fd92a37b040dff6fec37b514e90b62e) scales both rates by a common power of two before multiplying. It recovers the rounding error in the subtracted product. When both discount factors round to one, `expm1` retains the small carry term. The [worked example](../../product/DETERMINISTIC_GREEKS.md) explains where this applies. Overflow in the forward, the discounted legs or the final answer remains possible.

The original 32 ties all have equal rates. Two additional native examples construct strikes at the computed forward with different rates. They check signed calendar theta and rate sensitivity on both sides of the trade. The 480-position regression and its tolerances are unchanged.

## Separate issue in the Heston simulator

In the [exponential variance branch](https://github.com/MateoBodon/quant-pricer-cpp/blob/e1eefdd32fd92a37b040dff6fec37b514e90b62e/src/heston.cpp#L253-L263), take `0 ≤ p < u < 1` and a finite positive `beta`. Then `(1−p)/(1−u) > 1`. Its logarithm is positive. The leading minus sign produces a negative variance and the clamp maps it to zero. For instance, with `p = 0.5`, `u = 0.75` and `beta = 1` the pre-clamp value is `−log(2)`. A draw in the positive part of the mixture has disappeared.

This observation concerns one transition. It establishes neither the size nor the full cause of the historical pricing bias. The analytic Heston batch API uses a different calculation. This patch leaves both Heston implementations and earlier evidence intact. No new Heston simulation study or pricing claim is part of this review.

## Publication boundary

The logs describe local source tests. No new release, market-data result, performance benchmark or full evidence regeneration. The previous SSVI hedge failures remain separate. The current README pins a source revision because the older wheel and newer source share the same package version.
