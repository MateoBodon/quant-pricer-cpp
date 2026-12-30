# The hedge on a barrier put

An ordinary put loses value when the stock rises. An up-and-in put
can gain. Before the stock has touched the barrier, a higher price
makes the event that activates the put more likely.

Take a stock at 100, a strike of 105 and a barrier at 120. There is
one year to expiry. In the Black–Scholes model with 25% volatility,
a continuously compounded interest rate of 2% and no dividends,
a rise from 100 to 101 adds **0.1030** to the knock-in put. The
ordinary put loses **0.4881** over the same move.

[Change the stock price or the history of the barrier](https://mateobodon.github.io/quant-pricer-cpp/docs/images/barrier-put.html)

## Two ways to hold the same payoff

The knock-in pays if the stock touches 120 at any point and finishes
below 105. The knock-out pays if it finishes below 105 without ever
reaching 120. Both use continuous monitoring and neither has a rebate.

Holding one of each gives exactly the payoff of an ordinary put on
every path. Their prices, deltas and gammas must add up too. At 100,
before any hit, only the knock-in has a positive delta.

| Put | Price | Delta |
| --- | ---: | ---: |
| Knock-in | 1.176 | +0.100 |
| Knock-out | 10.444 | −0.596 |
| Ordinary | 11.620 | −0.496 |

Gamma measures how fast delta changes as the stock moves. Both
legs contribute positive gamma here. The knock-in adds 0.006069
and the knock-out adds 0.009888, giving 0.015957 for the ordinary put.

If the stock reached 120 yesterday and fell back to 100 today,
the knock-in alone is worth 11.620. Its delta is now −0.496.
The knock-out has already been cancelled.

## The positive slope

Write `P(S)` for the ordinary put price at spot `S`. For an upper
barrier `B` at or above the strike, a stock that starts below `B`
must reach the barrier and return before the knock-in can pay.
Reflecting the part of the log-price path up to its first hit gives
the [Reiner–Rubinstein price](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/src/bs_barrier_rr.cpp) in terms
of a put that starts on the other side of the barrier.

~~~text
H = B² / S
m = 2(r − q) / σ² − 1
w = (B / S)^m
V(S) = w P(H)
~~~

Here `r` is the interest rate, `q` the dividend yield and `σ` the
volatility. The factor `w` accounts for the drift in log price.
At spot 100 the reflected spot is 144 and `m` equals −0.36.

Keep the barrier fixed. As `S` rises, `H` falls, so `P(H)` grows.
The weight grows too because `m` is negative. Differentiating both
factors gives delta `Δ` and gamma `Γ`. Primes denote derivatives of
the ordinary put with respect to its own spot.

~~~text
S Δ = −w [
    m P(H) + H P′(H)
]

S² Γ = w [
    m(m + 1) P(H)
  + 2(m + 1) H P′(H)
  + H² P″(H)
]
~~~

The formula applies before the first hit. At 120 the contract
activates. Its value joins the ordinary put price continuously,
but the slope changes abruptly. The library reports the delta
of the active put at the barrier.

## Check a price and its hedge

The [earlier solver](https://github.com/MateoBodon/quant-pricer-cpp/blob/ae464992d8dd806b745986b4f89f48a367a2bf34/src/pde_barrier.cpp)
priced the knock-in at 1.17652 on a 201-node grid. That rounds to
the right cent, yet the reported delta was **−0.601929**. The code
used neighboring values from the knock-out to differentiate both
contracts. Increasing the grid from 201 to 1,601 nodes improved
the price while driving gamma from 70.2 to 1,930.

The [corrected solver](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/src/pde_barrier.cpp) computes the
knock-out value and its derivatives from the same local polynomial.
For this zero-rebate contract it subtracts each quantity from the
ordinary put. That guarantees the sums in the table, so the
[reflection calculation](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/python/examples/barrier_put.py)
checks each leg as well.

After [installing from source](https://github.com/MateoBodon/quant-pricer-cpp#run-the-corrected-source),
run the price comparison and check the values behind the chart.

```sh
python -IB python/examples/barrier_put.py
python -IB python/examples/barrier_put.py --check
```

The first command compares the formula with three grids. The second
checks the chart values against the formula and an 801-node grid.
Use `--figure` to print the SVG for the delta chart. For a case in which
the sign of gamma depends on resolution, see the
[rebate calculation](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/Validation.md#barrier-rebates-and-grid-resolution).
