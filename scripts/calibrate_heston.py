#!/usr/bin/env python3
"""Fit a Heston surface to one valuation date.

The CSV format is in scripts/data/schema.md. Each row supplies an annual
implied volatility. A price fit converts it to a Black–Scholes premium. Bid
and ask enter only through the optional spread weights. Two penalties
discourage Feller violations and large absolute correlations. Several
parameter sets can produce similar prices even when the solver converges.

Run the model example from the repository root with
    python scripts/calibrate_heston.py --input data/samples/spx_20240614_sample.csv --fast --output-dir build/fit --skip-manifest

The output directory receives parameters in JSON, a plot and a CSV with
one row per selected contract. Use a fresh directory for each run.
"""
from __future__ import annotations

import argparse
import json
import math
import shlex
import sys
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from heston_files import dated_files, stage_report
from manifest_utils import ARTIFACTS_ROOT, MANIFEST_PATH, update_run
from matplotlib.ticker import PercentFormatter
from scipy.optimize import brentq, least_squares
from scipy.special import expit, ndtr, roots_legendre

Params = Tuple[float, float, float, float, float]  # kappa, theta, sigma, rho, v0


def _discounted(
    spot: float, strike: float, r: float, q: float, T: float
) -> tuple[float, float]:
    if (
        not all(map(math.isfinite, (spot, strike, r, q, T)))
        or min(spot, strike) <= 0
        or T < 0
    ):
        raise ValueError(
            "Expected positive spot and strike, nonnegative time and finite inputs"
        )
    a, b = spot * math.exp(-q * T), strike * math.exp(-r * T)
    if not (0 < a < math.inf and 0 < b < math.inf):
        raise ValueError("Discounted spot or strike is outside the numerical range")
    return a, b


def _black(a: float, b: float, stdev: float, is_call: bool) -> float:
    """Discounted spot and strike, total standard deviation. Price the cheaper leg first."""
    if not math.isfinite(stdev) or stdev < 0:
        raise ValueError("Expected finite nonnegative standard deviation")
    intrinsic = max(a - b if is_call else b - a, 0.0)
    if not stdev:
        return intrinsic
    d = (math.log(a) - math.log(b)) / stdev
    d1, d2 = d + stdev / 2, d - stdev / 2
    time_value = (
        a * ndtr(d1) - b * ndtr(d2) if a <= b else b * ndtr(-d2) - a * ndtr(-d1)
    )
    return float(intrinsic + time_value)


def black_scholes_call(
    spot: float, strike: float, r: float, q: float, sigma: float, T: float
) -> float:
    a, b = _discounted(spot, strike, r, q, T)
    if sigma < 0:
        raise ValueError("Volatility must be nonnegative")
    return _black(a, b, sigma * math.sqrt(T), True)


def black_scholes_put(
    spot: float, strike: float, r: float, q: float, sigma: float, T: float
) -> float:
    a, b = _discounted(spot, strike, r, q, T)
    if sigma < 0:
        raise ValueError("Volatility must be nonnegative")
    return _black(a, b, sigma * math.sqrt(T), False)


def implied_vol_from_price(
    price: float,
    spot: float,
    strike: float,
    r: float,
    q: float,
    T: float,
    is_call: bool,
) -> float:
    a, b = _discounted(spot, strike, r, q, T)
    lower, upper = _black(a, b, 0.0, is_call), a if is_call else b
    if T == 0 or not lower <= price < upper:
        raise ValueError("No finite implied volatility for this maturity and price")
    if price == lower:
        return 0.0

    def objective(stdev: float) -> float:
        return _black(a, b, stdev, is_call) - price

    hi = 1.0
    while objective(hi) < 0 and hi < 128:
        hi *= 2
    stdev = brentq(objective, 0.0, hi, xtol=5e-15, rtol=1e-14)
    vol = stdev / math.sqrt(T)
    if not 0 < vol < math.inf or abs(objective(stdev)) > 1e-12 * max(a, b):
        raise ArithmeticError("Implied volatility did not reprice the option")
    return vol


def _tail_bound(u: float, T: float, params: Params, variance: float) -> float:
    """Bound both discarded integrals on the half-shifted Fourier contour.

    For X = log(S_T/F) and I = integrated variance, condition on the variance
    driver. The independent stock noise and Cauchy-Schwarz bound |E exp((1/2+iu)X)|
    by sqrt(E exp(-lambda I)), lambda = (1-rho²)(u²+1/4). The CIR Laplace
    loading B is increasing and concave in time, so integral B >= T B(T)/2.
    Both envelopes decrease in u. Integrating 1/u² contributes the last 1/u.
    """
    kappa, theta, sigma, rho, v0 = params
    radius = u * u + 0.25
    lam = (1 - rho) * (1 + rho) * radius
    rate = 0.0
    if lam:
        g = math.hypot(kappa, sigma * math.sqrt(2 * lam))
        rate = -lam * math.expm1(-g * T) / (g + kappa + (g - kappa) * math.exp(-g * T))

    # The independent noise vanishes at unit correlation. A second bound
    # uses the real Riccati coefficient on [T/2,T]. See the Heston guide.
    a = kappa - 0.5 * rho * sigma
    re = a * a + sigma * sigma * (0.25 + (1 - rho) * (1 + rho) * u * u)
    x = math.sqrt(0.5 * (re + math.hypot(re, 2 * a * rho * sigma * u)))
    lower = a + max(0.7 * x, 2 / T)
    upper = (math.hypot(a, rho * sigma * u) + math.sqrt(2) * (x + 4 / T)) / u
    amount = v0 + 0.5 * kappa * theta * T
    if not (
        amount > 0
        and upper > 0
        and all(map(math.isfinite, (lower, upper, amount, rate)))
    ):
        raise ArithmeticError("Heston tail bound is outside the numerical range")
    rate = max(rate, (lower / upper) / upper)
    return (math.exp(-rate * amount) + math.exp(-0.5 * variance * radius)) / u


