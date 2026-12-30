#!/usr/bin/env python3
"""Analytic Heston and calibration regressions on mathematical inputs only."""
from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import calibrate_heston as h
import heston_qe_vs_analytic as sim
from calibrate_heston_series import resolve_inputs

# QuantLib 1.42.1, AnalyticHestonEngine(model, 1e-11, 100000), Actual/360.
# Use an expiry exactly 360*T days away and continuous flat r and q. Process
# argument order after the curves and spot is v0, kappa, theta, sigma, rho.
BASE = (1.5, 0.04, 0.5, -0.5, 0.04)
TARGET = (1.8, 0.04, 0.27, -0.55, 0.05)


def surface() -> pd.DataFrame:
    # Independent analytic prices at TARGET inverted by QuantLib's
    # blackFormulaImpliedStdDev, divided by sqrt(T). Calls and puts share IV.
    rows = []
    for t, vols in [
        (0.25, [0.232438542872074, 0.216234319126111, 0.202682766543619]),
        (0.5, [0.225638101311234, 0.211119870344387, 0.198936588663870]),
        (1.0, [0.216592911183414, 0.205092186174755, 0.195376519749769]),
        (2.0, [0.208156756706209, 0.200450789655095, 0.193819183929321]),
    ]:
        for strike, vol in zip([90, 100, 110], vols):
            rows.append(
                dict(
                    date="2026-01-01",
                    ttm_years=t,
                    strike=strike,
                    spot=100,
                    r=0.015,
                    q=0.005,
                    put_call="put" if strike < 100 else "call",
                    mid_iv=vol,
                )
            )
    return pd.DataFrame(rows)


