#!/usr/bin/env python3
"""FAST test: generate metrics snapshot from committed artifacts.

This test ensures the snapshot script runs and the outputs contain the
required top-level blocks with status fields, guarding against silent
schema drift in artifacts.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
ARTIFACTS = REPO_ROOT / "docs" / "artifacts"
JSON_OUT = ARTIFACTS / "metrics_summary.json"
MD_OUT = ARTIFACTS / "metrics_summary.md"
MANIFEST_OUT = ARTIFACTS / "manifest.json"
CURRENT_RESULTS = REPO_ROOT / "project_state" / "CURRENT_RESULTS.md"


REQUIRED_KEYS = [
    "tri_engine_agreement",
    "qmc_vs_prng_equal_time",
    "pde_order",
    "ql_parity",
    "benchmarks",
    "wrds",
]


FLOAT_RE = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def run_snapshot(directory: Path) -> None:
    cmd = [
        sys.executable,
        str(REPO_ROOT / "scripts" / "generate_metrics_summary.py"),
        "--frozen-regression",
        "--manifest",
        str(MANIFEST_OUT),
        "--output-json",
        str(directory / "metrics_summary.json"),
        "--output-md",
        str(directory / "metrics_summary.md"),
    ]
    subprocess.run(cmd, check=True, cwd=REPO_ROOT)


def load_json(path: Path) -> Dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def assert_status_blocks(summary: Dict) -> None:
    metrics = summary.get("metrics")
    if not isinstance(metrics, dict):
        raise AssertionError("metrics key missing or not a dict")
    for key in REQUIRED_KEYS:
        if key not in metrics:
            raise AssertionError(f"missing metrics block: {key}")
        block = metrics[key]
        if "status" not in block:
            raise AssertionError(f"missing status in block {key}")
        if block["status"] not in {"ok", "missing", "parse_error"}:
            raise AssertionError(f"invalid status in block {key}: {block['status']}")


def _assert_close(label: str, actual: float, expected: float) -> None:
    if not math.isclose(actual, expected, rel_tol=1e-5, abs_tol=1e-8):
        raise AssertionError(
            f"{label} mismatch: current_results={actual} expected={expected}"
        )


def assert_current_results_matches_snapshot(summary: Dict) -> None:
    if not CURRENT_RESULTS.exists():
        raise AssertionError("CURRENT_RESULTS.md missing")
    text = CURRENT_RESULTS.read_text(encoding="utf-8")

    generated_at = summary.get("generated_at")
    manifest_sha = summary.get("manifest_git_sha")
    if not generated_at or generated_at not in text:
        raise AssertionError(
            f"CURRENT_RESULTS missing metrics_summary generated_at ({generated_at})"
        )
    if not manifest_sha or manifest_sha not in text:
        raise AssertionError(
            f"CURRENT_RESULTS missing manifest git SHA ({manifest_sha})"
        )
    results_sha_match = re.search(r"results_commit_sha:\s*([0-9a-f]{7,40})", text)
    manifest_sha_match = re.search(r"manifest_git_sha:\s*([0-9a-f]{7,40})", text)
    if not results_sha_match:
        raise AssertionError("CURRENT_RESULTS missing results_commit_sha")
    if not manifest_sha_match:
        raise AssertionError("CURRENT_RESULTS missing manifest_git_sha")
    results_sha = results_sha_match.group(1)
    manifest_sha_field = manifest_sha_match.group(1)
    if manifest_sha and manifest_sha_field != manifest_sha:
        raise AssertionError(
            "CURRENT_RESULTS manifest_git_sha does not match metrics_summary "
            f"manifest_git_sha ({manifest_sha_field} != {manifest_sha})"
        )
    if manifest_sha and results_sha != manifest_sha:
        raise AssertionError(
            "CURRENT_RESULTS results_commit_sha does not match metrics_summary "
            f"manifest_git_sha ({results_sha} != {manifest_sha})"
        )
    if "docs/artifacts/metrics_summary.md" not in text:
        raise AssertionError("CURRENT_RESULTS missing metrics_summary path reference")

    tri_match = re.search(
        rf"Tri-engine agreement: max\|MC-BS\|=({FLOAT_RE}), "
        rf"max\|PDE-BS\|=({FLOAT_RE}), MC CI covers BS=(True|False)",
        text,
    )
    if not tri_match:
        raise AssertionError("CURRENT_RESULTS missing tri-engine highlight metrics")
    tri_mc = float(tri_match.group(1))
    tri_pde = float(tri_match.group(2))
    tri_covers = tri_match.group(3) == "True"

    qmc_match = re.search(
        rf"QMC vs PRNG: median RMSE ratio=({FLOAT_RE}) "
        rf"\(asian median=({FLOAT_RE}); call median=({FLOAT_RE})\)",
        text,
    )
    if not qmc_match:
        raise AssertionError("CURRENT_RESULTS missing QMC vs PRNG highlight metrics")
    qmc_overall = float(qmc_match.group(1))
    qmc_asian = float(qmc_match.group(2))
    qmc_call = float(qmc_match.group(3))

    bench_match = re.search(
        rf"Benchmarks: MC paths/sec \(1t\)=({FLOAT_RE}), eff@max=({FLOAT_RE})",
        text,
    )
    if not bench_match:
        raise AssertionError("CURRENT_RESULTS missing benchmark highlight metrics")
    bench_paths = float(bench_match.group(1))
    bench_eff = float(bench_match.group(2))

    wrds_match = re.search(rf"WRDS: median iv_rmse=({FLOAT_RE})", text)
    if not wrds_match:
        raise AssertionError("CURRENT_RESULTS missing WRDS highlight metrics")
    wrds_iv_rmse = float(wrds_match.group(1))

    pde_match = re.search(
        rf"PDE order: slope=({FLOAT_RE}), rmse_finest=({FLOAT_RE})", text
    )
    if not pde_match:
        raise AssertionError("CURRENT_RESULTS missing PDE order highlight metrics")
    pde_slope = float(pde_match.group(1))
    pde_rmse = float(pde_match.group(2))

    ql_match = re.search(
        rf"QL parity: max diff=({FLOAT_RE}) cents, median=({FLOAT_RE}) cents, "
        rf"p95=({FLOAT_RE}) cents",
        text,
    )
    if not ql_match:
        raise AssertionError("CURRENT_RESULTS missing QL parity highlight metrics")
    ql_max = float(ql_match.group(1))
    ql_median = float(ql_match.group(2))
    ql_p95 = float(ql_match.group(3))

    try:
        tri_metrics = summary["metrics"]["tri_engine_agreement"]["metrics"]
        pde_metrics = summary["metrics"]["pde_order"]["metrics"]
        ql_metrics = summary["metrics"]["ql_parity"]["metrics"]
        qmc_metrics = summary["metrics"]["qmc_vs_prng_equal_time"]["metrics"]
        bench_metrics = summary["metrics"]["benchmarks"]["mc_paths"]["metrics"]
        wrds_metrics = summary["metrics"]["wrds"]["pricing"]["metrics"]
    except KeyError as exc:
        raise AssertionError(f"metrics_summary missing expected keys: {exc}") from exc

    _assert_close(
        "tri_engine.max_abs_error_mc",
        tri_mc,
        float(tri_metrics["max_abs_error_mc"]),
    )
    _assert_close(
        "tri_engine.max_abs_error_pde",
        tri_pde,
        float(tri_metrics["max_abs_error_pde"]),
    )
    if tri_covers != bool(tri_metrics["mc_ci_covers_bs"]):
        raise AssertionError(
            "tri_engine.mc_ci_covers_bs mismatch: "
            f"current_results={tri_covers} expected={tri_metrics['mc_ci_covers_bs']}"
        )

    _assert_close(
        "qmc_vs_prng.rmse_ratio_overall_median",
        qmc_overall,
        float(qmc_metrics["rmse_ratio_overall_median"]),
    )
    _assert_close(
        "qmc_vs_prng.asian.rmse_ratio_median",
        qmc_asian,
        float(qmc_metrics["payoffs"]["asian"]["rmse_ratio_median"]),
    )
    _assert_close(
        "qmc_vs_prng.call.rmse_ratio_median",
        qmc_call,
        float(qmc_metrics["payoffs"]["call"]["rmse_ratio_median"]),
    )
    _assert_close(
        "benchmarks.paths_per_sec_1t",
        bench_paths,
        float(bench_metrics["paths_per_sec_1t"]),
    )
    _assert_close(
        "benchmarks.efficiency_max_threads",
        bench_eff,
        float(bench_metrics["efficiency_max_threads"]),
    )
    _assert_close(
        "wrds.median_iv_rmse_volpts_vega_wt",
        wrds_iv_rmse,
        float(wrds_metrics["median_iv_rmse_volpts_vega_wt"]),
    )
    _assert_close("pde_order.slope", pde_slope, float(pde_metrics["slope"]))
    _assert_close("pde_order.rmse_finest", pde_rmse, float(pde_metrics["rmse_finest"]))
    _assert_close(
        "ql_parity.max_abs_diff_cents_overall",
        ql_max,
        float(ql_metrics["max_abs_diff_cents_overall"]),
    )
    _assert_close(
        "ql_parity.median_abs_diff_cents_overall",
        ql_median,
        float(ql_metrics["median_abs_diff_cents_overall"]),
    )
    _assert_close(
        "ql_parity.p95_abs_diff_cents_overall",
        ql_p95,
        float(ql_metrics["p95_abs_diff_cents_overall"]),
    )


def assert_price_highlight(markdown: str, summary: Dict) -> None:
    """Both price errors must be visible as complete GitHub Markdown cells."""
    if '<a name="tri-engine-agreement"></a>' not in markdown:
        raise AssertionError("The archived guide links to this comparison")
    metrics = summary["metrics"]["tri_engine_agreement"]["metrics"]
    for method, field in [
        ("Monte Carlo", "max_abs_error_mc"),
        ("Finite differences", "max_abs_error_pde"),
    ]:
        expected = f"| {method} | {metrics[field]:.6g} |"
        if markdown.splitlines().count(expected) != 1:
            raise AssertionError(f"Missing or split row for {method}")


def test_report_details() -> None:
    import generate_metrics_summary as report
    import pandas as pd

    # The reporting path must distinguish a missing error bar from a genuine miss.
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "prices.csv"
        header = "bs_price,mc_price,pde_price"
        for suffix, detail in [
            ("", "without Monte Carlo standard errors"),
            (",mc_std_error", "1 of 2 cases"),
        ]:
            lines = ["2,2,2", "2,4,2"]
            if suffix:
                lines = [line + ",0.5" for line in lines]
            path.write_text("\n".join([header + suffix, *lines]))
            block = report.tri_engine_metrics(path)
            data = {"metrics": {"tri_engine_agreement": block}, "generated_at": "test"}
            rendered = report.render_markdown(data)
            if detail not in rendered:
                raise AssertionError("Wrong reporting of a Monte Carlo interval")
            assert_price_highlight(rendered, data)
        for bad in ["", "-1", "nan", "inf", "unknown"]:
            path.write_text(header + ",mc_std_error\n2,2,2," + bad + "\n")
            if report.tri_engine_metrics(path)["status"] != "parse_error":
                raise AssertionError("A bad standard error became an interval miss")
        path.write_text(header + "\n2,,2\n")
        if report.tri_engine_metrics(path)["status"] != "parse_error":
            raise AssertionError("The missing Monte Carlo price was ignored")

    for rows in [
        None,
        pd.DataFrame(),
        pd.DataFrame({"source_today": ["sample"]}),
        pd.DataFrame({"source_today": ["sample"], "source_next": [None]}),
        pd.DataFrame({"source_today": ["sample"], "source_next": [""]}),
    ]:
        if report._wrds_bundle_label(rows) != "source unverified":
            raise AssertionError("Missing provenance was presented as sample data")
    mixed = pd.DataFrame({"source_today": ["sample"], "source_next": ["cache"]})
    if not report._wrds_bundle_label(mixed).startswith("mixed ("):
        raise AssertionError("Mixed input was reduced to a single source")

    # Values in this block exercise decimal conversion only.
    block = {
        "bundle": "local WRDS stash",
        "pricing": {"metrics": {"median_iv_rmse_volpts_vega_wt": 0.002}},
    }
    if "0.2 volatility points" not in " ".join(report._inputs(block)):
        raise AssertionError("The reported volatility unit is wrong")

    snapshot = load_json(JSON_OUT)
    markdown = report.render_markdown(snapshot)
    assert_price_highlight(markdown, snapshot)
    if "January 2026 archive" not in markdown or "by construction" not in markdown:
        raise AssertionError("Missing date or projection assumption")
    if "sampling uncertainty for one price" not in markdown:
        raise AssertionError("Missing interval scope")
    for line in markdown.splitlines():
        if line.startswith("|") and ("{" in line or "}" in line):
            raise AssertionError("A Python dictionary leaked into a report cell")
    snapshot["metrics"]["ql_parity"] = {"status": "missing"}
    if "A required input is missing." not in report.render_markdown(snapshot):
        raise AssertionError("Missing result hidden in the report")

    # Only the native protocol uses antithetic pair counts. Deliberately supply
    # its rows in reverse order to check the labels against their values.
    legacy = {"status": "ok"}
    for variant in [legacy, dict(legacy, protocol="legacy")]:
        snapshot["metrics"]["benchmarks"] = variant
        if "Use the current native benchmark" not in report.render_markdown(snapshot):
            raise AssertionError("A legacy counter became a new speed measurement")
    snapshot["manifest_git_sha"] = None
    snapshot["metrics"]["benchmarks"] = {
        "status": "ok",
        "protocol": report.native.PROTOCOL,
        "throughput": [{"threads": 1, "pairs_per_sec": 1000000, "real_time_ms": 1000}],
        "replicates": [
            {
                "payoff": payoff,
                "steps": steps,
                "method": method,
                "price": 1 if method == "PRNG" else 2,
                "std_error": 0.1,
                "real_time_ms": 8,
            }
            for payoff, steps in report.native.STEPS.items()
            for method in reversed(report.native.METHODS)
        ],
    }
    native = report.render_markdown(snapshot)
    if native.count("| Price | 1 | 2 |") != 3 or "January 2026 archive" in native:
        raise AssertionError("Native prices or run identity changed")


def test_invalid_report_keeps_prior_files() -> None:
    import generate_metrics_summary as report

    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        for item in report.REQUIRED_ARTIFACTS:
            rel = item.relative_path
            source = (
                REPO_ROOT / "data" / "regression" / rel
                if rel.parent == Path("wrds")
                else ARTIFACTS / rel
            )
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, root / rel)
        bad = root / "tri_engine_agreement.csv"
        bad.write_text("bs_price,mc_price,pde_price,mc_std_error\n2,2,2,-1\n")
        manifest = root / "manifest.json"
        prior = {
            manifest: b"{}\n",
            root / "metrics_summary.md": b"Earlier report",
            root / "metrics_summary.json": b"{}\n",
        }
        for name, data in prior.items():
            name.write_bytes(data)
        q = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "generate_metrics_summary.py"),
                "--artifacts",
                str(root),
                "--manifest",
                str(manifest),
            ],
            cwd=REPO_ROOT,
            env=dict(os.environ, QUANT_MANIFEST_PATH=str(manifest)),
            text=True,
            capture_output=True,
            check=False,
        )
        if not q.returncode or "negative Monte Carlo standard error" not in q.stderr:
            raise AssertionError(f"Expected a rejected standard error. Got {q.stderr}")
        if any(name.read_bytes() != data for name, data in prior.items()):
            raise AssertionError("A failed check replaced earlier outputs")


def test_snapshot_outputs_exist_and_parse() -> None:
    if not JSON_OUT.exists() or not MD_OUT.exists():
        raise AssertionError(
            "metrics_summary.* missing; run reproduce_all to regenerate"
        )
    committed_summary = load_json(JSON_OUT)
    assert_current_results_matches_snapshot(committed_summary)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        run_snapshot(tmp)
        summary = load_json(tmp / "metrics_summary.json")
        assert_status_blocks(summary)
        markdown = (tmp / "metrics_summary.md").read_text(encoding="utf-8")
        assert_price_highlight(markdown, summary)
        if "sample bundle regression harness" not in markdown:
            raise AssertionError("Missing regression label")
        block = summary["metrics"]["wrds"]
        if (
            block["status"] != "ok"
            or block["bundle"] != "sample bundle regression harness"
        ):
            raise AssertionError("Expected the frozen sample")
        for label in ("pricing", "oos", "pnl"):
            expected = committed_summary["metrics"]["wrds"][label]["metrics"]
            actual = block[label]["metrics"]
            if actual.keys() != expected.keys() or not all(
                math.isclose(value, expected[key], rel_tol=1e-12, abs_tol=1e-14)
                for key, value in actual.items()
            ):
                raise AssertionError(f"Regression metrics changed for {label}")
            if block[label]["source"] != f"data/regression/wrds/wrds_agg_{label}.csv":
                raise AssertionError(f"Wrong {label} source")


if __name__ == "__main__":
    test_report_details()
    test_invalid_report_keeps_prior_files()
    test_snapshot_outputs_exist_and_parse()