@lru_cache(maxsize=32)
def _nodes(order: int) -> tuple[np.ndarray, np.ndarray]:
    return roots_legendre(order)


@lru_cache(maxsize=96)
def _panel(
    lo: float, hi: float, order: int, T: float, params: Params, variance: float
) -> tuple[np.ndarray, np.ndarray]:
    """Share the weighted characteristic function across strikes of one expiry."""
    nodes, weights = _nodes(order)
    u = lo + (nodes + 1) * (hi - lo) / 2
    kappa, theta, sigma, rho, v0 = params
    # Log-forward transform at u-i/2. Re(d)>0 pairs with exp(-dT).
    # Rationalize (b-d)/sigma² so the small-sigma limit remains continuous.
    radius = u * u + 0.25
    b = kappa - rho * sigma * (0.5 + 1j * u)
    # Keep the (1-rho²) term instead of cancelling two large squares.
    a = kappa - 0.5 * rho * sigma
    d = np.sqrt(
        a * a
        + sigma * sigma * (0.25 + (1 - rho) * (1 + rho) * u * u)
        - 2j * a * rho * sigma * u
    )
    h = -radius / (b + d)
    step = -np.expm1(-d * T) / d
    w = 0.5 * sigma * sigma * h * step
    # log(1+w)/w tends to one. Avoid an inaccurate complex log near zero.
    small = np.abs(w) < 1e-5
    ratio = np.empty_like(w)
    x = w[small]
    ratio[small] = 1 - x / 2 + x * x / 3 - x * x * x / 4
    ratio[~small] = np.log1p(w[~small]) / w[~small]
    c = kappa * theta * h * (T - step * ratio)
    dv = -0.5 * radius * step / (1 + w)
    log_phi = c + dv * v0
    log_control = -0.5 * variance * radius
    # Evaluate the difference before either exponential rounds to one.
    delta = log_phi.real - log_control
    amp = np.exp(log_phi.real)
    diff = np.copysign(-np.expm1(-np.abs(delta)), delta) * np.exp(
        np.maximum(log_phi.real, log_control)
    )
    real = diff - 2 * amp * np.sin(log_phi.imag / 2) ** 2
    imag = amp * np.sin(log_phi.imag)
    return u, weights * ((hi - lo) / 2) * (real + 1j * imag) / radius