class SimulationErrors(unittest.TestCase):
    def test_simulation_diagnostics_follow_the_estimate(self):
        case = sim.SCENARIOS[0]
        data = (
            '{"scheme":"qe","rng":"counter","price":8,"analytic":7.7,'
            '"std_error":0.02,"ci_low":7.96,"ci_high":8.04}'
        )
        result = subprocess.CompletedProcess([], 0, data, "Check the time grid.\n")
        with patch.object(sim.subprocess, "run", return_value=result):
            record, _ = sim._run("quant_cli", case, 8, 128, 42, "qe")
        self.assertEqual(record["cli_warning"], "Check the time grid.")
        (summary,) = sim.summarize([record])
        self.assertEqual(summary["runs_with_warnings"], 1)
        self.assertAlmostEqual(summary["mean_error"], 0.3)
        failed = subprocess.CompletedProcess([], 1, "", "unresolved price")
        with patch.object(sim.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(
                RuntimeError, r"base, qe, 8 steps, 128 pairs, seed 42: unresolved price"
            ):
                sim._run("quant_cli", case, 8, 128, 42, "qe")

    def test_sign_and_repeated_errors(self):
        record = dict(
            scenario="base",
            scheme="qe",
            steps=8,
            paths=128,
            seed=11,
            price_error=-2.0,
            std_error=7.0,
            iv_error=0.04,
        )
        (single,) = sim.summarize([record])
        self.assertEqual(single["mean_error"], -2.0)
        self.assertEqual(single["standard_error"], 7.0)
        self.assertIsNone(single["rmse_price"])
        with self.assertRaises(ValueError):
            list(sim.summarize([record, record]))

        second = dict(record, seed=12, price_error=4.0, iv_error=None)
        (paired,) = sim.summarize([record, second])
        self.assertEqual(paired["mean_error"], 1.0)
        self.assertAlmostEqual(paired["standard_error"], 3.0)
        self.assertAlmostEqual(paired["rmse_price"], math.sqrt(10.0))
        self.assertEqual(paired["missing_vols"], 1)
        self.assertIsNone(paired["rmse_iv"])
        second["iv_error"] = -0.02
        (complete,) = sim.summarize([record, second])
        self.assertAlmostEqual(complete["rmse_iv"], math.sqrt(0.001))


class Pricing(unittest.TestCase):
    def test_independent_prices_and_short_tail(self):
        for market, params, expected in [
            ((100, 80, 0.01, 0, 1), BASE, 22.396449185909),
            ((100, 100, 0.01, 0, 1), BASE, 7.688416300140),
            ((100, 120, 0.01, 0, 1), BASE, 1.281154566997),
            ((90, 80, 0.02, 0, 1.5), (1.2, 0.03, 0.4, 0.85, 0.05), 14.060551997355),
            ((100, 100, 0.01, 0, 0.5), (0.35, 0.04, 0.9, -0.3, 0.01), 2.249027993432),
            (
                (100, 100, 0.01, 0, 1 / 360),
                (0.35, 0.04, 0.9, -0.3, 0.01),
                0.209893630191,
            ),
        ]:
            for options in [(), (96, 90), (256, 160), (32, 4)]:
                with self.subTest(market=market, options=options):
                    actual = h.heston_call_price(*market, params, *options)
                    self.assertAlmostEqual(actual, expected, delta=1e-8)

    def test_variance_limits_and_domains(self):
        m = (100, 100, 0.01, 0.03, 0.5)
        for sigma in [0, 1e-12]:
            self.assertAlmostEqual(
                h.heston_call_price(*m, (2, 0.05, sigma, 0.9, 0.03)),
                4.913359523479,
                delta=1e-9,
            )
        self.assertAlmostEqual(
            h.heston_call_price(*m, (0, 0.10, 0, 0, 0.04)),
            h.black_scholes_call(100, 100, 0.01, 0.03, 0.2, 0.5),
        )
        self.assertEqual(h.heston_call_price(100, 70, 0.02, 0, 0, BASE), 30)
        for bad in [
            (-1, 0.04, 0.5, 0, 0.04),
            (1, 0.04, 0.5, 1.1, 0.04),
            (1, 0.04, 0.5, 0, math.nan),
        ]:
            with self.assertRaises(ValueError):
                h.heston_call_price(*m, bad)
        with self.assertRaises(ArithmeticError):
            h.heston_call_price(*m, BASE, phi_max=1e-12)

    def test_short_wing_and_correlation_endpoints(self):
        # Seven days at strike 108 and one day at strike 74.
        p = (2.1, 0.0529, 0.38, -0.55, 0.0324)
        quote = h.heston_call_price(100, 108, 0.0375, 0.0125, 7 / 365, p)
        self.assertAlmostEqual(quote, 0.000202124674, delta=1e-10)
        spot, strike = h._discounted(100, 74, 0.0375, 0.0125, 1 / 365)
        deep = h.heston_call_price(100, 74, 0.0375, 0.0125, 1 / 365, p)
        self.assertGreaterEqual(deep, spot - strike)
        self.assertAlmostEqual(deep, spot - strike, delta=1e-10)
        for rho in (-1.0, 1.0):
            self.assertAlmostEqual(
                h.heston_call_price(100, 100, 0, 0, 1, (1.5, 0.04, 1e-12, rho, 0.04)),
                7.965567455406,
                delta=1e-9,
            )
        with self.assertRaises(ArithmeticError):
            h.heston_call_price(1, 1, 0, 0, 1, (0.2, 0, 0.4, 1, 0.04))

    def test_no_substitute_volatility(self):
        for is_call, fn in [(True, h.black_scholes_call), (False, h.black_scholes_put)]:
            price = fn(100, 105, 0.02, 0.01, 4.5, 0.5)
            self.assertAlmostEqual(
                h.implied_vol_from_price(price, 100, 105, 0.02, 0.01, 0.5, is_call), 4.5
            )
        for price in [math.nan, -1, 0, 5, 100, 101]:
            with self.assertRaises(ValueError):
                h.implied_vol_from_price(price, 100, 90, 0, 0, 1, True)


class Calibration(unittest.TestCase):
    def test_fit_and_reprice(self):
        metrics, prepared, diag = h.calibrate_surface(
            surface(), h.CalibrationConfig(retries=1)
        )
        np.testing.assert_allclose(
            list(metrics["params"].values()), TARGET, rtol=0, atol=1e-5
        )
        self.assertLess(metrics["rmse_vol"], 1e-8)
        self.assertEqual(diag["retry_failures"], 0)
        with tempfile.TemporaryDirectory() as tmp:
            changed = prepared.copy()
            changed.loc[0, "mid_iv"] += 0.01
            with self.assertRaisesRegex(ValueError, "repriced"):
                h.save_calibration_outputs(changed, metrics, Path(tmp), False)
            with self.assertRaisesRegex(ValueError, "repriced"):
                h.save_calibration_outputs(
                    prepared.assign(date="2027-02-03"), metrics, Path(tmp), False
                )
            with self.assertRaisesRegex(ValueError, "repriced"):
                h.save_calibration_outputs(
                    prepared, dict(metrics, cost=1.0), Path(tmp), False
                )
            metrics["rmse_vol"] = 1.0
            with self.assertRaises(ArithmeticError):
                h.save_calibration_outputs(surface(), metrics, Path(tmp), False)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_sparse_table_uses_basis_points_and_keeps_option_sides(self):
        frame = h._prepare_surface(surface(), False)
        fitted = frame.mid_iv.to_numpy().copy()
        fitted[0] -= 0.0001
        fitted[1] += 0.0002
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sparse.png"
            from matplotlib.axes import Axes

            draw = Axes.table
            with patch.object(Axes, "table", autospec=True, side_effect=draw) as table:
                h._plot_smiles(frame, fitted, path)
            rows = table.call_args.kwargs["cellText"]
            self.assertEqual(len(rows), len(frame) + 1)
            self.assertEqual((rows[1][2], rows[1][-1]), ("Put", "-1.00"))
            self.assertEqual((rows[2][2], rows[2][-1]), ("Call", "+2.00"))
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG"))

    def test_fast_selects_strikes_before_sides(self):
        df = surface().iloc[:7].copy()
        df["ttm_years"] = 1.0
        df["strike"] = range(90, 111, 3)
        both = pd.concat([df.assign(put_call=side) for side in ("call", "put")])
        expected = {90, 93, 96, 102, 105, 108}
        forward = h._prepare_surface(both, fast=True)
        for frame in (both, both.iloc[::-1]):
            selected = h._prepare_surface(frame, fast=True)
            self.assertEqual(len(selected), 12)
            pd.testing.assert_frame_equal(selected, forward)
            for side in ("call", "put"):
                rows = selected[selected["put_call"] == side]
                self.assertEqual(set(rows["strike"]), expected)

    def test_empty_quote_cannot_dominate_a_spread_weighted_fit(self):
        df = surface().assign(bid=1.0, ask=1.05)
        df.loc[0, ["bid", "ask"]] = 0.0
        with self.assertRaises(ValueError):
            h._compute_weight_vector(df, np.ones(len(df)), "bidask")

    def test_screening_rejects_ambiguous_quotes_before_selection(self):
        df = surface().iloc[:7].copy()
        df["ttm_years"] = 1.0
        df["strike"] = range(90, 111, 3)
        df = df.assign(bid=1.0, ask=1.05)
        # Fast mode would exclude row three, the middle strike.
        config = h.CalibrationConfig(fast=True, weight_mode="bidask")
        for bid, ask in [(0, 0), (2, 1), (-1, 2), (1, math.nan)]:
            bad = df.copy()
            bad.loc[3, ["bid", "ask"]] = [bid, ask]
            with self.assertRaisesRegex(ValueError, "quotes"):
                h.calibrate_surface(bad, config)
        duplicate = pd.concat([df, df.iloc[[3]].assign(mid_iv=0.7)])
        for fast in (True, False):
            with self.assertRaisesRegex(ValueError, "one row"):
                h._prepare_surface(duplicate, fast)
        # The quote prices control the spread weights, never the target premiums.
        df.loc[0, "bid"] = 0.0
        target, vega = h._surface_market_prices(df)
        shifted = df.assign(bid=df.bid + 2, ask=df.ask + 2)
        np.testing.assert_allclose(target, h._surface_market_prices(shifted)[0])
        np.testing.assert_allclose(
            h._compute_weight_vector(df, vega, "bidask"), 1 / (df.ask - df.bid)
        )

    def test_series_rejects_missing_or_repeated_dates_before_fitting(self):
        with tempfile.TemporaryDirectory() as tmp:
            one, two = Path(tmp) / "one.csv", Path(tmp) / "two.csv"
            surface().to_csv(one, index=False)
            with self.assertRaises(FileNotFoundError):
                resolve_inputs([str(one), str(two)], "", tmp)
            surface().to_csv(two, index=False)
            with self.assertRaisesRegex(ValueError, "Duplicate trade date"):
                resolve_inputs([], "*.csv", tmp)
            surface().assign(date="2026-01-02").to_csv(two, index=False)
            self.assertEqual(resolve_inputs([], "*.csv", tmp), [one, two])

    def test_bad_inputs(self):
        for key, value in [
            ("mid_iv", math.nan),
            ("mid_iv", 0),
            ("strike", 0),
            ("ttm_years", -1),
            ("put_call", "other"),
        ]:
            df = surface()
            df.loc[1, key] = value
            with self.assertRaises(ValueError):
                h.calibrate_surface(df, h.CalibrationConfig(fast=True))
        with self.assertRaisesRegex(ValueError, "mid_iv"):
            h.calibrate_surface(surface().drop(columns="mid_iv"), h.CalibrationConfig())
        for config in [
            h.CalibrationConfig(weight_mode="bidask"),
            h.CalibrationConfig(retries=0),
            h.CalibrationConfig(metric="vol", weight_mode="vega"),
        ]:
            with self.assertRaises(ValueError):
                h.calibrate_surface(surface(), config)

    def test_choose_valid_restart_by_loss(self):
        df = surface()
        # Equal shifts in theta and v0 rank differently by price loss and IV RMSE.
        theta_shift = (1.8, 0.042, 0.27, -0.55, 0.05)
        v0_shift = (1.8, 0.04, 0.27, -0.55, 0.052)
        candidates = iter([TARGET, (-1, 0.1, 0.1, -0.2, 0.1), theta_shift, v0_shift])

        def solve(fun, z0, *, bounds, **kwargs):
            self.assertEqual(fun(z0).shape, (len(df) + 2,))
            self.assertTrue(np.all(np.isfinite(bounds)))
            x = np.asarray(next(candidates))
            ok = tuple(x) != TARGET
            f = fun(x) if x[0] > 0 else fun(z0)
            return SimpleNamespace(
                x=x,
                fun=f,
                cost=f @ f / 2,
                success=ok,
                status=int(ok),
                nfev=1,
                optimality=0.0,
                jac=np.zeros((len(f), 5)),
                message="test",
            )

        with patch.object(h, "least_squares", solve):
            metrics, _, diag = h.calibrate_surface(
                df, h.CalibrationConfig(fast=True, retries=4)
            )
        self.assertEqual(diag["retry_failures"], 2)
        a, b = diag["attempts"][-2:]
        self.assertGreater(a["cost"], b["cost"])
        self.assertLess(a["rmse_vol"], b["rmse_vol"])
        self.assertEqual(tuple(metrics["params"].values()), v0_shift)

    def test_exhaustion_writes_no_fit_or_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / "model.csv"
            surface().to_csv(path, index=False)
            manifest = directory / "manifest.json"
            out = directory / "output"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "calibrate_heston.py"),
                    "--input",
                    str(path),
                    "--output-dir",
                    str(out),
                    "--fast",
                    "--retries",
                    "1",
                    "--max-evals",
                    "1",
                ],
                capture_output=True,
                text=True,
                env=dict(os.environ, QUANT_MANIFEST_PATH=str(manifest)),
            )
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("No valid Heston fit", proc.stderr)
            self.assertFalse(manifest.exists())
            self.assertFalse(list(out.glob("*")))


if __name__ == "__main__":
    unittest.main()
