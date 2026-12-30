#!/usr/bin/env python3
"""
Build a single source of truth for headline metrics directly from committed
artifacts. The script is intentionally defensive: if an artifact is missing or
its schema shifts, the script reports the error and exits before replacing
a prior receipt.

Outputs (default paths under docs/artifacts/):
  - metrics_summary.json (structured, machine-readable)
  - metrics_summary.md (human-readable, rendered from the JSON)
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import benchmark_protocol as native
import frozen_regression
import numpy as np
import pandas as pd
from manifest_utils import (
    ARTIFACTS_ROOT,
    MANIFEST_PATH,
    describe_inputs,
    load_manifest,
    update_run,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

# ---------- Required artifacts ----------


@dataclass(frozen=True)
class RequiredArtifact:
    name: str
    relative_path: Path
    kind: str = "csv"  # csv, json, or file
    required_columns: Tuple[str, ...] = ()
    required_keys: Tuple[str, ...] = ()


REQUIRED_ARTIFACTS: Tuple[RequiredArtifact, ...] = (
    RequiredArtifact(
        name="tri_engine_agreement",
        relative_path=Path("tri_engine_agreement.csv"),
        required_columns=("bs_price", "mc_price", "pde_price"),
    ),
    RequiredArtifact(
        name="qmc_vs_prng_equal_time",
        relative_path=Path("qmc_vs_prng_equal_time.csv"),
        required_columns=("payoff", "rmse_ratio"),
    ),
    RequiredArtifact(
        name="pde_order_slope",
        relative_path=Path("pde_order_slope.csv"),
        required_columns=("nodes", "abs_error"),
    ),
    RequiredArtifact(
        name="ql_parity",
        relative_path=Path("ql_parity") / "ql_parity.csv",
        required_columns=(
            "category",
            "abs_diff_cents",
            "tenor_bucket",
            "moneyness_bucket",
            "vol_bucket",
        ),
    ),
    RequiredArtifact(
        name="bench_mc_paths",
        relative_path=Path("bench") / "bench_mc_paths.csv",
        required_columns=("threads", "paths_per_sec"),
    ),
    RequiredArtifact(
        name="bench_mc_equal_time",
        relative_path=Path("bench") / "bench_mc_equal_time.csv",
        required_columns=("payoff", "method", "time_scaled_error"),
    ),
    RequiredArtifact(
        name="wrds_agg_pricing",
        relative_path=Path("wrds") / "wrds_agg_pricing.csv",
        required_columns=(
            "iv_rmse_volpts_vega_wt",
            "iv_mae_volpts_vega_wt",
            "price_rmse_ticks",
            "iv_mae_bps",
            "price_mae_ticks",
        ),
    ),
    RequiredArtifact(
        name="wrds_agg_oos",
        relative_path=Path("wrds") / "wrds_agg_oos.csv",
        required_columns=("iv_mae_bps", "price_mae_ticks"),
    ),
    RequiredArtifact(
        name="wrds_agg_pnl",
        relative_path=Path("wrds") / "wrds_agg_pnl.csv",
        required_columns=("mean_ticks", "mean_pnl", "pnl_sigma"),
    ),
)

REQUIRED_ARTIFACTS_BY_NAME: Dict[str, RequiredArtifact] = {
    item.name: item for item in REQUIRED_ARTIFACTS
}


NATIVE_TABLES = (
    RequiredArtifact(
        "bench_mc_pairs",
        Path("bench/bench_mc_pairs.csv"),
        required_columns=(*native.PAIR_FIELDS, native.SOURCE),
    ),
    RequiredArtifact(
        "bench_mc_replicates",
        Path("bench/bench_mc_replicates.csv"),
        required_columns=(*native.PRICE_FIELDS, native.SOURCE),
    ),
)


def _uses_native_tables(root: Path) -> bool:
    if any((root / item.relative_path).exists() for item in NATIVE_TABLES):
        return True
    raw = root / "bench/bench_mc.json"
    if not raw.exists():
        return False
    # A newly timed run may have failed before exporting either CSV. Never
    # substitute the old throughput and equal-time tables in that case.
    try:
        rows = json.loads(raw.read_text())["benchmarks"]
        return not rows or any(row["name"].startswith("MC/") for row in rows)
    except (ValueError, TypeError, KeyError):
        return True


def _requirements(root: Path) -> Tuple[RequiredArtifact, ...]:
    if not _uses_native_tables(root):
        return REQUIRED_ARTIFACTS
    return (
        tuple(
            item
            for item in REQUIRED_ARTIFACTS
            if item.name not in ("bench_mc_paths", "bench_mc_equal_time")
        )
        + NATIVE_TABLES
    )


# ---------- Helpers ----------


def _safe_load_csv(path: Path) -> Tuple[pd.DataFrame | None, str | None]:
    if not path.exists():
        return None, "file not found"
    try:
        return pd.read_csv(path), None
    except Exception as exc:  # pragma: no cover - defensive guard
        return None, str(exc)


def _rel_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except Exception:
        return str(path)


def _status_block(
    status: str,
    source: Path,
    metrics: Dict[str, Any] | None = None,
    reason: str | None = None,
    notes: List[str] | None = None,
) -> Dict[str, Any]:
    block: Dict[str, Any] = {
        "status": status,
        "source": _rel_path(source),
    }
    if metrics is not None:
        block["metrics"] = metrics
    if reason:
        block["reason"] = reason
    if notes:
        block["notes"] = notes
    return block


def _weighted_average(values: pd.Series, weights: pd.Series | None) -> float | None:
    if weights is None or weights.empty or weights.shape != values.shape:
        return float(values.mean()) if len(values) else None
    weight_sum = float(np.sum(weights))
    if weight_sum <= 0:
        return float(values.mean()) if len(values) else None
    return float(np.sum(values * weights) / weight_sum)


def _regression_slope(x: np.ndarray, y: np.ndarray) -> Tuple[float, float]:
    """Return (slope, r2) for y ~ a*x + b using least squares."""

    coeffs, residuals, _, _, _ = np.polyfit(x, y, 1, full=True)
    slope, intercept = coeffs
    pred = slope * x + intercept
    ss_res = float(residuals[0]) if len(residuals) else float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return float(slope), float(r2)


def _required_artifact(name: str) -> RequiredArtifact:
    try:
        return REQUIRED_ARTIFACTS_BY_NAME[name]
    except KeyError as exc:
        raise KeyError(f"Required artifact not registered: {name}") from exc


def _required_path(name: str, artifacts_root: Path) -> Path:
    return artifacts_root / _required_artifact(name).relative_path


def _validate_required_artifacts(artifacts_root: Path, wrds_parent: Path) -> List[str]:
    errors: List[str] = []
    for req in _requirements(artifacts_root):
        parent = (
            wrds_parent if req.relative_path.parent == Path("wrds") else artifacts_root
        )
        path = parent / req.relative_path
        if not path.exists():
            hint = f"expected {req.kind}"
            if req.required_columns:
                hint += f" with columns {', '.join(req.required_columns)}"
            if req.required_keys:
                hint += f" with keys {', '.join(req.required_keys)}"
            errors.append(f"missing required artifact: {path} ({hint})")
            continue
        if req.kind == "csv":
            try:
                df = pd.read_csv(path)
            except Exception as exc:
                errors.append(f"failed to read required artifact: {path} ({exc})")
                continue
            if req.required_columns:
                missing = [col for col in req.required_columns if col not in df.columns]
                if missing:
                    errors.append(
                        f"required artifact missing columns: {path} (missing {', '.join(missing)})"
                    )
        elif req.kind == "json":
            try:
                payload = json.loads(path.read_text())
            except Exception as exc:
                errors.append(f"failed to read required artifact: {path} ({exc})")
                continue
            if req.required_keys:
                missing = [key for key in req.required_keys if key not in payload]
                if missing:
                    errors.append(
                        f"required artifact missing keys: {path} (missing {', '.join(missing)})"
                    )
        else:
            try:
                path.read_bytes()
            except Exception as exc:
                errors.append(f"failed to read required artifact: {path} ({exc})")
    if _uses_native_tables(artifacts_root) and not errors:
        try:
            native.read_tables(artifacts_root / "bench")
        except (ValueError, TypeError, KeyError, OSError) as exc:
            errors.append(f"invalid native benchmark results ({exc})")
    return errors


# ---------- Metric extractors ----------


def tri_engine_metrics(path: Path) -> Dict[str, Any]:
    df, err = _safe_load_csv(path)
    if df is None:
        return _status_block(
            "missing" if err == "file not found" else "parse_error", path, reason=err
        )

    required = set(_required_artifact("tri_engine_agreement").required_columns)
    if not required.issubset(df.columns):
        missing = ",".join(sorted(required - set(df.columns)))
        return _status_block("parse_error", path, reason=f"missing columns: {missing}")

    # Never count an unavailable price or uncertainty as a missed interval.
    numeric = ["bs_price", "mc_price", "pde_price"]
    if "mc_std_error" in df.columns:
        numeric.append("mc_std_error")
    values = df[numeric].apply(pd.to_numeric, errors="coerce")
    if values.empty or not np.isfinite(values.to_numpy(dtype=float)).all():
        return _status_block(
            "parse_error",
            path,
            reason="expected finite prices and any supplied standard errors",
        )
    if "mc_std_error" in values and (values["mc_std_error"] < 0).any():
        return _status_block(
            "parse_error", path, reason="negative Monte Carlo standard error"
        )
    df = values
    mc_error = np.abs(df["mc_price"] - df["bs_price"])
    pde_error = np.abs(df["pde_price"] - df["bs_price"])
    metrics: Dict[str, Any] = {
        "rows": int(len(df)),
        "max_abs_error_mc": float(mc_error.max()),
        "max_abs_error_pde": float(pde_error.max()),
    }

    if "mc_std_error" in df.columns:
        ci_low = df["mc_price"] - 1.96 * df["mc_std_error"]
        ci_high = df["mc_price"] + 1.96 * df["mc_std_error"]
        coverage = ((df["bs_price"] >= ci_low) & (df["bs_price"] <= ci_high)).mean()
        metrics["mc_ci_coverage_fraction"] = float(coverage)
        metrics["mc_ci_covers_bs"] = bool(np.isclose(coverage, 1.0))
    else:
        metrics["mc_ci_covers_bs"] = None
        metrics["mc_ci_coverage_fraction"] = None

    return _status_block("ok", path, metrics=metrics)


def qmc_vs_prng_metrics(path: Path) -> Dict[str, Any]:
    df, err = _safe_load_csv(path)
    if df is None:
        return _status_block(
            "missing" if err == "file not found" else "parse_error", path, reason=err
        )

    required = set(_required_artifact("qmc_vs_prng_equal_time").required_columns)
    if not required.issubset(df.columns):
        missing = ",".join(sorted(required - set(df.columns)))
        return _status_block("parse_error", path, reason=f"missing columns: {missing}")

    payoffs: Dict[str, Any] = {}
    for payoff, group in df.groupby("payoff"):
        payoffs[str(payoff)] = {
            "rows": int(len(group)),
            "rmse_ratio_median": float(group["rmse_ratio"].median()),
            "rmse_ratio_min": float(group["rmse_ratio"].min()),
            "rmse_ratio_max": float(group["rmse_ratio"].max()),
        }

    metrics = {
        "rmse_ratio_overall_median": float(df["rmse_ratio"].median()),
        "payoffs": payoffs,
    }
    return _status_block("ok", path, metrics=metrics)


def pde_order_metrics(path: Path) -> Dict[str, Any]:
    df, err = _safe_load_csv(path)
    if df is None:
        return _status_block(
            "missing" if err == "file not found" else "parse_error", path, reason=err
        )

    required = set(_required_artifact("pde_order_slope").required_columns)
    if not required.issubset(df.columns):
        missing = ",".join(sorted(required - set(df.columns)))
        return _status_block("parse_error", path, reason=f"missing columns: {missing}")

    df = df[df["abs_error"] > 0]
    if df.empty:
        return _status_block("parse_error", path, reason="no positive abs_error rows")

    log_nodes = np.log(df["nodes"].to_numpy(dtype=float))
    log_err = np.log(df["abs_error"].to_numpy(dtype=float))
    slope, r2 = _regression_slope(log_nodes, log_err)

    finest_idx = df["nodes"].idxmax()
    finest_row = df.loc[finest_idx]
    metrics = {
        "rows": int(len(df)),
        "slope": float(slope),
        "r2": float(r2),
        "rmse_finest": float(finest_row["abs_error"]),
        "nodes_finest": int(finest_row["nodes"]),
    }
    if "timesteps" in df.columns:
        metrics["timesteps_finest"] = int(finest_row["timesteps"])

    return _status_block("ok", path, metrics=metrics)


def ql_parity_metrics(path: Path) -> Dict[str, Any]:
    df, err = _safe_load_csv(path)
    if df is None:
        return _status_block(
            "missing" if err == "file not found" else "parse_error", path, reason=err
        )

    required = set(_required_artifact("ql_parity").required_columns)
    if not required.issubset(df.columns):
        missing = ",".join(sorted(required - set(df.columns)))
        return _status_block("parse_error", path, reason=f"missing columns: {missing}")

    abs_diff = df["abs_diff_cents"].astype(float)
    by_cat = {}
    for cat, group in df.groupby("category"):
        by_cat[str(cat)] = {
            "max_abs_diff_cents": float(group["abs_diff_cents"].max()),
            "median_abs_diff_cents": float(group["abs_diff_cents"].median()),
            "p95_abs_diff_cents": float(group["abs_diff_cents"].quantile(0.95)),
            "rows": int(len(group)),
        }

    metrics: Dict[str, Any] = {
        "rows": int(len(df)),
        "max_abs_diff_cents_overall": float(abs_diff.max()),
        "median_abs_diff_cents_overall": float(abs_diff.median()),
        "p95_abs_diff_cents_overall": float(abs_diff.quantile(0.95)),
        "by_category": by_cat,
    }
    if "runtime_ratio" in df.columns:
        metrics["runtime_ratio_median"] = float(df["runtime_ratio"].median())
        metrics["runtime_ratio_by_category"] = {
            str(cat): float(group["runtime_ratio"].median())
            for cat, group in df.groupby("category")
        }

    return _status_block("ok", path, metrics=metrics)


def _collapse_status(statuses: Iterable[str]) -> str:
    statuses = list(statuses)
    if any(s == "parse_error" for s in statuses):
        return "parse_error"
    if any(s == "missing" for s in statuses):
        return "missing"
    return "ok"


def benchmark_metrics(root: Path) -> Dict[str, Any]:
    if _uses_native_tables(root):
        folder = root / "bench"
        sources = {
            item.name: _rel_path(root / item.relative_path) for item in NATIVE_TABLES
        }
        try:
            rates, prices = native.read_tables(folder)
        except (ValueError, TypeError, KeyError, OSError) as exc:
            return {"status": "parse_error", "sources": sources, "reason": str(exc)}
        return {
            "status": "ok",
            "protocol": native.PROTOCOL,
            "sources": sources,
            native.SOURCE: rates.iloc[0][native.SOURCE],
            "throughput": rates[list(native.PAIR_FIELDS)].to_dict("records"),
            "replicates": prices[list(native.PRICE_FIELDS)].to_dict("records"),
        }
    mc_paths_path = _required_path("bench_mc_paths", root)
    mc_equal_time_path = _required_path("bench_mc_equal_time", root)

    mc_block: Dict[str, Any] | None = None
    df_mc, err_mc = _safe_load_csv(mc_paths_path)
    if df_mc is None:
        mc_block = _status_block(
            "missing" if err_mc == "file not found" else "parse_error",
            mc_paths_path,
            reason=err_mc,
        )
    else:
        try:
            base = df_mc.loc[df_mc["threads"] == 1].iloc[0]
            max_threads_row = df_mc.loc[df_mc["threads"].idxmax()]
            mc_block = _status_block(
                "ok",
                mc_paths_path,
                metrics={
                    "paths_per_sec_1t": float(base["paths_per_sec"]),
                    "paths_per_sec_max_threads": float(
                        max_threads_row["paths_per_sec"]
                    ),
                    "threads_max": int(max_threads_row["threads"]),
                    "speedup_max_threads": float(
                        max_threads_row.get("speedup", np.nan)
                    ),
                    "efficiency_max_threads": float(
                        max_threads_row.get("efficiency", np.nan)
                    ),
                },
            )
        except Exception as exc:  # pragma: no cover - defensive guard
            mc_block = _status_block("parse_error", mc_paths_path, reason=str(exc))

    equal_time_block: Dict[str, Any] | None = None
    df_eq, err_eq = _safe_load_csv(mc_equal_time_path)
    if df_eq is None:
        equal_time_block = _status_block(
            "missing" if err_eq == "file not found" else "parse_error",
            mc_equal_time_path,
            reason=err_eq,
        )
    else:
        payoffs: Dict[str, Any] = {}
        try:
            for payoff, group in df_eq.groupby("payoff"):
                prng = group.loc[
                    group["method"].str.upper() == "PRNG", "time_scaled_error"
                ]
                qmc = group.loc[
                    group["method"].str.upper() == "QMC", "time_scaled_error"
                ]
                ratio = None
                if not prng.empty and not qmc.empty:
                    ratio = float(prng.mean() / qmc.mean())
                payoffs[str(payoff)] = {
                    "rows": int(len(group)),
                    "time_scaled_error_ratio_prng_over_qmc": ratio,
                }
            equal_time_block = _status_block(
                "ok",
                mc_equal_time_path,
                metrics={"payoffs": payoffs},
            )
        except Exception as exc:  # pragma: no cover - defensive guard
            equal_time_block = _status_block(
                "parse_error", mc_equal_time_path, reason=str(exc)
            )

    blocks = {"mc_paths": mc_block, "mc_equal_time": equal_time_block}
    overall_status = _collapse_status(
        b.get("status", "missing") for b in blocks.values()
    )
    return {
        "status": overall_status,
        "protocol": "legacy",
        "sources": {
            "mc_paths": _rel_path(mc_paths_path),
            "mc_equal_time": _rel_path(mc_equal_time_path),
        },
        **blocks,
    }


def _wrds_bundle_label(pricing_df: pd.DataFrame | None) -> str:
    labels = ["source_today", "source_next"]
    if pricing_df is None or pricing_df.empty or not set(labels).issubset(pricing_df):
        return "source unverified"
    data = pricing_df[labels]
    if data.isna().any().any():
        return "source unverified"
    sources = {str(value) for value in data.to_numpy().flat}
    if not sources <= {"sample", "wrds", "local", "cache"}:
        return "source unverified"
    if sources == {"sample"}:
        return "sample bundle regression harness"
    if sources == {"local"}:
        return "local WRDS stash"
    if sources == {"wrds"}:
        return "live WRDS"
    if sources == {"cache"}:
        return "WRDS cache"
    if "sample" in sources:
        return f"mixed (sample + {', '.join(sorted(sources - {'sample'}))})"
    return f"mixed ({', '.join(sorted(sources))})"


def wrds_metrics(root: Path) -> Dict[str, Any]:
    pricing_path = _required_path("wrds_agg_pricing", root)
    oos_path = _required_path("wrds_agg_oos", root)
    pnl_path = _required_path("wrds_agg_pnl", root)

    blocks: Dict[str, Any] = {}
    statuses: List[str] = []

    pricing_df, pricing_err = _safe_load_csv(pricing_path)
    if pricing_df is None:
        blocks["bundle"] = _wrds_bundle_label(None)
        blocks["pricing"] = _status_block(
            "missing" if pricing_err == "file not found" else "parse_error",
            pricing_path,
            reason=pricing_err,
        )
        statuses.append(blocks["pricing"]["status"])
    else:
        blocks["bundle"] = _wrds_bundle_label(pricing_df)
        metrics = {
            "rows": int(len(pricing_df)),
            "median_iv_rmse_volpts_vega_wt": float(
                pricing_df["iv_rmse_volpts_vega_wt"].median()
            ),
            "median_iv_mae_volpts_vega_wt": float(
                pricing_df["iv_mae_volpts_vega_wt"].median()
            ),
            "median_price_rmse_ticks": float(pricing_df["price_rmse_ticks"].median()),
            "median_iv_mae_bps": float(pricing_df["iv_mae_bps"].median()),
            "median_price_mae_ticks": float(pricing_df["price_mae_ticks"].median()),
        }
        blocks["pricing"] = _status_block("ok", pricing_path, metrics=metrics)
        statuses.append("ok")

    oos_df, oos_err = _safe_load_csv(oos_path)
    if oos_df is None:
        blocks["oos"] = _status_block(
            "missing" if oos_err == "file not found" else "parse_error",
            oos_path,
            reason=oos_err,
        )
        statuses.append(blocks["oos"]["status"])
    else:
        weights = oos_df["weight"] if "weight" in oos_df.columns else None
        metrics = {
            "rows": int(len(oos_df)),
            "weighted_iv_mae_bps": _weighted_average(oos_df["iv_mae_bps"], weights),
            "weighted_price_mae_ticks": _weighted_average(
                oos_df["price_mae_ticks"], weights
            ),
        }
        blocks["oos"] = _status_block("ok", oos_path, metrics=metrics)
        statuses.append("ok")

    pnl_df, pnl_err = _safe_load_csv(pnl_path)
    if pnl_df is None:
        blocks["pnl"] = _status_block(
            "missing" if pnl_err == "file not found" else "parse_error",
            pnl_path,
            reason=pnl_err,
        )
        statuses.append(blocks["pnl"]["status"])
    else:
        metrics = {
            "rows": int(len(pnl_df)),
            "mean_pnl_ticks": float(pnl_df["mean_ticks"].mean()),
            "mean_pnl": float(pnl_df["mean_pnl"].mean()),
            "median_pnl_sigma": float(pnl_df["pnl_sigma"].median()),
        }
        blocks["pnl"] = _status_block("ok", pnl_path, metrics=metrics)
        statuses.append("ok")

    overall = _collapse_status(statuses) if statuses else "missing"
    blocks["status"] = overall
    return blocks


# ---------- Markdown rendering ----------


def _fmt(value: Any) -> str:
    if value is None or not math.isfinite(value):
        return "unavailable"
    return f"{value:.6g}"


def _label(value: str) -> str:
    """Keep table separators, links, markup and line breaks out of data labels."""
    return re.sub(r"[^\w .()/+-]+", " ", value).strip().capitalize() or "Unspecified"


def _prices(m: Dict[str, Any]) -> list[str]:
    rows = m["rows"]
    lines = [
        "Both methods use Black–Scholes as the reference. "
        "Each row reports the largest absolute error in price units.",
        "",
        "| Method | Largest error |",
        "| --- | ---: |",
        f"| Monte Carlo | {_fmt(m['max_abs_error_mc'])} |",
        f"| Finite differences | {_fmt(m['max_abs_error_pde'])} |",
    ]
    share = m.get("mc_ci_coverage_fraction")
    if share is None:
        return lines + [
            "",
            "The input gives prices without Monte Carlo standard errors.",
        ]
    return lines + [
        "",
        f"The Black–Scholes price was within 1.96 reported standard errors of the "
        f"Monte Carlo estimate in {round(share*rows)} of {rows} cases. "
        "Each interval describes sampling uncertainty for one price.",
    ]


def _sampling(m: Dict[str, Any]) -> list[str]:
    lines = [
        "The Python projection divides the standard deviation of the pseudorandom "
        "estimates by that of the Sobol estimates at the same time budget. "
        "A ratio above one means the Sobol estimates vary less. "
        "Neither estimate of dispersion measures pricing bias.",
        "",
        "Both projections assume the standard deviation falls with the inverse square "
        "root of the budget. The ratio therefore repeats across budgets by construction.",
        "",
        "| Payoff | Median ratio across budgets |",
        "| --- | ---: |",
    ]
    for payoff, row in sorted(m["payoffs"].items()):
        lines.append(f"| {_label(payoff)} | {_fmt(row['rmse_ratio_median'])} |")
    return lines


def _grid(m: Dict[str, Any]) -> list[str]:
    grid = f"{m['nodes_finest']} nodes"
    if m.get("timesteps_finest") is not None:
        grid += f" and {m['timesteps_finest']} time steps"
    return [
        f"The finest grid with a positive error used {grid}. Its absolute price error "
        f"was {_fmt(m['rmse_finest'])}.",
        "",
        f"The slope of log error against log node count was {_fmt(m['slope'])} "
        f"across {m['rows']} positive errors. When the space and time grids change "
        "together, the slope reflects both refinements.",
    ]


def _parity(m: Dict[str, Any]) -> list[str]:
    lines = [
        f"Across {m['rows']} comparisons, the median absolute price difference was "
        f"{_fmt(m['median_abs_diff_cents_overall'])} cents.",
        "",
        "| Contract | Largest gap (cents) |",
        "| --- | ---: |",
    ]
    for category, row in sorted(m["by_category"].items()):
        lines.append(f"| {_label(category)} | {_fmt(row['max_abs_diff_cents'])} |")
    lines.extend(
        [
            "",
            "Check expiry dates before interpreting a price gap. A rounded day count "
            "can change the time to expiry even when both contracts have the same quoted tenor.",
        ]
    )
    return lines


def _inputs(block: Dict[str, Any]) -> list[str]:
    label = block.get("bundle", "source unverified")
    if label == "sample bundle regression harness":
        return [
            "The dates identify model-generated test cases. The JSON file labels "
            "the sample as `sample bundle regression harness`."
        ]
    if label not in ("local WRDS stash", "live WRDS", "WRDS cache"):
        if isinstance(label, str) and label.startswith("mixed ("):
            return [
                "The pricing rows combine sources. The pooled error cannot describe any one source."
            ]
        return [
            "The pricing rows lack complete source labels. Identify the underlying data before interpreting the errors."
        ]
    pricing = block["pricing"]["metrics"]
    rmse = pricing.get("median_iv_rmse_volpts_vega_wt")
    if rmse is None or not math.isfinite(rmse):
        return ["The pricing rows have no finite median volatility error."]
    return [
        f"The pricing table identifies its source as {label}. "
        f"The median vega-weighted root mean squared error in implied volatility "
        f"was {_fmt(100*rmse)} volatility points. The JSON file stores volatility as a decimal."
    ]


def _render_benchmarks(block: Dict[str, Any]) -> list[str]:
    lines = [
        "The throughput test prices a one-step European call with one million antithetic pairs.",
        "",
        "| Threads | Pairs per second | Elapsed (ms) |",
        "| ---: | ---: | ---: |",
    ]
    for row in block["throughput"]:
        lines.append(
            f"| {row['threads']} | {row['pairs_per_sec']:,.0f} | {row['real_time_ms']:.3g} |"
        )
    lines.extend(
        [
            "",
            "Each price below averages 16 runs of 4,096 antithetic pairs on one thread. "
            "The standard error measures uncertainty in the mean across seeds or digital shifts. "
            "It cannot detect a bias shared by every run.",
            "",
            "Time covers all 16 runs. PRNG denotes pseudorandom sampling. Each Sobol run uses a digital shift.",
        ]
    )
    by_method = {(v["payoff"], v["method"]): v for v in block["replicates"]}
    for payoff, steps in native.STEPS.items():
        title = "Down-and-out" if payoff == "Barrier" else payoff
        lines += [
            "",
            f"### {title} call, {steps} {'step' if steps==1 else 'steps'}",
            "",
            "| Quantity | PRNG | Sobol |",
            "| --- | ---: | ---: |",
        ]
        for label, field, precision in [
            ("Price", "price", ".7g"),
            ("Std. error", "std_error", ".3g"),
            ("Time (ms)", "real_time_ms", ".3g"),
        ]:
            prices = [
                format(by_method[payoff, method][field], precision)
                for method in native.METHODS
            ]
            lines.append(f"| {label} | {prices[0]} | {prices[1]} |")
    return lines


def render_markdown(summary: Dict[str, Any]) -> str:
    """Use comparable units within a table and keep the complete record in JSON."""
    lines = ["# Option pricing checks"]
    if summary.get("manifest_git_sha") == frozen_regression.RUN_SHA:
        lines += [
            "",
            "The manifest points to the January 2026 archive. "
            "Regenerating this report does not rerun the pricing models.",
        ]
    sections = [
        ("tri_engine_agreement", "European calls", _prices),
        ("pde_order", "Grid refinement", _grid),
        ("ql_parity", "Comparison with QuantLib", _parity),
        ("qmc_vs_prng_equal_time", "Sampling at a fixed time budget", _sampling),
        ("benchmarks", "Simulation speed and uncertainty", None),
        ("wrds", "Calibration inputs", None),
    ]
    for key, title, table in sections:
        block = summary["metrics"].get(key)
        if block is None:
            continue
        anchor = key.replace("_", "-")
        lines += ["", f'<a name="{anchor}"></a>', "", f"## {title}", ""]
        if block.get("status") != "ok":
            message = (
                "A required input is missing."
                if block.get("status") == "missing"
                else "A required input could not be read."
            )
            lines.append(message + " Check the source and status in the JSON file.")
        elif table:
            lines.extend(table(block["metrics"]))
        elif key == "wrds":
            lines.extend(_inputs(block))
        elif block.get("protocol") == native.PROTOCOL:
            lines.extend(_render_benchmarks(block))
        else:
            lines.append(
                "The archived speed counter predates the correction to antithetic pair counts. "
                "Use the current native benchmark for throughput in antithetic pairs per second."
            )
    lines += [
        "",
        "## Source record",
        "",
        f"Snapshot timestamp `{summary['generated_at']}`.",
    ]
    commit = summary.get("manifest_git_sha")
    if commit and re.fullmatch("[a-fA-F0-9]{7,64}", str(commit)):
        lines += ["", f"Manifest revision `{commit}`."]
    lines += [
        "",
        "The companion JSON file records input paths, available protocol identifiers and full-precision results.",
    ]
    return "\n".join(lines).rstrip() + "\n"


# ---------- CLI ----------


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Generate artifact-derived metrics snapshot"
    )
    inputs = ap.add_mutually_exclusive_group()
    inputs.add_argument("--artifacts", type=Path, default=ARTIFACTS_ROOT)
    inputs.add_argument(
        "--frozen-regression",
        action="store_true",
        help="Use the four pinned sample CSVs with the checked-in numerical checks. "
        "Requires separate output files and leaves the manifest untouched.",
    )
    ap.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    ap.add_argument("--output-json", type=Path, default=None)
    ap.add_argument("--output-md", type=Path, default=None)
    ap.add_argument(
        "--skip-manifest", action="store_true", help="Do not update manifest.json"
    )
    return ap.parse_args()


def build_summary(
    artifacts_root: Path, manifest_path: Path, *, wrds_parent: Path | None = None
) -> Dict[str, Any]:
    manifest_info = load_manifest() if manifest_path.exists() else {}
    git_sha = None
    try:
        git_sha = manifest_info.get("git", {}).get("sha")
    except Exception:
        git_sha = None
    protocols = (
        manifest_info.get("protocols", {}) if isinstance(manifest_info, dict) else {}
    )

    tri_engine_path = _required_path("tri_engine_agreement", artifacts_root)
    qmc_path = _required_path("qmc_vs_prng_equal_time", artifacts_root)
    pde_path = _required_path("pde_order_slope", artifacts_root)
    ql_parity_path = _required_path("ql_parity", artifacts_root)

    metrics = {
        "tri_engine_agreement": tri_engine_metrics(tri_engine_path),
        "qmc_vs_prng_equal_time": qmc_vs_prng_metrics(qmc_path),
        "pde_order": pde_order_metrics(pde_path),
        "ql_parity": ql_parity_metrics(ql_parity_path),
        "benchmarks": benchmark_metrics(artifacts_root),
        "wrds": wrds_metrics(wrds_parent or artifacts_root),
    }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": _rel_path(artifacts_root),
        "manifest_path": _rel_path(manifest_path),
        "manifest_git_sha": git_sha,
        "protocols": protocols,
        "metrics": metrics,
    }


def main() -> None:
    args = parse_args()
    artifacts_root = args.artifacts.resolve()
    manifest_path = args.manifest.resolve()
    canonical_manifest = MANIFEST_PATH.resolve()
    if manifest_path != canonical_manifest:
        raise SystemExit(
            "metrics_summary requires canonical manifest at "
            f"{canonical_manifest} (got {manifest_path})"
        )
    json_out = (args.output_json or artifacts_root / "metrics_summary.json").resolve()
    md_out = (args.output_md or artifacts_root / "metrics_summary.md").resolve()

    wrds_parent = artifacts_root
    if args.frozen_regression:
        if not args.output_json or not args.output_md:
            raise SystemExit(
                "Specify distinct --output-json and --output-md for frozen outputs"
            )
        frozen_regression.check_outputs(json_out, md_out)
        if manifest_path != (ARTIFACTS_ROOT / "manifest.json").resolve():
            raise SystemExit("The frozen snapshot requires the checked-in manifest")
        receipt = load_manifest()
        if receipt.get("git", {}).get("sha") != frozen_regression.RUN_SHA:
            raise SystemExit("The frozen snapshot requires the original run's manifest")
        wrds_parent = frozen_regression.checked_root().parent
        args.skip_manifest = True
    elif (artifacts_root / "wrds").resolve() == frozen_regression.ROOT:
        raise SystemExit("Use --frozen-regression for the pinned sample")

    # Do not overwrite a committed receipt when a new run lacks required inputs.
    errors = _validate_required_artifacts(artifacts_root, wrds_parent)
    if errors:
        for err in errors:
            print(f"[metrics_summary] ERROR: {err}", file=sys.stderr)
        raise SystemExit(2)

    summary = build_summary(artifacts_root, manifest_path, wrds_parent=wrds_parent)
    for key, block in summary["metrics"].items():
        if block.get("status") != "ok":
            problem = block.get("reason") or block.get("status")
            raise SystemExit(
                f"Cannot report {key} ({problem}). Prior outputs are unchanged."
            )
    if json_out.exists():
        try:
            prior = json.loads(json_out.read_text())
            prior_core = {k: v for k, v in prior.items() if k != "generated_at"}
            current_core = {k: v for k, v in summary.items() if k != "generated_at"}
            if prior_core == current_core and prior.get("generated_at"):
                summary["generated_at"] = prior["generated_at"]
        except Exception:
            pass

    # Prepare both formats before replacing a previous report.
    if json_out == md_out or manifest_path in {json_out, md_out}:
        raise SystemExit("Choose distinct paths for the two reports and the manifest")
    report = render_markdown(summary)
    payload = json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n"
    json_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.parent.mkdir(parents=True, exist_ok=True)

    json_out.write_text(payload, encoding="utf-8")
    md_out.write_text(report, encoding="utf-8")

    if not args.skip_manifest:
        inputs: List[str | Path] = [
            artifacts_root / item.relative_path
            for item in _requirements(artifacts_root)
        ]
        update_run(
            "metrics_snapshot",
            {
                "generated_at": summary["generated_at"],
                "artifacts_root": str(artifacts_root),
                "output_json": str(json_out),
                "output_md": str(md_out),
                "statuses": {k: v.get("status") for k, v in summary["metrics"].items()},
                "inputs": describe_inputs(inputs),
            },
        )

    print(f"Wrote {json_out}")
    print(f"Wrote {md_out}")


if __name__ == "__main__":
    main()
