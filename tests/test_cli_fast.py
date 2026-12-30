#!/usr/bin/env python3
"""FAST-tier smoke tests for the quant_cli front-end.

Exercises every engine (bs, iv, mc, barrier, american, pde, digital, asian,
lookback, heston, risk) to ensure argument parsing stays wired up and to boost
coverage for src/main.cpp without re-implementing the CLI in C++ tests.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable, List


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs_common(
    spot: float,
    strike: float,
    rate: float,
    dividend: float,
    sigma: float,
    time: float,
) -> tuple[float, float, float, float]:
    if time <= 0.0 or sigma <= 0.0:
        df_r = math.exp(-rate * max(time, 0.0))
        df_q = math.exp(-dividend * max(time, 0.0))
        forward_call = max(0.0, spot * df_q - strike * df_r)
        forward_put = max(0.0, strike * df_r - spot * df_q)
        return forward_call, forward_put, 0.0, 0.0
    sqrt_t = math.sqrt(time)
    d1 = (math.log(spot / strike) + (rate - dividend + 0.5 * sigma * sigma) * time) / (
        sigma * sqrt_t
    )
    d2 = d1 - sigma * sqrt_t
    df_r = math.exp(-rate * time)
    df_q = math.exp(-dividend * time)
    call = spot * df_q * _norm_cdf(d1) - strike * df_r * _norm_cdf(d2)
    put = strike * df_r * _norm_cdf(-d2) - spot * df_q * _norm_cdf(-d1)
    return call, put, d1, d2


def bs_call_price(
    spot: float, strike: float, rate: float, dividend: float, sigma: float, time: float
) -> float:
    call, _, _, _ = _bs_common(spot, strike, rate, dividend, sigma, time)
    return call


def bs_put_price(
    spot: float, strike: float, rate: float, dividend: float, sigma: float, time: float
) -> float:
    _, put, _, _ = _bs_common(spot, strike, rate, dividend, sigma, time)
    return put


def cash_or_nothing_call(
    spot: float, strike: float, rate: float, dividend: float, sigma: float, time: float
) -> float:
    _, _, _, d2 = _bs_common(spot, strike, rate, dividend, sigma, time)
    if time <= 0.0 or sigma <= 0.0:
        payoff = 1.0 if spot > strike else 0.0
        return payoff * math.exp(-rate * max(time, 0.0))
    return math.exp(-rate * time) * _norm_cdf(d2)


def run_cli_plain(cli: Path, *args: str) -> str:
    cmd = [str(cli), *args]
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    out = proc.stdout.strip()
    if not out:
        raise AssertionError(f"{' '.join(cmd)} returned empty stdout")
    return out


def run_cli_json(cli: Path, *args: str) -> Any:
    final_args = list(args)
    if "--json" not in final_args:
        final_args.append("--json")
    out = run_cli_plain(cli, *final_args)
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        sanitized = re.sub(r"\binf\b", "Infinity", out)
        return json.loads(sanitized)


def assert_close(actual: float, expected: float, tol: float, msg: str) -> None:
    if abs(actual - expected) > tol:
        raise AssertionError(f"{msg}: {actual} vs {expected} (tol={tol})")


def assert_between(value: float, low: float, high: float, msg: str) -> None:
    if not (low <= value <= high):
        raise AssertionError(f"{msg}: {value} not in [{low}, {high}]")


def smoke_lookback_contracts(cli: Path) -> None:
    one = (
        "lookback",
        "fixed",
        "call",
        "100",
        "95",
        "0",
        "0",
        ".2",
        "1",
        "64",
        "1",
        "101",
    )
    result = run_cli_json(cli, *one)
    plain = run_cli_plain(cli, *one)
    assert math.isclose(float(plain.split()[0]), result["price"], rel_tol=1e-5)
    assert result["std_error"] > 0
    radius = 1.959963984540054 * result["std_error"]
    for key, sign in (("ci_low", -1), ("ci_high", 1)):
        assert math.isclose(result[key], result["price"] + sign * radius, rel_tol=1e-12)

    # At expiry, spot is the only observation and the floating payoff is zero.
    for kind, value in (("fixed", 5), ("float", 0)):
        args = list(one)
        args[1] = kind
        args[8] = "0"
        expired = run_cli_json(cli, *args)
        assert expired["price"] == value and expired["std_error"] == 0

    for index, token in (
        (1, "other"),
        (2, "other"),
        (3, "nan"),
        (7, "-0.2"),
        (8, "-1"),
        (9, "-1"),
        (9, "0"),
        (9, "1"),
        (10, "0"),
        (11, "1.5"),
    ):
        args = list(one)
        args[index] = token
        bad = subprocess.run(
            [str(cli), *args, "--json"], capture_output=True, text=True, timeout=5
        )
        assert bad.returncode > 0 and bad.stderr and not bad.stdout, args


def smoke_american_contracts(cli: Path) -> None:
    # Parse directly so a skipped regression must emit a JSON null.
    def reject_constant(token: str) -> None:
        raise AssertionError(f"Non-finite JSON constant {token}")

    def price(*args: str) -> Any:
        raw = run_cli_plain(cli, "american", *args, "--json")
        return json.loads(raw, parse_constant=reject_constant)

    base = ("put", "100", "125", "0.22314355131420976", "0", ".01", "1")
    result = price("lsmc", *base, "16", "2", "17")
    assert result["exercise_now"] is True
    assert result["training_continuation"] < 25
    assert result["price"] == 25 and result["std_error"] == 0
    assert result["exercise_counts"] == [16, 0, 0]
    assert result["training_units"] == result["evaluation_units"] == 16
    assert result["condition_numbers"] == [None]
    assert result["fit_used"] == [False] and result["fit_status"] == ["too_few_itm"]
    assert result["antithetic"] is False
    paired = price("lsmc", *base, "16", "1", str(2**64 - 1), "1")
    assert paired["exercise_counts"] == [32, 0] and paired["antithetic"] is True
    assert paired["fit_used"] == []
    assert price("binomial", *base[:-2], "0", "1", "4")["price"] == 25
    assert price("binomial", *base[:-1], "0", "4")["price"] == 25
    assert price("psor", *base[:-1], "0", "17", "4", "3")["price"] == 25

    # One sweep per date misses tolerance on some early steps. Both output
    # modes must fail, even if the last time step meets tolerance.
    capped = "american psor call 100 100 0 0 .2 1 81 50 4 1 0 0 1.5 1 .1".split()
    for flags in ([], ["--json"]):
        proc = subprocess.run(
            [str(cli), *capped, *flags], capture_output=True, text=True
        )
        assert proc.returncode > 0 and "PSOR" in proc.stderr, proc
        if not flags:
            assert not proc.stdout, proc.stdout
            continue
        failed = json.loads(proc.stdout, parse_constant=reject_constant)
        assert failed["price"] is None and failed["converged"] is False
        assert failed["iterations"] == 50
        assert 0 < failed["unconverged_steps"] < 50
        assert math.isfinite(failed["max_residual"]) and failed["max_residual"] >= 0.1
        assert math.isfinite(failed["last_iterate"])

    for tail in (
        ("16", "2"),  # --json is never a seed
        ("-2", "2", "17"),
        ("16", "2.5", "17"),
        ("16", "2", str(2**64)),
        ("16", "2", "17", "2"),
        ("16", "2", "17", "1", "extra"),
        ("1", "2", "17"),
    ):
        bad = subprocess.run(
            [str(cli), "american", "lsmc", *base, *tail, "--json"],
            capture_output=True,
            text=True,
        )
        assert bad.returncode > 0 and bad.stderr and not bad.stdout, tail


def smoke_asian_contracts(cli: Path) -> None:
    one = (
        "asian",
        "arith",
        "fixed",
        "100",
        "100",
        "0",
        "0",
        ".2",
        "1",
        "64",
        "1",
        "17",
    )
    exact = bs_call_price(100, 100, 0, 0, 0.2, 1)
    # A complete positional call needs neither an optional flag nor a second --json.
    result = run_cli_json(cli, *one)
    assert math.isclose(result["price"], exact, rel_tol=1e-12)
    assert result["std_error"] == 0
    assert math.isclose(float(run_cli_plain(cli, *one).split()[0]), exact, rel_tol=1e-5)
    assert run_cli_json(cli, *one, "--no_cv")["std_error"] > 0

    # A deterministic rising path gives different arithmetic and geometric payoffs.
    tail = ("100", "100", str(2 * math.log(1.25)), "0", "0", "1", "4", "2", "17")
    for avg, mean in (("arith", 140.625), ("geom", math.sqrt(125 * 156.25))):
        fixed = run_cli_json(cli, "asian", avg, "fixed", *tail)
        floating = run_cli_json(cli, "asian", avg, "float", *tail)
        assert math.isclose(fixed["price"], 0.64 * (mean - 100), rel_tol=1e-12)
        assert math.isclose(floating["price"], 0.64 * (156.25 - mean), rel_tol=1e-12)

    for index, token in (
        (1, "bad"),
        (2, "bad"),
        (3, "nan"),
        (9, "-1"),
        (10, "0"),
        (11, "1.5"),
    ):
        args = list(one)
        args[index] = token
        bad = subprocess.run(
            [str(cli), *args, "--json"], capture_output=True, text=True, timeout=5
        )
        assert bad.returncode > 0 and bad.stderr and not bad.stdout, args


def smoke_pcg_workers(cli: Path) -> None:
    # Force a one-worker team even when the CLI requests four. The serial
    # build ignores the request and has a configured maximum of one.
    env = dict(os.environ, OMP_THREAD_LIMIT="1", OMP_DYNAMIC="FALSE")

    def run(contract: str, seed: int, threads: int = 1) -> dict:
        args = contract.format(seed=seed).split()
        cmd = [str(cli), *args, "--rng=pcg64", f"--threads={threads}", "--json"]
        result = json.loads(
            subprocess.check_output(cmd, env=env, stderr=subprocess.PIPE)
        )
        assert result.pop("threads") == 1
        assert result["actual_threads"] == 1
        if "--greeks" in args:
            assert result["greeks_actual_threads"] == 1
        return result

    call = "mc 100 100 0 0 .2 1 64 {seed} 1 none none 1 --greeks"
    barrier = "barrier mc call down out 100 100 95 0 0 0 .2 1 64 {seed} 1 none none 4"
    for contract in (call, barrier):
        assert run(contract, 17, 4) == run(contract, 17)

    # With one worker, zero selects the historical serial seed for each engine.
    zero = run(call, 0)
    assert zero["price"] == run(call, 0x9E3779B97F4A7C15)["price"]
    assert zero["greeks"] == run(call, 0x517CC1B727220A95)["greeks"]
    assert run(barrier, 0)["price"] == run(barrier, 0x517CC1B727220A95)["price"]

    exact = run_cli_json(cli, *"mc 100 100 0 0 0 1 64 17 1 none none 1".split())
    assert exact["actual_threads"] == 0


def smoke_sobol_contracts(cli: Path) -> None:
    vanilla = (
        "mc",
        "100",
        "100",
        "0",
        "0",
        ".2",
        "1",
        "4096",
        "17",
        "1",
        "sobol",
        "none",
        "64",
        "--no_cv",
        "--threads=1",
    )
    barrier = (
        "barrier",
        "mc",
        "call",
        "down",
        "out",
        "100",
        "100",
        "95",
        "0",
        "0",
        "0",
        ".2",
        "1",
        "4096",
        "17",
        "1",
        "sobol",
        "bb",
        "32",
        "--threads=1",
    )

    def strict(*args: str) -> dict:
        def invalid(token: str) -> None:
            raise AssertionError(f"Invalid JSON number {token}")

        return json.loads(run_cli_plain(cli, *args, "--json"), parse_constant=invalid)

    for contract in (vanilla, barrier):
        fixed = strict(*contract)
        assert fixed["digital_shift_seed"] == str(0x9E3779B97F4A7C15)
        assert fixed["control_variate"] is False
        assert 0 < fixed["price"] < 100
        assert fixed["sampler"] == fixed["rng"] == "sobol"
        assert all(fixed[field] is None for field in ("std_error", "ci_low", "ci_high"))
        note = run_cli_plain(cli, *contract, "--ci")
        assert "no confidence interval" in note and "nan" not in note.lower()
        shifted = strict(*contract, "--sampler=sobol_scrambled")
        assert shifted["digital_shift_seed"] == "17"
        assert shifted["price"] != fixed["price"] and shifted["std_error"] is None
    report = strict(*vanilla, "--greeks", "--rng=mt19937")
    assert abs(report["price"] - bs_call_price(100, 100, 0, 0, 0.2, 1)) < 0.25
    assert report["greeks_sampler"] == "prng" and report["greeks_rng"] == "pcg64"
    assert report["greeks"]["delta"]["std_error"] > 0
    prng = strict(*vanilla, "--sampler=none", "--rng=pcg64")
    assert prng["rng"] == "pcg64" and prng["std_error"] > 0
    assert "digital_shift_seed" not in prng

    for contract, index, value in (
        (vanilla, 1, "nan"),
        (vanilla, 7, "-1"),
        (vanilla, 7, "0"),
        (vanilla, 8, "1e3"),
        (vanilla, 9, "2"),
        (vanilla, 12, "65"),
        (vanilla, -1, "--threads=0"),
        (barrier, 7, "inf"),
        (barrier, 13, "-1"),
        (barrier, 15, "yes"),
        (barrier, 18, "33"),
        (barrier, -1, "--steps=2x"),
    ):
        bad = list(contract)
        bad[index] = value
        proc = subprocess.run(
            [str(cli), *bad, "--json"], capture_output=True, text=True, timeout=10
        )
        assert proc.returncode > 0 and proc.stderr and not proc.stdout, bad
    asian = [
        "asian",
        "arith",
        "fixed",
        "100",
        "100",
        "0",
        "0",
        ".2",
        "1",
        "1",
        "2",
        "17",
    ]
    proc = subprocess.run(
        [str(cli), *asian, "--json"], capture_output=True, text=True, timeout=10
    )
    assert proc.returncode > 0 and proc.stderr and not proc.stdout
    asian[-2] = "1"
    assert strict(*asian)["std_error"] == 0


def smoke_quote_inversion(cli: Path) -> None:
    # Actually hand the printed price to iv. A separately computed price
    # would miss the loss of all time value at six significant figures.
    for kind, spot, strike in (("call", "100", "90"), ("put", "90", "100")):
        for rate, days in (("0", 7), ("0.05", 5)):
            years = str(days / 365)
            legs = (spot, strike, rate, "0")
            bs = ("bs", *legs, ".2", years, kind)
            plain = run_cli_plain(cli, *bs)
            printed = json.loads(run_cli_plain(cli, *bs, "--json"))["price"]
            assert printed == float(plain)
            assert printed > 0 and math.isfinite(printed)
            args = ("iv", kind, *legs, years)
            iv = float(run_cli_plain(cli, *args, plain))
            report = json.loads(run_cli_plain(cli, *args, str(printed), "--json"))
            assert iv == report["iv"] and abs(iv - 0.2) < 1e-9, (bs, printed, iv)

    # A representable subnormal quote must survive the command boundary.
    tiny = run_cli_plain(cli, "bs", "100", "200", "0", "0", ".01845", "1", "call")
    assert 0 < float(tiny) < 1e-308
    v = run_cli_plain(cli, "iv", "call", "100", "200", "0", "0", "1", tiny)
    assert abs(float(v) - 0.01845) < 1e-12
    for command in (
        "bs 100 90 0 0 .2 1 typo",
        "bs 100 90 0 0 .2bad 1 put",
        "bs 100 90 0 0 -1 1 call",
        "bs 100 90 0 0 .2 -1 call",
        "bs 100 90 0 0 .2 1 call --json",
        "iv typo 100 100 0 0 1 5",
        "iv call 100 100 0 0 1 5bad",
        "iv put 100 100 0 0 1 nan",
        "iv put 100 100 0 0 1 1e-400",
        "iv call 100 90 .05 0 .0136986301369863 10.0616",
        "iv call 100 100 0 0 25 100",
        "iv put 100 100 0 0 0 0",
        "iv call 100 100 0 0 1 5 extra",
    ):
        proc = subprocess.run(
            [str(cli), *command.split(), "--json"], text=True, capture_output=True
        )
        assert proc.returncode > 0 and proc.stderr and not proc.stdout, command


def smoke_barrier_contracts(cli: Path) -> None:
    args = "barrier pde put up in 100 105 120 0 .02 0 .25 1 201 200 4".split()
    parts = []
    for leg in ("in", "out"):
        args[4] = leg
        z = json.loads(run_cli_plain(cli, *args, "--json"))
        assert set(z) == {"price", "delta", "gamma"}
        assert all(math.isfinite(x) for x in z.values())
        assert float(run_cli_plain(cli, *args)) == z["price"]
        parts.append(z)
    inside, outside = parts
    assert inside["delta"] > 0 > outside["delta"]
    spot, strike, r, q, vol, t = 100.0, 105.0, 0.02, 0.0, 0.25, 1.0
    _, price, d1, _ = _bs_common(spot, strike, r, q, vol, t)
    delta = _norm_cdf(d1) - 1
    gamma = math.exp(-(d1**2) / 2) / (spot * vol * math.sqrt(2 * math.pi * t))
    for field, ref in (("price", price), ("delta", delta), ("gamma", gamma)):
        assert_close(inside[field] + outside[field], ref, 1e-12, field)
    analytic = ["barrier", "bs", *args[2:13]]
    expected = float(run_cli_plain(cli, *analytic))
    assert math.isfinite(expected)
    assert_close(expected, 10.443926770747, 1e-11, "Analytic up-and-out put")

    for contract in (args, analytic):
        for index, bad in (
            (5, "nan"),
            (6, "0"),
            (7, "inf"),
            (8, "-1"),
            (9, "0x"),
            (10, "1e-900"),
            (11, ".2x"),
            (12, "-1"),
        ):
            invalid = contract.copy()
            invalid[index] = bad
            p = subprocess.run([str(cli), *invalid], capture_output=True)
            assert p.returncode > 0 and not p.stdout, invalid
    for invalid in (
        [*analytic, "extra"],
        [*args, "--json", "--json"],
        [*args, "--unknown"],
        [*args[:13], "2", "100", "4"],
        [*args[:13], "40.5", "100", "4"],
        [*args[:13], "40", "0", "4"],
        [*args[:13], "40", "10", "1"],
    ):
        p = subprocess.run([str(cli), *invalid], capture_output=True)
        assert p.returncode > 0 and not p.stdout, invalid


def smoke_cli(cli: Path) -> None:
    smoke_quote_inversion(cli)
    # Black–Scholes analytics + implied vol
    spot, strike, rate, div, vol, tenor = 100.0, 95.0, 0.01, 0.005, 0.22, 0.75
    bs_json = run_cli_json(
        cli,
        "bs",
        f"{spot}",
        f"{strike}",
        f"{rate}",
        f"{div}",
        f"{vol}",
        f"{tenor}",
        "call",
    )
    reference_call = bs_call_price(spot, strike, rate, div, vol, tenor)
    assert_close(bs_json["price"], reference_call, 5e-4, "BS call mismatch")

    iv_json = run_cli_json(
        cli,
        "iv",
        "call",
        f"{spot}",
        f"{strike}",
        f"{rate}",
        f"{div}",
        f"{tenor}",
        f"{reference_call:.12f}",
    )
    assert_close(iv_json["iv"], vol, 1e-6, "Implied vol mismatch")

    # Monte Carlo (European)
    mc_json = run_cli_json(
        cli,
        "mc",
        "100",
        "100",
        "0.02",
        "0.01",
        "0.25",
        "0.5",
        "4096",
        "1337",
        "1",
        "sobol",
        "bb",
        "12",
        "--threads=1",
        "--sampler=none",
        "--bridge=none",
        "--steps=10",
        "--rng=counter",
        "--greeks",
        "--ci",
    )
    mc_ref = bs_call_price(100.0, 100.0, 0.02, 0.01, 0.25, 0.5)
    assert_between(mc_json["price"], mc_ref - 0.35, mc_ref + 0.35, "MC price drifted")
    assert_between(mc_json["std_error"], 0.0, 1.0, "MC std error invalid")
    assert mc_json["ci_low"] < mc_json["price"] < mc_json["ci_high"]
    assert mc_json["sampler"] == "prng"
    assert mc_json["bridge"] == "none"
    greeks = mc_json["greeks"]
    for key in ("delta", "vega", "gamma_lrm", "gamma_pathwise", "theta"):
        stat = greeks[key]
        assert "value" in stat
        assert "std_error" in stat

    # Barrier pricing (analytic vs MC vs PDE)
    smoke_barrier_contracts(cli)
    barrier_bs = float(
        run_cli_plain(
            cli,
            "barrier",
            "bs",
            "call",
            "down",
            "out",
            "100",
            "95",
            "90",
            "0",
            "0.01",
            "0.0",
            "0.22",
            "0.5",
        )
    )
    barrier_mc = run_cli_json(
        cli,
        "barrier",
        "mc",
        "call",
        "down",
        "out",
        "100",
        "95",
        "90",
        "0",
        "0.01",
        "0.0",
        "0.22",
        "0.5",
        "2048",
        "4242",
        "1",
        "sobol",
        "bb",
        "16",
        "--rng=mt19937",
        "--ci",
    )
    assert_between(
        barrier_mc["price"], barrier_bs - 1.5, barrier_bs + 1.5, "Barrier MC off"
    )
    barrier_pde = run_cli_json(
        cli,
        "barrier",
        "pde",
        "call",
        "down",
        "out",
        "100",
        "95",
        "90",
        "0",
        "0.01",
        "0.0",
        "0.22",
        "0.5",
        "60",
        "80",
        "3.5",
    )
    assert_between(
        barrier_pde["price"], barrier_bs - 0.6, barrier_bs + 0.6, "Barrier PDE mismatch"
    )
    assert abs(barrier_pde["delta"]) <= 1.0

    # American variants
    smoke_american_contracts(cli)
    amer_binom = run_cli_json(
        cli,
        "american",
        "binomial",
        "call",
        "100",
        "95",
        "0.01",
        "0.0",
        "0.25",
        "1.0",
        "64",
    )
    euro_call = bs_call_price(100.0, 95.0, 0.01, 0.0, 0.25, 1.0)
    assert_close(
        amer_binom["price"],
        euro_call,
        1e-2,
        "American binomial deviates for non-dividend call",
    )

    amer_psor = run_cli_json(
        cli,
        "american",
        "psor",
        "put",
        "90",
        "95",
        "0.015",
        "0.0",
        "0.3",
        "0.75",
        "80",
        "120",
        "4.5",
        "1",
        "0",
        "2.0",
        "1.4",
        "6000",
        "1e-8",
    )
    assert amer_psor["iterations"] > 0
    assert amer_psor["converged"] is True and amer_psor["unconverged_steps"] == 0
    assert amer_psor["max_residual"] < 1e-8
    assert math.isfinite(amer_psor["price"])
    assert amer_psor["price"] == amer_psor["last_iterate"]
    amer_lsmc = run_cli_json(
        cli,
        "american",
        "lsmc",
        "put",
        "90",
        "95",
        "0.015",
        "0.0",
        "0.3",
        "0.75",
        "2000",
        "32",
        "2025",
        "0",
    )
    assert len(amer_lsmc["itm_counts"]) >= 10
    assert amer_lsmc["std_error"] > 0.0

    # Vanilla PDE
    pde_json = run_cli_json(
        cli,
        "pde",
        "105",
        "100",
        "0.02",
        "0.01",
        "0.3",
        "0.5",
        "call",
        "80",
        "120",
        "4.0",
        "1",
        "1",
        "2.0",
        "1",
        "1",
    )
    assert abs(pde_json["delta"]) <= 1.0
    assert pde_json["theta"] is not None

    # Digitals
    digital_json = run_cli_json(
        cli,
        "digital",
        "cash",
        "call",
        "100",
        "110",
        "0.01",
        "0.0",
        "0.2",
        "0.5",
    )
    expected_digital = cash_or_nothing_call(100.0, 110.0, 0.01, 0.0, 0.2, 0.5)
    assert_close(
        digital_json["price"], expected_digital, 5e-4, "Digital price mismatch"
    )

    smoke_asian_contracts(cli)
    smoke_pcg_workers(cli)
    smoke_sobol_contracts(cli)

    # Asian + lookback
    asian_json = run_cli_json(
        cli,
        "asian",
        "arith",
        "fixed",
        "100",
        "95",
        "0.01",
        "0.0",
        "0.25",
        "0.75",
        "2048",
        "24",
        "1337",
        "--no_cv",
    )
    assert asian_json["ci_low"] < asian_json["ci_high"]
    lookback_json = run_cli_json(
        cli,
        "lookback",
        "fixed",
        "call",
        "100",
        "95",
        "0.01",
        "0.0",
        "0.25",
        "0.5",
        "2048",
        "24",
        "101",
        "--no_anti",
    )
    assert lookback_json["price"] > 0.0
    smoke_lookback_contracts(cli)

    # Heston analytic + MC
    heston_args: List[str] = [
        "heston",
        "1.5",
        "0.04",
        "0.5",
        "-0.4",
        "0.04",
        "100",
        "95",
        "0.01",
        "0.0",
        "0.75",
        "20000",
        "32",
        "99",
    ]
    heston_analytic = float(run_cli_plain(cli, *heston_args))
    heston_mc = run_cli_json(
        cli,
        *heston_args,
        "--mc",
        "--ci",
        "--no-anti",
        "--heston-euler",
        "--heston-qe",
        "--rng=counter",
    )
    assert_close(
        heston_mc["analytic"], heston_analytic, 1e-6, "Heston analytic not echoed"
    )
    assert_between(
        heston_mc["price"],
        heston_mc["ci_low"],
        heston_mc["ci_high"],
        "Heston MC CI invalid",
    )
    assert heston_mc["std_error"] > 0.0
    assert heston_mc["abs_error"] >= 0.0
    assert heston_mc["scheme"] == "qe"
    short = [*heston_args[:-3], "128", "8", "2025"]
    assert run_cli_json(cli, *short)["price"] == heston_analytic
    for flag in (
        "--heston-qe",
        "--heston-euler",
        "--heston-full-truncation",
        "--rng=counter",
        "--ci",
        "--no-anti",
    ):
        result = subprocess.run(
            [str(cli), *short, flag, "--json"], text=True, capture_output=True
        )
        assert result.returncode != 0 and not result.stdout
        assert flag in result.stderr and "requires --mc" in result.stderr
    clipped, full = [
        run_cli_json(cli, *short, "--mc", "--heston-" + scheme, "--rng=counter")
        for scheme in ("euler", "full-truncation")
    ]
    assert clipped["scheme"] == "euler" and full["scheme"] == "full-truncation"
    assert clipped["price"] != full["price"]
    assert clipped["analytic"] == full["analytic"]

    # Risk metrics
    risk_json = run_cli_json(
        cli,
        "risk",
        "gbm",
        "100",
        "0.02",
        "0.3",
        "1.0",
        "5.0",
        "5000",
        "42",
        "0.99",
    )
    assert risk_json["var"] > 0.0
    assert risk_json["cvar"] > risk_json["var"]
    risk = ["risk", "gbm", "100", "0", ".2", "1", "1", "64", "17", ".99"]
    for i, token in (
        (7, "0"),
        (7, "-2"),
        (8, "3.1"),
        (4, "-1"),
        (3, "nan"),
        (9, "0"),
        (9, "1"),
        (9, ""),
    ):
        bad = risk.copy()
        if token:
            bad[i] = token
            bad.append("--json")
        else:
            bad.pop()
        proc = subprocess.run(
            [str(cli), *bad], capture_output=True, text=True, timeout=10
        )
        assert proc.returncode > 0 and proc.stderr and not proc.stdout, bad
    short = run_cli_json(
        cli,
        "mc",
        "100",
        "100",
        "0",
        "0",
        ".2",
        ".0001",
        "8192",
        "17",
        "1",
        "none",
        "--greeks",
    )
    theta = short["greeks"]["theta"]
    reference = -100 * 0.2 * math.exp(-0.5e-6) / (2 * 0.01 * math.sqrt(2 * math.pi))
    assert theta["std_error"] > 0
    assert abs(theta["value"] - reference) < 5 * theta["std_error"]


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--quant-cli", required=True, help="Path to the quant_cli binary"
    )
    args = parser.parse_args(argv)
    cli_path = Path(args.quant_cli)
    if not cli_path.exists():
        raise SystemExit(f"quant_cli not found: {cli_path}")
    if not shutil.which(str(cli_path)):
        # On Windows CTest passes absolute path, so shutil.which returning None is ok.
        pass
    smoke_cli(cli_path)


if __name__ == "__main__":
    main()
