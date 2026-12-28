"""Finite exercise decisions and a European control, via the installed binding.

Run with Python 3.12 and pyquant_pricer built from the accompanying source.
OpenAI Codex prepared these mathematical checks. No market inputs are used.
"""

from fractions import Fraction
from math import erfc, exp, isclose, isfinite, log, sqrt

import pyquant_pricer as qp


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def put(spot):
    p = qp.AmParams()
    p.type = qp.OptionType.Put
    p.spot, p.strike = spot, 125
    p.rate, p.dividend = log(1.25), 0
    p.vol, p.time = log(2), 2
    return p


def two_step_tree():
    # Match the expected stock return to the risk-free growth factor.
    growth = Fraction(5, 4)
    prob_up = (growth - Fraction(1, 2)) / (2 - Fraction(1, 2))
    check(prob_up == Fraction(1, 2), "equal branch probabilities")
    w = prob_up / growth
    dd, mixed, uu = 100, 25, 0
    expiry = w**2 * (dd + 2 * mixed + uu)
    down = max(75, w * (dd + mixed))
    up = max(0, w * (mixed + uu))
    optimal = max(25, w * (down + up))
    check((optimal - 25, optimal - expiry) == (9, 10), "exercise date premiums")
    p = put(100)
    value = qp.american_binomial(p, 2)
    check(isclose(value, optimal, rel_tol=0, abs_tol=1e-12), "two-step put")
    p.rate = 0
    # With no carry the up probability is 1/3 and waiting to expiry is optimal.
    hold = Fraction(4 * dd + 4 * mixed + uu, 9)
    check(
        isclose(qp.american_binomial(p, 2), hold, rel_tol=0, abs_tol=1e-12),
        "zero-rate put",
    )
    print(f"Two-step put with early exercise {value:g}, expiry alone {expiry}")


def initial_action(spot):
    # A bound on every possible path decides the first case. The second starts
    # at the strike, where waiting wins even if the training estimate is zero.
    p = qp.LsmcParams()
    p.base, p.num_steps = put(spot), 2
    p.num_paths, p.seed, p.antithetic = 128, 17, True
    result = qp.american_lsmc(p)
    d = result.diagnostics
    check(d.training_units == d.evaluation_units == p.num_paths, "unit counts")
    check(sum(d.exercise_counts) == 2 * p.num_paths, "individual stops")
    check(isfinite(d.wait_std_error) and d.wait_std_error >= 0, "wait error")
    cap = p.base.strike * exp(-p.base.rate * p.base.time / p.num_steps)
    for value in (d.training_continuation, d.wait_value):
        check(0 <= value <= cap + 1e-12, "discounted put cap")
    if p.base.strike - spot > cap:
        check(
            d.exercise_now and d.exercise_counts[0] == 2 * p.num_paths, "exercise now"
        )
        check((result.price, result.std_error) == (105, 0), "immediate payoff")
        print(f"At spot 20, take {result.price:g}. Waiting is worth at most {cap:g}.")
    else:
        check(spot == p.base.strike, "control must start at strike")
        check(not d.exercise_now and d.exercise_counts[0] == 0, "wait at strike")
        check(
            (result.price, result.std_error) == (d.wait_value, d.wait_std_error),
            "fresh evaluation of the waiting rule",
        )
        print(
            f"At the strike, wait. Estimated value {result.price:.6f}, "
            f"conditional standard error {result.std_error:.6f}."
        )


def european_control():
    # A call with zero dividends and nonnegative rates can wait until expiry.
    c = qp.AmParams()
    c.type = qp.OptionType.Call
    c.spot, c.strike = 95, 100
    c.rate, c.dividend, c.vol, c.time = 0.05, 0, 0.01, 1
    scale = c.vol * sqrt(c.time)
    d1 = (log(c.spot / c.strike) + c.rate * c.time) / scale + scale / 2
    d2 = d1 - scale
    exact = (
        c.spot * erfc(-d1 / sqrt(2))
        - c.strike * exp(-c.rate * c.time) * erfc(-d2 / sqrt(2))
    ) / 2
    european = qp.bs_call(c.spot, c.strike, c.rate, c.dividend, c.vol, c.time)
    check(isclose(european, exact, rel_tol=0, abs_tol=1e-12), "Black-Scholes call")
    print(f"European call value {exact:.6f}")
    p = qp.PsorParams()
    p.base, p.log_space, p.stretch = c, True, 2
    p.grid.num_time, p.grid.s_max_mult = 80, 4
    p.upper_boundary = qp.UpperBoundary.Neumann
    p.omega, p.max_iterations, p.tolerance, p.use_rannacher = 1.5, 8000, 1e-8, True
    for nodes in (81, 161, 321):
        p.grid.num_space = nodes
        r = qp.american_psor(p)
        check(
            r.converged and r.unconverged_steps == 0 and r.max_residual < p.tolerance,
            f"PSOR failed at {nodes} nodes with residual {r.max_residual:g}",
        )
        check(0 <= r.price <= c.spot, "no-dividend call bounds")
        print(f"{nodes:3} nodes   price {r.price:.6f}   error {r.price - exact:+.6f}")


if __name__ == "__main__":
    two_step_tree()
    initial_action(20)
    initial_action(125)
    european_control()