def heston_call_price(
    spot: float,
    strike: float,
    r: float,
    q: float,
    T: float,
    params: Params,
    n_points: int = 256,
    phi_max: float = 120.0,
) -> float:
    """European call. Refine from n_points and a minimum cutoff of phi_max."""
    a, b = _discounted(spot, strike, r, q, T)
    params = tuple(map(float, params))
    kappa, theta, sigma, rho, v0 = params
    if (
        not all(map(math.isfinite, params))
        or min(kappa, theta, sigma, v0) < 0
        or abs(rho) > 1
    ):
        raise ValueError("Invalid Heston parameters")
    if (
        not isinstance(n_points, (int, np.integer))
        or not 8 <= n_points <= 512
        or not 0 < phi_max <= 1e6
    ):
        raise ValueError(
            "Use 8 to 512 quadrature nodes and a positive cutoff up to 1e6"
        )
    x = kappa * T
    duration = -math.expm1(-x) / kappa if x else T
    # T-duration vanishes as kappa goes to zero. Keep the leading drift term.
    drift = (
        T * x * (0.5 - x / 6 + x * x / 24 - x * x * x / 120)
        if x < 1e-4
        else T - duration
    )
    variance = v0 * duration + theta * drift
    control_price = _black(a, b, math.sqrt(variance), True)
    if T == 0 or sigma == 0 or (v0 == 0 and kappa * theta == 0):
        return control_price
    if not variance > 0:
        raise ArithmeticError("Heston expected variance is below floating-point range")
    log_ratio = math.log(a) - math.log(b)

    def integrate(lo: float, hi: float, order: int) -> float:
        u, weights = _panel(lo, hi, order, T, params, variance)
        return float((np.exp(1j * log_ratio * u) * weights).real.sum())

    # Subtract the lognormal transform with matching expected variance.
    # Check panel resolution separately from the tail to expose short-dated bias.
    correction = 0.0
    lo, hi = 0.0, min(32.0 / max(1.0, math.sqrt(variance)), phi_max)
    with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
        for _ in range(20):
            order = int(n_points)
            previous = integrate(lo, hi, order // 2)
            while order <= 1024:
                current = integrate(lo, hi, order)
                if (hi - lo) * abs(log_ratio) <= order * math.pi / 2 and abs(
                    current - previous
                ) <= 5e-13:
                    break
                previous = current
                order *= 2
            else:
                raise ArithmeticError(
                    "Heston quadrature did not resolve a frequency panel"
                )
            correction += current
            if hi >= phi_max and _tail_bound(hi, T, params, variance) <= 1e-12:
                break
            lo, hi = hi, hi * 2
        else:
            raise ArithmeticError("Heston tail did not converge")
    price = control_price - math.sqrt(a) * math.sqrt(b) * correction / math.pi
    # A call deep in either wing can be a few ulps below intrinsic.
    # Treat only roundoff on the discounted spot scale as zero time value.
    floor = max(0.0, a - b)
    slack = 64 * sys.float_info.epsilon * a
    if not floor - slack <= price <= a + slack:
        raise ArithmeticError("Unresolved Heston price outside no-arbitrage bounds")
    return min(a, max(floor, price))


@dataclass
class CalibrationConfig:
    fast: bool = False
    max_evals: int = 200
    retries: int = 4
    seed: int = 7
    metric: str = "price"  # "price" or "vol"
    weight_mode: str = "iv"
    feller_warn: bool = False
    param_transform: str = "none"


def _sigmoid_forward(
    value: float | np.ndarray, lb: float, ub: float
) -> float | np.ndarray:
    return lb + (ub - lb) * expit(value)


def _sigmoid_inverse(
    value: float | np.ndarray, lb: float, ub: float
) -> float | np.ndarray:
    clipped = np.clip((np.asarray(value) - lb) / (ub - lb + 1e-16), 1e-9, 1 - 1e-9)
    return np.log(clipped / (1.0 - clipped))


class ParameterTransform:
    def __init__(self, mode: str, lb: np.ndarray, ub: np.ndarray):
        if mode not in {"none", "exp", "sigmoid"}:
            raise ValueError(f"Unsupported param-transform '{mode}'")
        self.mode = mode
        self.lb = lb
        self.ub = ub

    def to_internal(self, params: np.ndarray) -> np.ndarray:
        params = np.asarray(params, dtype=float)
        if self.mode == "none":
            return params
        internal = np.empty_like(params)
        if self.mode == "exp":
            positive_idx = [0, 1, 2, 4]
            for idx in positive_idx:
                internal[idx] = math.log(max(params[idx], 1e-10))
            internal[3] = float(_sigmoid_inverse(params[3], self.lb[3], self.ub[3]))
            return internal
        # sigmoid
        for i in range(len(params)):
            internal[i] = float(_sigmoid_inverse(params[i], self.lb[i], self.ub[i]))
        return internal

    def from_internal(self, internal: np.ndarray) -> np.ndarray:
        internal = np.asarray(internal, dtype=float)
        if self.mode == "none":
            return internal
        params = np.empty_like(internal)
        if self.mode == "exp":
            positive_idx = [0, 1, 2, 4]
            for idx in positive_idx:
                params[idx] = float(
                    np.clip(np.exp(internal[idx]), self.lb[idx], self.ub[idx])
                )
            params[3] = float(_sigmoid_forward(internal[3], self.lb[3], self.ub[3]))
            return params
        # sigmoid
        for i in range(len(internal)):
            params[i] = float(_sigmoid_forward(internal[i], self.lb[i], self.ub[i]))
        return params

    def within_bounds(self, params: np.ndarray) -> bool:
        return bool(np.all(params >= self.lb) and np.all(params <= self.ub))

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        if self.mode == "none":
            return self.lb, self.ub
        lower, upper = np.full(5, -np.inf), np.full(5, np.inf)
        if self.mode == "exp":
            idx = [0, 1, 2, 4]
            lower[idx], upper[idx] = np.log(self.lb[idx]), np.log(self.ub[idx])
        return lower, upper


def _spreads(df: pd.DataFrame) -> np.ndarray:
    if not {"bid", "ask"}.issubset(df.columns):
        raise ValueError("Bid and ask are required for bidask weights")
    quotes = df[["bid", "ask"]].to_numpy(dtype=float)
    bid, ask = quotes.T
    if (
        not np.all(np.isfinite(quotes))
        or np.any(bid < 0)
        or np.any(ask <= 0)
        or np.any(ask < bid)
    ):
        raise ValueError("Expected finite, uncrossed quotes with bid >= 0 and ask > 0")
    return ask - bid


def _compute_weight_vector(
    df: pd.DataFrame, vegas: np.ndarray, mode: str
) -> np.ndarray:
    if mode == "vega":
        return 1.0 / np.maximum(vegas, 1e-6)
    if mode == "bidask":
        return 1.0 / np.maximum(_spreads(df), 1e-4)
    if mode != "iv":
        raise ValueError("Choose iv, vega or bidask weighting")
    return 1.0 / np.maximum(df["mid_iv"].to_numpy(), 1e-3)


def trade_date(values: pd.Series):
    """Require one valuation date before selecting any contracts."""
    dates = pd.to_datetime(values, format="%Y-%m-%d").dt.date
    if dates.isna().any() or dates.nunique() != 1:
        raise ValueError("Input surface must contain exactly one trade date")
    return dates.iloc[0]


def _prepare_surface(df: pd.DataFrame, fast: bool) -> pd.DataFrame:
    df = df.copy()
    numeric = ["ttm_years", "spot", "strike", "r", "q", "mid_iv"]
    required = numeric + ["date", "put_call"]
    missing = set(required).difference(df.columns)
    if missing:
        raise ValueError("Missing surface columns: " + ", ".join(sorted(missing)))
    df["date"] = trade_date(df["date"])
    df["put_call"] = df["put_call"].astype(str).str.lower()
    if not df["put_call"].isin(["call", "put"]).all():
        raise ValueError("put_call must be call or put")
    df[numeric] = df[numeric].astype(float)
    for key in numeric:
        if not np.isfinite(df[key]).all() or (
            key not in {"r", "q"} and (df[key] <= 0).any()
        ):
            raise ValueError(f"Missing or invalid {key} on the input surface")
    contract = ["ttm_years", "strike", "put_call"]
    if df.duplicated(contract).any():
        raise ValueError("Expected one row per expiry, strike and option side")
    if fast:
        # Select the three lowest and three highest distinct strikes per expiry.
        # Dense ranks keep both sides of a strike and avoid overlapping rows.
        strikes = df.groupby("ttm_years")["strike"]
        left = strikes.rank(method="dense") <= 3
        right = strikes.rank(method="dense", ascending=False) <= 3
        df = df.loc[left | right].sort_values(contract, ignore_index=True)
    if len(df[["ttm_years", "strike"]].drop_duplicates()) < 5:
        raise ValueError(
            "A five-parameter fit requires at least five distinct expiry/strike pairs"
        )
    return df


def _require_time_value(price: float, a: float, b: float, is_call: bool) -> None:
    lower = max(a - b if is_call else b - a, 0.0)
    upper = a if is_call else b
    if not min(price - lower, upper - price) > 1e-10 * max(a, b):
        raise ArithmeticError(
            "Price too close to a bound to resolve implied volatility"
        )


def _surface_market_prices(df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
    prices = []
    vegas = []
    for row in df.itertuples(index=False):
        a, b = _discounted(row.spot, row.strike, row.r, row.q, row.ttm_years)
        sqrtT = math.sqrt(row.ttm_years)
        stdev = row.mid_iv * sqrtT
        is_call = row.put_call == "call"
        price = _black(a, b, stdev, is_call)
        _require_time_value(price, a, b, is_call)
        prices.append(price)
        d1 = (math.log(a) - math.log(b)) / stdev + 0.5 * stdev
        vegas.append(a * sqrtT * math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi))
    return np.array(prices), np.array(vegas)


def _model_prices(df: pd.DataFrame, params: Params, fast: bool) -> np.ndarray:
    n_points = 96 if fast else 256
    phi_max = 90.0 if fast else 160.0
    model_prices = []
    for row in df.itertuples(index=False):
        market = row.spot, row.strike, row.r, row.q, row.ttm_years
        price = heston_call_price(*market, params, n_points=n_points, phi_max=phi_max)
        if row.put_call == "put":
            a, b = _discounted(*market)
            price -= a - b
        model_prices.append(price)
    return np.array(model_prices)


def _model_vols(df: pd.DataFrame, prices: np.ndarray) -> np.ndarray:
    vols = []
    if len(df) != len(prices):
        raise ValueError("Expected one model price per contract")
    for row, price in zip(df.itertuples(index=False), prices):
        market = row.spot, row.strike, row.r, row.q, row.ttm_years
        is_call = row.put_call == "call"
        _require_time_value(price, *_discounted(*market), is_call)
        vols.append(implied_vol_from_price(price, *market, is_call))
    return np.asarray(vols)


_LOWER = np.array([0.05, 0.0005, 0.05, -0.95, 0.0005])
_UPPER = np.array([8.0, 0.5, 2.5, -0.05, 0.5])


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x * x)))


