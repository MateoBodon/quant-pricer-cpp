"""Verify the four synthetic Black–Scholes regression aggregates in this checkout."""

from __future__ import annotations

import hashlib
from pathlib import Path

RUN_SHA = "653b9e8e07364e5c682dabed5bae856a850c1136"
PANEL = "wrds_panel_calm_stress_v1"
ROOT = Path(__file__).resolve().parents[1] / "data" / "regression" / "wrds"
# Identical blobs at 56545f2696b7005e472392bfac7975f4cb6c3d13 and c32ad09.
SHA256 = {
    "wrds_agg_pricing.csv": "7e114a3a40b6a89fc2779052aafb1bfb940c87acbb774dad720aa185a89acfec",
    "wrds_agg_oos.csv": "7dd568b0d8493c7588b3d2b413cb1caa216a697dc638089db7b3d1035497232c",
    "wrds_agg_pnl.csv": "04cc7a1fa9fbe3ff2acf4f7e9f7ca8ac049e09e61481300610ea26bd703b5417",
    "wrds_bs_heston_comparison.csv": "0bf8c223327a040e9773fb7d5b1a02968bedee1493573d4bc425d7d76fc7c1eb",
}


def checked_root() -> Path:
    """Reject partial sets, extras, links and changed bytes before opening a panel."""
    if ROOT.resolve() != ROOT or {p.name for p in ROOT.glob("*.csv")} != SHA256.keys():
        raise ValueError("Expected exactly the four frozen regression CSVs")
    for name, expected in SHA256.items():
        path = ROOT / name
        if (
            path.is_symlink()
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            raise ValueError(
                f"Frozen regression input does not match its receipt: {name}"
            )
    return ROOT


def check_outputs(json_path: Path, md_path: Path) -> None:
    protected = (ROOT, ROOT.parents[2] / "docs" / "artifacts")
    if json_path == md_path or any(
        parent in p.parents for p in (json_path, md_path) for parent in protected
    ):
        raise SystemExit(
            "Use distinct frozen outputs outside the inputs and docs/artifacts"
        )
