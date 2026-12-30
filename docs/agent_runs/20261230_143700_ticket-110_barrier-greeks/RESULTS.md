# A correct price can conceal a reversed hedge

At a stock price of 100 the earlier solver gave the knock-in and
knock-out puts the same delta. It used the knock-out neighbors for
both slopes. For gamma it combined those neighbors with the knock-in
center, so the error grew as the mesh narrowed.

On 201 nodes the earlier solver priced the knock-in put at 1.17652.
It gave a delta of −0.601929 and a gamma of 70.2072. On 1,601 nodes
the price improved to 1.17593, but delta was still −0.596078 and
gamma had risen to 1,930.39.

On 201 nodes the revised price is 1.176174. The important change
is in the hedge. Delta is now +0.099970 and gamma is 0.006068.
The [reflection formula](../../product/BARRIER_PUT.md#the-positive-slope)
gives +0.099973 and 0.006069 respectively.

The contract has a strike of 105, a barrier of 120, continuous
monitoring, one year remaining and no rebate. The annual rate is
2%, the dividend yield is zero and volatility is 25%. The table
assumes no earlier hit. Once activated, the put has the ordinary
delta of −0.496075 at 100.

## Cash and the terminal payoff

The analytic engine overflowed on a first-hit rebate whose discounted
value is about 0.424. Combining the normal tail with the exponential
weight avoids the overflow. An independent integral checks both
the value and the curvature.

During development, concentrating the grid near a narrow surviving
payoff also moved the nodes used for cash. Changing the strike then
changed the value attributed to the same rebate. The grid now treats
that cash flow separately. The [grid discussion](../../Design.md#continuous-barriers)
explains how to check residual errors.

These are model calculations. The published wheels, portfolio
measurements and historical validation archive are unchanged.