def _residuals(
    params: Params,
    prices: np.ndarray,
    df: pd.DataFrame,
    metric: str,
    targets: np.ndarray,
    weights: np.ndarray,
) -> np.ndarray:
    if metric == "vol":
        errors = _model_vols(df, prices) - df["mid_iv"].to_numpy()
    elif metric == "price":
        errors = prices - targets
    else:
        raise ValueError("Expected price or vol loss")
    kappa, theta, sigma, rho, _ = params
    feller_violation = max(0.0, sigma * sigma - 2 * kappa * theta)
    rho_penalty = max(0.0, abs(rho) - 0.93)
    return np.concatenate(
        [weights * errors, [10.0 * feller_violation, 5.0 * rho_penalty]]
    )


def _check_fit(metrics: dict) -> None:
    if metrics["converged"] is not True or not all(
        math.isfinite(metrics[key]) and metrics[key] >= 0
        for key in (
            "rmse_price",
            "rmse_vol",
            "rmspe_vol_pct",
            "rmspe_price_pct",
            "cost",
        )
    ):
        raise ArithmeticError("Heston fit did not converge with finite errors")
    if not metrics["fast_mode"] and (
        metrics["rmse_vol"] > 0.5 or metrics["rmspe_price_pct"] > 50
    ):
        raise ArithmeticError("Heston calibration did not meet accuracy thresholds")


