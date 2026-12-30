# Retaining small option premiums

The Black–Scholes formula can give a positive option price even
when the two arguments of the normal distribution round to the
same number. We know their distance before we compute either
argument. Keeping that distance lets us recover the premium.

For example, take a stock worth $10^{16}$ price units, a strike
two units higher, a one-year term and no carry. At a volatility
of $2\times10^{-16}$, the call is worth about **0.16663**.
At $10^{-17}$ the two normal arguments both round to approximately
−20, but the price is still about $1.37\times10^{-91}$. These
extreme values test arithmetic. A [seven-day call](IMPLIED_VOLATILITY.md)
shows why an ordinary price rounded to cents can also lose its time value.

## Separate the time value

Write $a$ for the smaller of the discounted stock price and
discounted strike, and $b$ for the larger. Set $k=\log(b/a)$
and let $w=\sigma\sqrt{T}>0$. Define

$$
x=k/w-w/2,\quad y=x+w.
$$

The out-of-the-money price is the time value shared by the call
and put. With $\Phi$ and $\phi$ denoting the standard normal
distribution and density, it is

$$
V=a\Phi(-x)-b\Phi(-y).
$$

Because $b\phi(y)=a\phi(x)$, the two terms have a common scale.
Define the [Mills ratio](https://dlmf.nist.gov/7.8) in standard
normal units by $R(x)=\Phi(-x)/\phi(x)$. Then

$$
V=aw\phi(x)D(x,y),
$$

where $D(x,y)=(R(x)-R(y))/(y-x)$ and $D(x,x)=-R'(x)$.
We know the difference $y-x=w$ before the arguments are rounded.
The [implementation](../../src/mills.hpp) uses that width directly.

When $x<-1/4$ the two terms are well separated. It is more useful
to compute the distance from the price ceiling,

$$
a-V=a[\Phi(x)+\phi(x)R(y)].
$$

Both contributions are positive. For equal discounted amounts
the price simplifies to $a\mathrm{erf}(w/\sqrt{8})$.

## A polynomial for the ratio and its slope

Map $x\ge -1/4$ to $-1<z\le1$ by setting $B=17/4$ and
$z=8/(x+B)-1$. Approximate $R(x)$ by

$$
P(x)=(1+z)Q(z).
$$

The factor $1+z$ gives the correct order of decay at infinity.
Set $u=8/(y+B)-1$. Write $Q[z,u]$ for the divided difference
of $Q$ at $z$ and $u$. To approximate $D$, first compute

$$
H=Q(z)+(1+u)Q[z,u].
$$

The change of variable scales each difference by
$8/((x+B)(y+B))$ and reverses its sign. This gives

$$
D(x,y)\approx\frac{8H}{(x+B)(y+B)}.
$$

The following recursion evaluates $H$ without subtracting nearly
equal values. The coefficients run from constant to highest degree.

```python
q = iter(reversed(coefficients))
value, slope = next(q), 0
for c in q:
    slope = u * slope + value
    value = z * value + c
H = value + (1 + u) * slope
```

Each slope update uses the previous value. If $z=u$, the same
steps compute the derivative of the polynomial.

## Error bound for the stored coefficients

With the 32 binary64 coefficients treated as exact numbers, the
relative approximation error is **below $1.7\times10^{-16}$ for
the ratio and $4.5\times10^{-16}$ for the divided difference**.
This statement concerns the mathematical approximation. Rounding
in its evaluation, the rest of the option price and the conditioning
of the inverse are separate sources of error.

The proof uses a differential equation to check the interval between
sample points. Since $R'=xR-1$, define the residual $d=P'-xP+1$.
To write it as a polynomial in $z$, set $C=8-B-Bz$ and
$W=Q(z)+(1+z)Q'(z)$. Then

$$
d(z)=1-CQ(z)-\frac{(1+z)^2 W}{8}.
$$

Expand $d=\sum d_n T_n$ in Chebyshev polynomials. Set
$\eta=\sum |d_n|$ and $\theta=\sum n^2|d_n|$.
The bounds $|T_n|\le1$ and $|T'_n|\le n^2$ on this interval
give $|d|\le\eta$ and $|d'|\le\theta$. The derivative bound
follows by differentiating $T_n(\cos s)=\cos(ns)$, using
$|\sin(ns)|\le n|\sin s|$ and taking limits at both endpoints.

### From the residual to the error bound

Let $g_x(t)=e^{-xt-t^2/2}$ and define

$$
I_j(x)=\int_0^\infty t^j g_x(t) \mathrm{d}t.
$$

A change of variable in the normal tail gives $R=I_0$ and
differentiation gives $-R'=I_1$. The error $E=P-R$ satisfies
$E'-xE=\delta(x)$, where $\delta(x)=d(z(x))$. Multiply by
$e^{-x^2/2}$ and integrate from $x$ to infinity. Both $P$ and $R$
are bounded, so the upper boundary term vanishes. Shifting the
integration variable by $x$ gives

$$
E(x)=-\int_0^\infty g_x(t)\delta(x+t)\mathrm{d}t.
$$

It follows that $|E|\le\eta R$. Since $|z'(x)|=8/(x+B)^2$ is
decreasing on this domain, differentiating the integral gives

$$
|E'|\le\eta I_1+\frac{8\theta I_0}{(x+B)^2}.
$$

The integrable function $(\eta t+\theta/2)e^{t/4-t^2/2}$
bounds the absolute derivative of the integrand on the entire
domain.

To compare the two integrals, let $m=I_2/I_1$. Integration by
parts gives $I_0=xI_1+I_2$ and $I_3=2I_1-xI_2$.
Cauchy–Schwarz now gives

$$
m^2\le I_3/I_1=2-xm\le2+m/4.
$$

Hence $m<2$ and $I_0/I_1<x+2$. Completing the square gives
$(x+B)^2-9(x+2)=(x-1/4)^2$. It follows that

$$
\frac{|E'|}{-R'}\le \eta+\frac{8}{9}\theta.
$$

Finally, integrate over $[x,y]$. The weight $-R'$ is positive,
so the same relative bound holds for the divided difference and
for the limiting case $x=y$.

## Reproduce the bound

Run the [exact check](../../tests/test_mills.py) from the repository
root with Python 3.11 or later. It reads the hexadecimal coefficients
in the [C++ header](../../src/mills.hpp), expands the residual using
rational arithmetic and compares both bounds before printing decimal
approximations.

```sh
python -IB tests/test_mills.py
build/unit_tests --gtest_filter='BlackScholes.NormalTailAndDividedDifference'
```

The second command exercises the compiled functions against separate
high-precision references. It requires the [native build](../../README.md#native-tests).

### Regenerate the coefficients

The interpolation used mpmath 1.3.0. The proof above depends only on
the stored coefficients. Changing the fitting method would leave the
same check available for a new set.

```python
from mpmath import mp

mp.dps = 85

def scaled_ratio(z):
    B = mp.mpf(17) / 4
    x = 8 / (1 + z) - B
    tail = mp.erfc(x / mp.sqrt(2))
    scale = mp.sqrt(mp.pi / 2)
    ratio = scale * mp.exp(x*x / 2)
    return ratio * tail / (1 + z)

fit = mp.chebyfit(
    scaled_ratio, [-1, 1], 32
)
for c in reversed(fit):
    print(float(c).hex())
```
