# Pricing a Heston call

A seven-day call with a strike of 106 used to cost less here than
the same call struck at 108. The first contract pays at least as much
in every state. A finer calculation reverses the prices to
[0.004485 and 0.000202](Results.md#heston-prices-across-strikes).
The mistake matters even if an optimizer produces a good fit. It can
change the model parameters to compensate for a pricing error.

For a European call, start with the Fourier price. Compare a
[whole curve of strikes](Validation.md#heston-prices-and-simulation-error)
before fitting a surface. For a simulation, check what happens when
you shorten the time step as well as when you add paths. A simulation
can preserve the expected stock return and still misprice a call.
The payoff depends on how far the stock finishes above the strike.

## The model

The stock return has instantaneous variance $V_t$. A shock to variance can
arrive at the same time as a shock to the stock. Their correlation is
$\rho$. Under the pricing measure with continuous rate $r$ and
dividend yield $q$,

```math
\begin{aligned}
dS_t/S_t &= (r-q)\,dt+\sqrt{V_t}\,dW^S_t,\\
dV_t &= \kappa(\theta-V_t)\,dt\\
     &\quad + \sigma\sqrt{V_t}\,dW^V_t.
\end{aligned}
```

Variance starts at $v_0$ and reverts toward $\theta$ at speed
$\kappa$. The coefficient $\sigma$ sets the size of its shocks.
The pricing routines use the same convention for these
[parameters](../include/quant/heston.hpp).

## The Fourier price

Let the prepaid forward price and discounted strike be $A=S_0 e^{-qT}$ and
$B=K e^{-rT}$. Write $m=\log(A/B)$ and $X=\log(S_T/F)$, where $F$ is the
forward price $S_0\exp((r-q)T)$. Define

```math
\begin{aligned}
Q(u)&=u^2+\tfrac14,\\
\phi(z)&=E[e^{izX}],\\
I&=\int_0^T V_t\,dt,\qquad J=E[I].
\end{aligned}
```

The Python binding `heston_characteristic_fn` takes a real
frequency and uses $\log S_T$. It returns $e^{iu\log F}\phi(u)$.

If variance follows a deterministic path, Black–Scholes with total
variance $J$ gives the exact price. When variance is stochastic, use
that price as a starting point. Only the *difference* between the two
transforms needs numerical integration.

```math
\begin{aligned}
D(u)&=\phi(u-i/2)-e^{-JQ(u)/2},\\
g(u)&=\frac{\Re[e^{ium}D(u)]}{Q(u)},\\
C_H&=C_{BS}(J)-\frac{\sqrt{AB}}{\pi}
       \int_0^\infty g(u)\,du .
\end{aligned}
```

The sign follows from the payoff. Subtract the smaller of stock and
strike from the stock. The discounted minimum is
$\sqrt{AB}\exp(X/2-|X+m|/2)$. The cosine transform of $1/Q(u)$ on
the positive half-line is $\pi\exp(-|x|/2)$. Apply that identity at
$x=X+m$ to both models and subtract. See also the
[QuantLib discussion of the Black–Scholes control](https://hpcquantlib.wordpress.com/2020/05/17/optimized-heston-model-integration-exponentially-fitted-gauss-laguerre-quadrature-rule/).

### Finite intervals and the remaining tail

Near expiry, the distribution of $X$ can be very narrow. Its transform
then decays slowly. Adding nodes inside a fixed frequency range can
make successive estimates almost identical while missing a substantial
part of the integral.

The [C++ pricer](../src/heston.cpp) compares 8- and 16-point
Gauss–Legendre rules. It splits an interval if they disagree beyond
the local tolerance or the phase $um$ advances by more than $4\pi$.
The [Python calibration routine](../scripts/calibrate_heston.py)
instead increases the order and reuses the same transform across
strikes of one maturity. Both extend the frequency range until the
[tail bound](#bounds-for-the-fourier-tail) is small enough.

Agreement on a finite interval is an error estimate. The bound covers
only the omitted integral in exact arithmetic. The native solver limits
the work to 28 successive intervals, 8,192 panel evaluations and a
subdivision depth of 24. Python allows 20 intervals and at most
1,024 nodes per rule. Either can refuse an unresolved price. Slow
decay can occur at perfect correlation even when the terminal law
has a density.

## Simulating the stock and variance

Euler can make variance negative. Both Euler options use the
positive part of the current variance to calculate the next drift
and diffusion. With `--heston-euler` the next state is the positive
part of the proposal. With `--heston-full-truncation` a negative
proposal carries forward. This distinction can account for most
of the [difference in pricing error](Results.md#the-effect-of-a-negative-variance-step).
[Lord, Koekkoek and van Dijk](https://repub.eur.nl/pub/18571)
compare these treatments of the boundary.

### The variance draw

The `--heston-qe` option uses [Andersen’s quadratic-exponential
scheme](https://www.risk.net/journal-of-computational-finance/2160370/simple-and-efficient-simulation-of-the-heston-stochastic-volatility-model)
with a martingale correction and equal endpoint weights. For positive $\sigma$ and
a step of length $\Delta>0$ starting at variance $v$, write

```math
\begin{aligned}
x&=e^{-\kappa\Delta}, & b&=\theta(1-x),\\
g&=(1-x)/\kappa, & L&=\sigma^2 g.
\end{aligned}
```

Use $g=\Delta$ at $\kappa=0$. The next variance $V'$ has conditional
mean $m_v=xv+b$ and variance $s^2=L(m_v-b/2)$. For zero mean
the state stays at zero. Otherwise $\psi=s^2/m_v^2$ determines the
draw. Both branches match those two moments.

- For $\psi\le 1.5$, set $c=m_v(1-\sqrt{1-\psi/2})$. Draw a standard
  normal $Z$ and take $V'=(\sqrt{m_v-c}+\sqrt c\,Z)^2$.
- For $\psi>1.5$, draw a positive value with probability
  $p=2/(1+\psi)$. Its conditional distribution is exponential with
  mean $w=m_v/p$. The remaining probability sits at zero.

### The stock update

Let $M_v(t)=E[\exp(tV')\mid v]$. In this section $A$ is the
loading on the next variance and $W$ controls the independent shock.

```math
\begin{aligned}
W &= (1-\rho^2)\Delta/2,\\
A &= \frac{\rho}{\sigma}(1+\kappa\Delta/2)
      -\rho^2\Delta/4,\\
H &= W(v+V').
\end{aligned}
```

With an independent standard normal $Z_\perp$, the log return in
excess of carry is

```math
R=AV'-\log M_v(A)+\sqrt H Z_\perp-H/2.
```

Integrating out $Z_\perp$ leaves $\exp(AV')/M_v(A)$. Its conditional
expectation is one whenever the denominator exists. That is the
martingale correction. Merely centering $V'$ around its conditional
mean would leave the convexity of the exponential unaccounted for.

### When the simulation refuses a grid

A standard error for a call depends on a second moment. Even when
each step has a finite conditional second moment, the combination
can fail. Try two steps of a year each, zero correlation, no mean
reversion and $\sigma=1$.

```sh
build/quant_cli heston 0 0 1 0 .20 \
    100 100 0 0 2 1000 2 2025 \
    --mc --heston-qe --rng=counter --json
```

The engine rejects this grid before drawing a path. Change the
initial variance from 0.20 to 0.19 and the check passes. At 0.20
the moment calculation reaches a pole. A new seed cannot change
that boundary. The [backward calculation](#the-second-moment-over-several-steps)
below gives the exact numbers.

The check is sufficient and can reject some safe grids. It concerns
the discretized stock with ideal draws. A finite variance alone
says little about how often the simulation samples a rare payoff.
By default the code takes the sample standard deviation of the
antithetic pair averages and divides by the square root of the
number of pairs to estimate the standard error.
It excludes time-step error.

At $\sigma=0$ the engine prices with deterministic integrated
variance. At small *positive* $\sigma$ a coarse QE step can still
distort the stock variance. For example, set $v_0=\theta>0$ and
$\rho=1$. In the limit as $\sigma$ falls to zero, the per-step
log-return variance divided by $\theta\Delta$ tends to

```math
(1+\kappa\Delta/2)^2\,
\frac{1-e^{-2\kappa\Delta}}{2\kappa\Delta}.
```

This ratio is about 1.56 for $\kappa\Delta=8$. It tends to one
as the grid becomes fine. At $\kappa=0$ use the limit of one.

## The second moment over several steps

When $m_v=0$, take $V'=0$, $M_v(t)=1$ and the scale $D_v=0$.
All ratios involving $m_v$ below assume $m_v>0$.

The moment-generating function for a quadratic draw satisfies

```math
\log M_v(t)=-\tfrac12\log(1-2ct)
              +\frac{t(m_v-c)}{1-2ct}.
```

It requires $2ct<1$. For the exponential branch,

```math
M_v(t)=1-p+\frac{p}{1-wt},
\qquad wt<1.
```

Write $D_v=2c/L$ or $D_v=w/L$ according to the branch. Both tests
become $t L D_v<1$. At the first step the starting variance is
known. At all later steps the calculation needs a bound on $D_v$
that holds across possible states.

### A bound over variance states

Set $h=b/L$ and $y=m_v/L$. Then $y\ge h$ and
$\psi=(y-h/2)/y^2$ decreases for $y>h$. If the exponential
branch occurs, it ends at

```math
y_*=(1+\sqrt{1-3h})/3.
```

Here $D_v=(y+1-h/(2y))/2$ increases to $`5y_*/4`$. On the
quadratic branch,

```math
D_v=2y-2\sqrt{y^2-y/2+h/4}.
```

This branch has $y\ge 1/4$. Comparing four times the radicand
with $(2y-1/2)^2$ gives the derivative the sign of $h-1/4$.
The scale therefore has its largest value at the lower endpoint
when it decreases and approaches $1/2$ at infinity. At a switch
the quadratic scale is $`y_*`$. A common upper bound is

```math
\begin{aligned}
a_*&=\sqrt{\max(0,1-3h)},\\
D_*&=\max(1/2,5(1+a_*)/12).
\end{aligned}
```

### Carrying the bound backward

Suppose the remaining gross return has conditional second moment
bounded by a finite constant times $e^{Bv}$. Start with $B=0$ at
maturity. After integrating out the independent normal in the
current step, the new factor is

```math
\begin{aligned}
t&=2A+W+B,\\
E[e^{2R+BV'}\mid v]&=
   e^{Wv}\frac{M_v(t)}{M_v(A)^2}.
\end{aligned}
```

Check $`t L D_*<1`$ before proceeding. At large $v$, the quadratic
scale is $1/2+O(1/v)$. Consequently $\log M_v(s)=xv f(s)+O(1)$
for each argument used here, where

```math
f(s)=\frac{s}{1-Ls/2}.
```

On bounded sets of $v$ the strict test keeps both denominators
away from their poles. The remaining terms can be absorbed into
a finite constant. The new growth coefficient is

```math
B_{\rm new}=W+x\left[f(t)-2f(A)\right].
```

It stays nonnegative. With $r=LA$ and $u=L(W+B)$, the code
uses the equivalent expression

```math
\begin{aligned}
L\left[f(t)-2f(A)\right]
&=\frac{P+Q}{1-r},\\
P&=\frac{u}{1-(2r+u)/2},\\
Q&=\frac{r^2}{1-r/2}.
\end{aligned}
```

All denominators here are positive under the strict uniform
test. That test also protects $M_v(A)$, since $A$ is either
nonpositive or at most $t/2$. On reaching the first chronological
step use $`D_{v_0}`$ instead of $`D_*`$ and stop after checking the
moment. There is no need to bound growth beyond a known state.

For the two-step command, $A=0$, $L=1$ and $W=1/2$. The last
step gives $`B_{\rm new}=1/2+(1/2)/(1-1/4)=7/6`$. The first step
therefore needs $t=5/3$. The positive exponential draw has mean
$w=(1+v_0)/2=0.6$ at $v_0=0.20$, so $wt=1$.

Here the pole does imply divergence. At large intermediate variance
$v$, the last step contributes $\exp(7v/6+O(1))$ to the conditional
second moment. Integrating out the first independent stock shock
adds a factor proportional to $\exp(v/2)$. Their product cancels
the exponential decay of the density, $\exp(-5v/3)$. The integrand
stays bounded away from zero as $v$ increases. The stock's second
moment diverges, and so does the call's, since
$S_T\le K+(S_T-K)^+$.

In the other direction, the discounted stock always bounds
the discounted call from above.
The square of an antithetic average is at most the average of
the two squares. The stock bound therefore suffices for both.

In floating point, the preflight encloses the recursion with
intervals and rejects an interval that touches the pole. If the
first step might lie on either side of $\psi=1.5$, the calculation
uses $`D_*`$ to avoid a spurious pass. The implementation assumes IEEE arithmetic, gradual underflow and no reassociation.
The proof uses continuous draws. It does not establish the moment
horizon of the continuous-time Heston model.

## Bounds for the Fourier tail

Return to the normalized transform. For frequencies $u\ge U>0$
the code takes the smaller of two bounds on $|\phi(u-i/2)|$.
Write that common bound as $E_U$.
Since $1/Q(u)\le 1/u^2$, the absolute error in the remaining
integral, before the price multiplier, is at most

```math
\frac{E_U+\exp(-JQ(U)/2)}{U}.
```

### Conditioning on variance shocks

Let $Z_V=\int_0^T\sqrt{V_t}\,dW^V_t$ and define

```math
\begin{aligned}
M &= \exp(\rho Z_V-\rho^2I/2),\\
\lambda &=(1-\rho^2)Q(U).
\end{aligned}
```

Condition on the variance driver. Integrating out the other
normal gives the upper bound $E[\sqrt M\exp(-\lambda I/2)]$.
Cauchy–Schwarz and $E[M]\le 1$ reduce it to
$\sqrt{E[\exp(-\lambda I)]}$. For the square-root variance
process the Laplace loading solves

```math
\begin{aligned}
B' &= \lambda-\kappa B-\sigma^2B^2/2,\\
B(0)&=0.
\end{aligned}
```

The Laplace transform is

```math
E[e^{-\lambda I}]=
\exp\!\left(-v_0 B(T)-\kappa\theta\int_0^T B(t)\,dt\right).
```

The loading is increasing and concave, so its integral over the
life of the contract is at least $TB(T)/2$. Put $P=v_0+\kappa\theta T/2$.
This gives the first envelope $\exp(-PB(T)/2)$. For perfect
correlation $\lambda=0$ and the bound is one.

### The transform near perfect correlation

A second envelope uses the variance coefficient in the transform
itself. Let $c=0$ for the real characteristic function and $c=1/2$
for the pricing integral. For $\sigma>0$ the code expands the
discriminant before taking the square root. This avoids subtracting two large
squares when $|\rho|$ is near one.

```math
\begin{aligned}
a&=\kappa-\rho\sigma c,\\
b&=a-i\rho\sigma u,\\
Z&=a^2+\sigma^2 c(1-c)\\
 &\quad+\sigma^2(1-\rho^2)u^2,\\
Y&=\sigma u[\sigma(1-2c)-2\rho a],\\
d&=\sqrt{Z+iY}=x+iy.
\end{aligned}
```

For $u>0$ choose $x>0$. Then $|y|\le x$. For $t>0$ put
$H=d\coth(dt/2)$, $s=xt$, $j=yt$ and $r=y/x$. Two real-part
bounds control both the logarithm and the decay.

```math
\frac{\Re H}{x}
=\frac{\sinh s+r\sin(rs)}{\cosh s-\cos(rs)}
>\frac{1}{\sqrt2}.
```

For $s\le\pi$ the sine term in the numerator is nonnegative.
Bound the denominator first by $2(\cosh s-1)$ and then by
$\cosh s+1$. The resulting lower bounds are
$1/(2\tanh(s/2))$ and $\tanh(s/2)$, with the first strict.
For $s>\pi$, the quantity
$\sinh s-(\cosh s+1)/\sqrt2$ already exceeds one and increases.

The other bound is $\Re H\ge 2/t$. To see it, expand

```math
\begin{aligned}
&s\sinh s+j\sin j-2(\cosh s-\cos j)\\
&=\sum_{n\ge2}\frac{2n-2}{(2n)!}
 \left[s^{2n}-(-1)^n j^{2n}\right]\ge 0 .
\end{aligned}
```

Each summand is nonnegative because $|j|\le s$. On the half-shift,
$a\ge -x/\sqrt2$ follows from $a\ge-\sigma/2$ and
$x^2\ge a^2+\sigma^2/4$ when $a<0$. On the real contour
$a\ge0$. Thus $b+H$ and $d+H$ both lie in the open right
half-plane. The principal logarithm of their ratio stays on a
continuous branch. Writing $w_F$ for the Fourier correction inside
the logarithm gives

```math
\begin{aligned}
1+w_F&=\frac{b+H}{d+H},\\
w_F&=\frac{(b-d)(1-e^{-dt})}{2d}.
\end{aligned}
```

### A uniform rate beyond the cutoff

On the pricing contour, the negative of the variance coefficient
solves the Riccati equation

```math
\begin{aligned}
\partial_t B&= Q(u)/2-bB-\sigma^2 B^2/2,\\
B(0,u)&=0.
\end{aligned}
```

Its solution $B(t,u)=Q(u)/(b+H)$ has nonnegative real part.
On the second half of the contract,

```math
|H|\le\sqrt2\,(x+4/T),
```

because $|d|\le\sqrt2\,x$ and
$|\coth(dt/2)|\le\coth(xt/2)\le1+2/(xt)$.
The identity $2x^2=Z+\sqrt{Z^2+Y^2}$ shows that $x$ cannot
decrease with $u$, while $x/u$ and $|b|/u$ cannot increase.
For every $u\ge U$, a lower bound on $\Re B(t,u)$ over this
half of the contract is therefore

```math
\begin{aligned}
N &= \max(0,a+\max(0.7x(U),2/T)),\\
D &= \frac{|b(U)|+\sqrt2\,(x(U)+4/T)}{U},\\
L &= N/D^2 .
\end{aligned}
```

The log modulus is

```math
-v_0\Re B(T,u)-\kappa\theta\int_0^T\Re B(t,u)\,dt.
```

Discard the first half of the time integral and use the lower
bound on the second half. This gives the second envelope
$\exp(-PL)$, which remains available when the independent
stock shock vanishes.