def calibrate_surface(
    df: pd.DataFrame, config: CalibrationConfig
) -> tuple[dict, pd.DataFrame, dict]:
    if any(
        not isinstance(n, (int, np.integer)) or n < 1
        for n in (config.retries, config.max_evals)
    ) or config.metric not in {"price", "vol"}:
        raise ValueError(
            "Use positive restart and evaluation counts and a price or vol metric"
        )
    if config.metric == "vol" and config.weight_mode != "iv":
        raise ValueError(
            "The vol metric uses iv weights. Choose price for vega or bidask weights."
        )
    if config.fast and config.weight_mode == "bidask":
        # A bad quote must not disappear just because a fast run omits its strike.
        _spreads(df)
    df_prepared = _prepare_surface(df, config.fast)
    market_prices, vegas = _surface_market_prices(df_prepared)
    weights = _compute_weight_vector(df_prepared, vegas, config.weight_mode)
    market_iv = df_prepared["mid_iv"].to_numpy()
    lb, ub = _LOWER, _UPPER
    seeds = [
        np.array([1.5, 0.05, 0.4, -0.6, 0.04]),
        np.array([2.5, 0.08, 0.6, -0.7, 0.08]),
        np.array([0.8, 0.03, 0.3, -0.4, 0.02]),
    ]

    transform = ParameterTransform(config.param_transform, lb, ub)
    bounds = transform.bounds()
    rng = np.random.default_rng(config.seed)
    best_metrics = None
    attempts: list[dict] = []

    def evaluate(z: np.ndarray) -> tuple[Params, np.ndarray, np.ndarray]:
        if not np.isfinite(z).all() or np.any(z < bounds[0]) or np.any(z > bounds[1]):
            raise ArithmeticError("Optimizer returned invalid coordinates")
        params_vec = transform.from_internal(z)
        if not transform.within_bounds(params_vec):
            raise ArithmeticError("Heston parameters outside calibration bounds")
        params: Params = tuple(map(float, params_vec))
        prices = _model_prices(df_prepared, params, config.fast)
        residuals = _residuals(
            params, prices, df_prepared, config.metric, market_prices, weights
        )
        if not np.isfinite(residuals).all():
            raise ArithmeticError("Nonfinite Heston residual")
        return params, prices, residuals

    def fit(z0: np.ndarray) -> dict:
        # Every valid evaluation returns N quote errors and two penalties.
        # An unresolved price aborts this restart. A fixed penalty can mimic a flat minimum.
        result = least_squares(
            lambda z: evaluate(z)[2], z0, bounds=bounds, max_nfev=config.max_evals
        )
        if (
            not result.success
            or result.status <= 0
            or result.nfev < 1
            or not np.isfinite(result.optimality)
            or not np.isfinite(result.jac).all()
        ):
            raise ArithmeticError(f"Optimizer did not converge: {result.message}")
        params, model_prices, residuals = evaluate(result.x)
        cost = float(0.5 * np.dot(residuals, residuals))
        if not np.array_equal(result.fun, residuals) or not math.isclose(
            float(result.cost), cost, rel_tol=1e-11
        ):
            raise ArithmeticError("Optimizer and repriced loss disagree")
        model_vols = _model_vols(df_prepared, model_prices)
        kappa, theta, sigma, rho, v0 = params
        vol_error = model_vols - market_iv
        price_error = model_prices - market_prices
        rmspe_vol = _rms(vol_error / np.maximum(market_iv, 1e-8))
        rmspe_price = _rms(price_error / np.maximum(market_prices, 1e-4))
        metrics = {
            "params": dict(zip(("kappa", "theta", "sigma", "rho", "v0"), params)),
            "rmse_price": _rms(price_error),
            "rmse_vol": _rms(vol_error),
            "rmspe_price": rmspe_price,
            "rmspe_price_pct": 100 * rmspe_price,
            "rmspe_vol": rmspe_vol,
            "rmspe_vol_pct": 100 * rmspe_vol,
            "feller": 2 * kappa * theta - sigma * sigma,
            "n_obs": int(len(df_prepared)),
            "n_strikes": int(df_prepared["strike"].nunique()),
            "n_maturities": int(df_prepared["ttm_years"].nunique()),
            "converged": bool(result.success),
            "cost": cost,
            "nit": int(result.nfev),
            "fast_mode": config.fast,
            "metric": config.metric,
            "weight_mode": config.weight_mode,
            "param_transform": config.param_transform,
            "date": df_prepared["date"].iloc[0].isoformat(),
        }
        _check_fit(metrics)
        return metrics

    for trial in range(config.retries):
        base = np.clip(seeds[trial % len(seeds)], lb, ub)
        perturb = 1.0 + 0.15 * rng.standard_normal(size=5)
        candidate = np.clip(base * perturb, lb, ub)
        z0 = transform.to_internal(candidate)
        try:
            with np.errstate(
                over="raise", divide="raise", invalid="raise", under="ignore"
            ):
                metrics = fit(z0)
        except (ValueError, ArithmeticError, RuntimeError) as exc:
            attempts.append({"success": False, "reason": str(exc)})
            continue
        attempts.append(
            {
                "success": True,
                **{
                    k: metrics[k]
                    for k in ("rmse_price", "rmse_vol", "feller", "nit", "cost")
                },
            }
        )
        if best_metrics is None or metrics["cost"] < best_metrics["cost"]:
            best_metrics = metrics

    if best_metrics is None:
        raise RuntimeError(
            f"No valid Heston fit in {config.retries} restart(s). Last failure: {attempts[-1]['reason']}"
        )
    diagnostics = {
        "weight_mode": config.weight_mode,
        "param_transform": config.param_transform,
        "attempts": attempts,
        "residual_norm": math.sqrt(2 * best_metrics["cost"]),
        "feller_violation": float(best_metrics["feller"]) < 0.0,
    }
    diagnostics["retry_failures"] = sum(
        1 for attempt in attempts if not attempt["success"]
    )
    diagnostics["warnings"] = []
    if config.feller_warn and diagnostics["feller_violation"]:
        diagnostics["warnings"].append(
            f"WARNING: Feller condition violated ({best_metrics['feller']:.5g}) for {best_metrics['date']}"
        )
    return best_metrics, df_prepared, diagnostics


