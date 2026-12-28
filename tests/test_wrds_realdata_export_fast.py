#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def _count_rows(path: Path) -> int:
    with path.open(newline="") as fh:
        return sum(1 for _ in csv.DictReader(fh))


def _assert_scalars(block: dict[str, Any], label: str) -> None:
    for key, value in block.items():
        if isinstance(value, (list, dict)):
            raise AssertionError(f"{label}.{key} is not scalar")
        if value is not None and not isinstance(value, (int, float)):
            raise AssertionError(f"{label}.{key} has non-numeric value: {value!r}")


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "scripts" / "wrds_realdata_metrics_export.py"
    wrds_root = repo_root / "data" / "regression" / "wrds"
    manifest = repo_root / "docs" / "artifacts" / "manifest.json"

    if not script.exists():
        raise FileNotFoundError(script)
    if not wrds_root.exists():
        raise FileNotFoundError(wrds_root)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        out_json = tmp / "metrics.json"
        out_md = tmp / "metrics.md"
        cmd = [
            sys.executable,
            str(script),
            "--frozen-regression",
            "--machine-label",
            "TEST_BOX",
            "--out",
            str(out_json),
            "--out-md",
            str(out_md),
        ]
        subprocess.check_call(cmd, cwd=repo_root)

        payload = json.loads(out_json.read_text())
        if payload.get("schema_version") != "wrds_realdata_metrics_export_v1":
            raise AssertionError("Unexpected schema_version")

        provenance = payload.get("provenance", {})
        for key in [
            "panel_id",
            "trade_date_range",
            "next_trade_date_range",
            "data_mode",
            "git_sha",
            "machine_label",
        ]:
            if key not in provenance:
                raise AssertionError(f"Missing provenance.{key}")
        if provenance.get("machine_label") != "TEST_BOX":
            raise AssertionError("machine_label override not applied")
        if provenance.get("data_mode") != "sample":
            raise AssertionError("Expected data_mode 'sample' when --use-sample is set")
        for range_key in ["trade_date_range", "next_trade_date_range"]:
            dr = provenance.get(range_key)
            if not isinstance(dr, dict) or not dr.get("start") or not dr.get("end"):
                raise AssertionError(f"Invalid provenance.{range_key}")

        inputs = payload.get("inputs", {})
        for key, suffix in {
            "pricing_csv": "wrds_agg_pricing.csv",
            "oos_csv": "wrds_agg_oos.csv",
            "pnl_csv": "wrds_agg_pnl.csv",
            "comparison_csv": "wrds_bs_heston_comparison.csv",
        }.items():
            value = inputs.get(key, "")
            if value != f"data/regression/wrds/{suffix}":
                raise AssertionError(f"Wrong frozen path for inputs.{key}")

        metrics = payload.get("metrics", {})
        for section in ["pricing", "oos", "pnl", "comparison"]:
            if section not in metrics:
                raise AssertionError(f"Missing metrics.{section}")
            _assert_scalars(metrics[section], section)

        if provenance["panel_id"] != "wrds_panel_calm_stress_v1":
            raise AssertionError("Frozen panel identity changed")
        if provenance["git_sha"] != "653b9e8e07364e5c682dabed5bae856a850c1136":
            raise AssertionError("Frozen source revision changed")
        if inputs["wrds_root"] != "data/regression/wrds":
            raise AssertionError("Wrong frozen input directory")
        if metrics["comparison"]["rows"] != 2:
            raise AssertionError("Comparison inputs changed")
        if metrics["comparison"]["median_heston_pnl_sigma"] != 256.7141083327865:
            raise AssertionError("Comparison statistic changed")

        pricing_rows = _count_rows(wrds_root / "wrds_agg_pricing.csv")
        if metrics["pricing"].get("rows") != pricing_rows:
            raise AssertionError("pricing rows mismatch")

        export_text = json.dumps(payload, sort_keys=True)
        restricted_tokens = [
            "secid",
            "best_bid",
            "best_offer",
            "best_ask",
            "market_iv",
            "strike_price",
        ]
        for token in restricted_tokens:
            if token in export_text:
                raise AssertionError(f"Restricted token found in export: {token}")

        if "Synthetic regression metrics" not in out_md.read_text():
            raise AssertionError("Markdown output missing header")

        bad_root = tmp / "bad_wrds"
        bad_root.mkdir()
        for name in [
            "wrds_agg_pricing.csv",
            "wrds_agg_oos.csv",
            "wrds_agg_pnl.csv",
            "wrds_bs_heston_comparison.csv",
        ]:
            shutil.copy(wrds_root / name, bad_root / name)
        # An incomplete run must not be completed with a frozen comparison.
        incomplete = bad_root / "wrds_bs_heston_comparison.csv"
        incomplete.unlink()
        for options in (
            ["--wrds-root", str(bad_root), "--use-sample"],
            ["--wrds-root", str(wrds_root), "--data-mode", "live"],
            ["--frozen-regression", "--data-mode", "live"],
        ):
            probe_json = tmp / "unexpected.json"
            probe_md = tmp / "unexpected.md"
            result = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    *options,
                    "--out",
                    str(probe_json),
                    "--out-md",
                    str(probe_md),
                ],
                capture_output=True,
                cwd=repo_root,
            )
            if result.returncode == 0 or probe_json.exists() or probe_md.exists():
                raise AssertionError(f"Ambiguous inputs accepted: {options}")
        shutil.copy(wrds_root / incomplete.name, incomplete)
        mislabeled = subprocess.run(
            [
                sys.executable,
                str(script),
                "--wrds-root",
                str(bad_root),
                "--data-mode",
                "live",
                "--out",
                str(probe_json),
                "--out-md",
                str(probe_md),
            ],
            capture_output=True,
            text=True,
            cwd=repo_root,
        )
        if (
            mislabeled.returncode == 0
            or "require sample provenance" not in mislabeled.stderr
        ):
            raise AssertionError("Copied regression data accepted as live")
        pricing_path = bad_root / "wrds_agg_pricing.csv"
        with pricing_path.open(newline="") as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)
            fieldnames = list(reader.fieldnames or [])
        fieldnames.append("secid")
        with pricing_path.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                row["secid"] = ""
                writer.writerow(row)
        bad_json = tmp / "bad_metrics.json"
        bad_md = tmp / "bad_metrics.md"
        bad_cmd = [
            sys.executable,
            str(script),
            "--wrds-root",
            str(bad_root),
            "--use-sample",
            "--manifest",
            str(manifest),
            "--out",
            str(bad_json),
            "--out-md",
            str(bad_md),
        ]
        invalid = subprocess.run(bad_cmd, capture_output=True, text=True, cwd=repo_root)
        if invalid.returncode == 0 or "unexpected columns: secid" not in invalid.stderr:
            raise AssertionError("Exporter did not reject restricted columns")

        # Exercise default locations without opening or replacing a reader's
        # local export. Copy the two modules and only the four checked CSVs.
        isolated = tmp / "checkout"
        isolated_script = isolated / "scripts" / script.name
        isolated_script.parent.mkdir(parents=True)
        shutil.copyfile(script, isolated_script)
        shutil.copyfile(
            script.with_name("frozen_regression.py"),
            isolated_script.with_name("frozen_regression.py"),
        )
        frozen = isolated / "data" / "regression" / "wrds"
        frozen.mkdir(parents=True)
        for source in wrds_root.glob("*.csv"):
            shutil.copyfile(source, frozen / source.name)
        default_root = isolated / "artifacts" / "_local" / "wrds_local"
        default_json = default_root / "metrics_export.json"
        default_md = default_root / "metrics_export.md"
        default_cmd = [
            sys.executable,
            str(isolated_script),
            "--frozen-regression",
            "--machine-label",
            "TEST_BOX",
        ]
        subprocess.check_call(default_cmd, cwd=isolated)
        if not default_json.exists() or not default_md.exists():
            raise AssertionError("Default export outputs were not created")
        if "Synthetic regression metrics" not in default_md.read_text():
            raise AssertionError("Default markdown output missing header")


if __name__ == "__main__":
    main()