def _sparse_fit(df: pd.DataFrame, title: str, output_path: Path) -> None:
    """Keep strike and side visible when too few observations define a smile."""
    rows = [
        ["Years left", "Strike", "Option", "Input IV", "Fitted IV", "Fit − input (bp)"]
    ]
    for row in df.sort_values(["ttm_years", "strike", "put_call"]).itertuples():
        error = round(10000 * (row.model_iv - row.mid_iv), 2)
        rows.append(
            [
                f"{row.ttm_years:.6g}",
                f"{row.strike:.8g}",
                row.put_call.title(),
                f"{row.mid_iv:.3%}",
                f"{row.model_iv:.3%}",
                f"{error:+.2f}" if error else "0.00",
            ]
        )
    fig, ax = plt.subplots(figsize=(9.2, 0.95 + 0.34 * len(rows)), layout="constrained")
    try:
        ax.set_axis_off()
        ax.set_title(title, loc="left", fontsize=14, pad=12)
        table = ax.table(
            cellText=rows,
            colWidths=[1.1, 1.35, 1, 1.3, 1.3, 1.8],
            bbox=[0, 0, 1, 1],
        )
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        for (i, j), cell in table.get_celld().items():
            cell.visible_edges = "B"
            cell.set_edgecolor("#ced9d6")
            cell.PAD = 0.055
            cell.get_text().set_ha("left" if j == 2 else "right")
            if i == 0:
                cell.get_text().set(color="#135747", weight="bold")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_path, dpi=180)
    finally:
        plt.close(fig)


def _plot_smiles(
    df: pd.DataFrame,
    model_vols: Iterable[float],
    output_path: Path,
    *,
    fast: bool = False,
) -> None:
    df = df.copy()
    df["model_iv"] = list(model_vols)
    # A fast fit may omit every strike in the middle of a smile. Show only
    # the contracts actually fitted. Never connect calls and puts as one curve.
    smiles = df.groupby(["ttm_years", "put_call"], sort=True)
    title = f"Heston fit for {df['date'].iloc[0]}" + (" (fast mode)" if fast else "")
    if len(df) <= 18 and smiles.size().median() < 3:
        _sparse_fit(df, title, output_path)
        return
    compact = smiles.ngroups > 8
    groups = df.groupby("put_call", sort=True) if compact else smiles
    cols = min(2, groups.ngroups)
    rows = (groups.ngroups + cols - 1) // cols
    fig, axes = plt.subplots(
        rows,
        cols,
        figsize=(9 if cols == 2 else 6, 1.3 + 2.7 * rows),
        sharex=True,
        sharey=True,
        squeeze=False,
        layout="constrained",
    )
    try:
        for ax, (key, frame) in zip(axes.flat, groups):
            x, y, fitted = frame["strike"], frame["mid_iv"], frame["model_iv"]
            if compact:
                # Bound the image size on large chains. Each point still
                # represents one contract, with equality on the diagonal.
                side = key
                bottom = min(df["mid_iv"].min(), df["model_iv"].min())
                top = max(df["mid_iv"].max(), df["model_iv"].max())
                ax.plot([bottom, top], [bottom, top], color="#586875", linestyle="--")
                ax.plot(y, fitted, ".", color="#13634d", markersize=5)
                ax.xaxis.set_major_formatter(PercentFormatter(1.0))
                label = f"{side.title()}s across all expiries"
            else:
                expiry, side = key
                ax.vlines(x, y, fitted, color="#667584", linewidth=1)
                ax.plot(
                    x,
                    y,
                    "o",
                    color="#354960",
                    markerfacecolor="none",
                    markersize=8,
                    markeredgewidth=1.3,
                )
                ax.plot(x, fitted, ".", color="#13634d", markersize=6)
                label = f"{side.title()}s, {expiry:.5g} yr to expiry"
            ax.set_title(label, loc="left", fontsize=11)
            ax.yaxis.set_major_formatter(PercentFormatter(1.0))
            ax.grid(axis="y", alpha=0.25)
            ax.spines[["top", "right"]].set_visible(False)
        if groups.ngroups % cols:
            axes[-1, -1].set_visible(False)
            axes[-2, -1].tick_params(labelbottom=True)
        fig.supxlabel("Input volatility" if compact else "Strike", fontsize=11)
        fig.supylabel(
            "Fitted volatility" if compact else "Annualized implied volatility",
            fontsize=11,
        )
        subtitle = (
            "The dashed line marks an exact fit."
            if compact
            else "Open circles show input volatilities. Dots show fitted values."
        )
        fig.suptitle(f"{title}\n{subtitle}", fontsize=13)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_path, dpi=180)
    finally:
        plt.close(fig)


def save_calibration_outputs(
    df: pd.DataFrame,
    metrics: dict,
    output_dir: Path,
    fast: bool,
    *,
    staged: dict[Path, Path] | None = None,
) -> dict:
    params = metrics["params"]
    params_tuple: Params = (
        float(params["kappa"]),
        float(params["theta"]),
        float(params["sigma"]),
        float(params["rho"]),
        float(params["v0"]),
    )
    _check_fit(metrics)
    if fast != metrics["fast_mode"] or not ParameterTransform(
        "none", _LOWER, _UPPER
    ).within_bounds(np.array(params_tuple)):
        raise ValueError("Calibration mode or parameters do not match a valid fit")
    model_prices = _model_prices(df, params_tuple, fast=fast)
    model_vols = _model_vols(df, model_prices).tolist()
    targets, vegas = _surface_market_prices(df)
    weights = _compute_weight_vector(df, vegas, metrics["weight_mode"])
    residuals = _residuals(
        params_tuple, model_prices, df, metrics["metric"], targets, weights
    )
    cost = float(0.5 * np.dot(residuals, residuals))
    if (
        metrics["date"] != trade_date(df["date"]).isoformat()
        or not math.isclose(metrics["cost"], cost, rel_tol=1e-10, abs_tol=1e-20)
        or metrics["n_obs"] != len(df)
        or not math.isclose(
            metrics["rmse_price"],
            _rms(model_prices - targets),
            rel_tol=1e-10,
            abs_tol=1e-12,
        )
        or not math.isclose(
            metrics["rmse_vol"],
            _rms(model_vols - df["mid_iv"].to_numpy()),
            rel_tol=1e-10,
            abs_tol=1e-12,
        )
    ):
        raise ValueError("Surface and repriced calibration errors disagree")
    params_path, fig_path, csv_path = dated_files(output_dir, df["date"].iloc[0])

    # Record the published filenames in JSON even while drawing into staging.
    def write_to(path: Path) -> Path:
        return path if staged is None else staged[path]

    market_iv = df["mid_iv"].to_numpy()
    abs_vol_error = np.abs(np.array(model_vols) - market_iv)
    table = pd.DataFrame(
        {
            "strike": df["strike"].to_numpy(),
            "ttm": df["ttm_years"].to_numpy(),
            "market_iv": market_iv,
            "model_iv": model_vols,
            "abs_error": abs_vol_error,
            "put_call": df["put_call"].to_numpy(),
        }
    )

    metrics_out = dict(metrics)
    metrics_out["figure"] = str(fig_path)
    metrics_out["table"] = str(csv_path)
    encoded = json.dumps(metrics_out, indent=2, allow_nan=False)
    _plot_smiles(df, model_vols, write_to(fig_path), fast=fast)
    table.to_csv(write_to(csv_path), index=False, float_format="%.17g")
    write_to(params_path).write_text(encoded + "\n")

    return {
        "params_path": params_path,
        "figure_path": fig_path,
        "table_path": csv_path,
        "model_vols": model_vols,
        "model_prices": model_prices,
    }


def add_fit_options(ap: argparse.ArgumentParser) -> None:
    ap.add_argument(
        "--metric",
        choices=["price", "vol"],
        default=CalibrationConfig.metric,
        help="Loss on price (default) or implied volatility",
    )
    ap.add_argument(
        "--fast",
        action="store_true",
        help="Keep up to three strikes at each end of every expiry, including both sides. Skip full-fit accuracy checks.",
    )
    ap.add_argument(
        "--seed",
        type=int,
        default=CalibrationConfig.seed,
        help="Reuse the same restart seed for each surface (default 7)",
    )
    ap.add_argument(
        "--retries",
        type=int,
        default=CalibrationConfig.retries,
        help="Number of starts per surface (default 4)",
    )
    ap.add_argument(
        "--max-evals",
        type=int,
        default=CalibrationConfig.max_evals,
        help="Max function evaluations per restart",
    )
    ap.add_argument(
        "--weight",
        choices=["iv", "vega", "bidask"],
        default=CalibrationConfig.weight_mode,
        help="Divide price errors by IV, vega or the bid/ask spread. Volatility fits require iv.",
    )
    ap.add_argument(
        "--feller-warn",
        action="store_true",
        help="Emit warning if Feller condition is violated",
    )
    ap.add_argument(
        "--param-transform",
        choices=["none", "exp", "sigmoid"],
        default=CalibrationConfig.param_transform,
        help="Internal transform used for optimizer stability",
    )
    ap.add_argument(
        "--skip-manifest", action="store_true", help="Suppress manifest updates"
    )


def fit_options(args: argparse.Namespace) -> CalibrationConfig:
    return CalibrationConfig(
        fast=args.fast,
        max_evals=args.max_evals,
        retries=args.retries,
        seed=args.seed,
        metric=args.metric,
        weight_mode=args.weight,
        feller_warn=args.feller_warn,
        param_transform=args.param_transform,
    )


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Fit a Heston surface to one date of implied volatilities."
    )
    ap.add_argument("--input", required=True, help="Normalized option surface CSV")
    ap.add_argument(
        "--output-dir",
        default=str(ARTIFACTS_ROOT / "heston"),
        help="Directory for calibration artifacts",
    )
    add_fit_options(ap)
    args = ap.parse_args()

    config = fit_options(args)
    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    day = trade_date(pd.read_csv(input_path, usecols=["date"])["date"])
    targets = list(dated_files(output_dir, day))
    with stage_report([input_path], targets, write_manifest=not args.skip_manifest) as (
        staged,
        sources,
    ):
        df = pd.read_csv(input_path)
        if trade_date(df["date"]) != day:
            raise ValueError("Input date changed before calibration")
        metrics, surface, diagnostics = calibrate_surface(df, config)
        metrics["diagnostics"] = diagnostics
        metrics["settings"] = asdict(config)
        warnings = diagnostics["warnings"]
        for warning in warnings:
            print(warning)

        metrics_with_input = dict(metrics)
        metrics_with_input["input"] = args.input
        outputs = save_calibration_outputs(
            surface, metrics_with_input, output_dir, args.fast, staged=staged
        )

        command = shlex.join([sys.executable] + sys.argv)
        manifest_entry = {
            "date": surface["date"].iloc[0].isoformat(),
            "input": args.input,
            "fast": bool(args.fast),
            "metric": args.metric,
            "seed": args.seed,
            "retries": args.retries,
            "max_evals": args.max_evals,
            "weight_mode": config.weight_mode,
            "param_transform": config.param_transform,
            "rmse_price": float(metrics["rmse_price"]),
            "rmse_vol": float(metrics["rmse_vol"]),
            "rmspe_price": float(metrics["rmspe_price"]),
            "rmspe_price_pct": float(metrics["rmspe_price_pct"]),
            "rmspe_vol": float(metrics["rmspe_vol"]),
            "rmspe_vol_pct": float(metrics["rmspe_vol_pct"]),
            "feller": float(metrics["feller"]),
            "n_obs": int(metrics["n_obs"]),
            "n_strikes": int(metrics["n_strikes"]),
            "n_maturities": int(metrics["n_maturities"]),
            "cost": float(metrics["cost"]),
            "nit": int(metrics["nit"]),
            "params": metrics["params"],
            "params_json": str(outputs["params_path"]),
            "figure": str(outputs["figure_path"]),
            "table": str(outputs["table_path"]),
            "inputs": sources,
            "csv_rows": int(len(surface)),
            "command": command,
            "diagnostics": diagnostics,
            "warnings": warnings,
        }
        if not args.skip_manifest:
            update_run(
                "heston",
                manifest_entry,
                append=True,
                id_field="date",
                staged_path=staged[MANIFEST_PATH],
            )

    params_path = outputs["params_path"]
    fig_path = outputs["figure_path"]
    csv_path = outputs["table_path"]
    print(f"Calibrated Heston params -> {params_path}")
    print(f"Smile figure -> {fig_path}")
    print(f"Data table -> {csv_path}")


if __name__ == "__main__":
    try:
        main()
    except (ArithmeticError, ValueError, RuntimeError, OSError) as exc:
        print(f"Heston calibration failed: {exc}", file=sys.stderr)
        sys.exit(2)
