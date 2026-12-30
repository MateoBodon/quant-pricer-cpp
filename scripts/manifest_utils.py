from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List

REPO_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_ROOT = REPO_ROOT / "docs" / "artifacts"


def _resolve_manifest_path() -> Path:
    override = os.environ.get("QUANT_MANIFEST_PATH")
    if override:
        path = Path(override)
        if not path.is_absolute():
            # Keep the final name intact so the report writer can reject a
            # symlink before it reads or replaces an unrelated JSON file.
            return REPO_ROOT / path
        return path
    return ARTIFACTS_ROOT / "manifest.json"


MANIFEST_PATH = _resolve_manifest_path()

_ABS_PATH_ALLOWLIST = {"command", "compiler_path"}
_DROP = object()


def _is_canonical_manifest(path: Path) -> bool:
    return path.resolve() == (ARTIFACTS_ROOT / "manifest.json").resolve()


def _scrub_manifest(value: Any, key_path: List[str] | None = None) -> Any:
    if key_path is None:
        key_path = []
    if isinstance(value, dict):
        cleaned: Dict[str, Any] = {}
        for key, val in value.items():
            updated = _scrub_manifest(val, key_path + [key])
            if updated is _DROP:
                continue
            cleaned[key] = updated
        return cleaned
    if isinstance(value, list):
        cleaned_list: List[Any] = []
        for idx, item in enumerate(value):
            updated = _scrub_manifest(item, key_path + [f"[{idx}]"])
            if updated is _DROP:
                continue
            cleaned_list.append(updated)
        return cleaned_list
    if isinstance(value, str):
        last_key = key_path[-1] if key_path else ""
        if last_key not in _ABS_PATH_ALLOWLIST:
            candidate = Path(value)
            if candidate.is_absolute() and not str(candidate).startswith(
                str(REPO_ROOT)
            ):
                return _DROP
        return value
    return value


def _rel_path(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _relativize_string(value: str) -> str:
    root_str = str(REPO_ROOT)
    root_prefix = root_str + os.sep
    if value == root_str:
        return "."
    if value.startswith(root_prefix):
        return value[len(root_prefix) :]
    if root_prefix in value:
        return value.replace(root_prefix, "")
    return value


def _relativize_value(value: Any) -> Any:
    if isinstance(value, Path):
        return _rel_path(value.resolve())
    if isinstance(value, dict):
        return {key: _relativize_value(val) for key, val in value.items()}
    if isinstance(value, list):
        return [_relativize_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_relativize_value(item) for item in value)
    if isinstance(value, str):
        return _relativize_string(value)
    return value


def _git_info() -> Dict[str, Any]:
    def run(cmd: List[str]) -> str:
        return subprocess.check_output(cmd, cwd=REPO_ROOT, text=True).strip()

    sha = run(["git", "rev-parse", "HEAD"])
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    status = run(["git", "status", "--porcelain"])
    return {"sha": sha, "branch": branch, "dirty": bool(status)}


def _cpu_brand() -> str:
    generic_tokens = {"", "arm", "amd64", "x86_64", "unknown"}
    brand = platform.processor()
    if brand and brand.lower() not in generic_tokens:
        return brand
    system = platform.system()
    try:
        if system == "Darwin":
            return subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
            ).strip()
        if system == "Linux":
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    if "model name" in line:
                        return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.machine()


def _system_info() -> Dict[str, Any]:
    return {
        "platform": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_brand": _cpu_brand(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
    }


def _omp_threads() -> int:
    value = os.environ.get("OMP_NUM_THREADS")
    if value and value.isdigit():
        return int(value)
    return os.cpu_count() or 1


def _cmake_value(lines: List[str], key: str) -> str | None:
    prefix = f"{key}:"
    for line in lines:
        if line.startswith(prefix):
            return line.split("=", 1)[1].strip()
    return None


def _cmake_cache_path() -> Path:
    build_dir = os.environ.get("QUANT_BUILD_DIR")
    if build_dir:
        return Path(build_dir) / "CMakeCache.txt"
    return REPO_ROOT / "build" / "CMakeCache.txt"


def _compile_info() -> Dict[str, Any]:
    cache = _cmake_cache_path()
    if not cache.exists():
        return {"available": False}
    try:
        lines = cache.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return {"available": False}
    info = {
        "available": True,
        "generator": _cmake_value(lines, "CMAKE_GENERATOR") or "",
        "build_type": _cmake_value(lines, "CMAKE_BUILD_TYPE") or "",
        "compiler_id": _cmake_value(lines, "CMAKE_CXX_COMPILER_ID") or "",
        "compiler_version": _cmake_value(lines, "CMAKE_CXX_COMPILER_VERSION") or "",
        "compiler_path": _cmake_value(lines, "CMAKE_CXX_COMPILER") or "",
        "cxx_flags": _cmake_value(lines, "CMAKE_CXX_FLAGS") or "",
        "cxx_flags_release": _cmake_value(lines, "CMAKE_CXX_FLAGS_RELEASE") or "",
    }
    if not info["compiler_id"]:
        info["compiler_id"] = "unknown"
    if not info["compiler_version"]:
        info["compiler_version"] = "unknown"
    return info


def load_manifest() -> Dict[str, Any]:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text())
    return {"runs": {}}


def ensure_metadata(manifest: Dict[str, Any]) -> Dict[str, Any]:
    manifest["generated_at"] = datetime.now(timezone.utc).isoformat()
    manifest["git"] = _git_info()
    manifest["system"] = _system_info()
    manifest.setdefault("runs", {})
    manifest["omp_threads"] = _omp_threads()
    manifest["build"] = _compile_info()
    legacy_keys = [
        "git_sha",
        "build_type",
        "compiler",
        "flags",
        "monte_carlo",
        "qmc_vs_prng",
        "pde",
        "pde_convergence",
        "american",
        "barrier_validation",
        "executables",
        "american_validation",
        "figures",
    ]
    for key in legacy_keys:
        manifest.pop(key, None)
    return manifest


def save_manifest(manifest: Dict[str, Any], *, staged_path: Path | None = None) -> None:
    manifest = ensure_metadata(manifest)
    manifest = _relativize_value(manifest)
    if _is_canonical_manifest(MANIFEST_PATH):
        manifest = _scrub_manifest(manifest)
    # Scrubbing depends on the final destination even when a report stages
    # its manifest alongside the figures and CSVs before installing them.
    destination = staged_path if staged_path is not None else MANIFEST_PATH
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")


def describe_inputs(paths: Iterable[str | Path]) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    for raw in paths:
        path = Path(raw)
        if not path:
            continue
        record: Dict[str, Any] = {"path": _rel_path(path.resolve())}
        if path.exists() and path.is_file():
            try:
                record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                record["size_bytes"] = path.stat().st_size
            except Exception:
                record["sha256"] = None
        entries.append(record)
    return entries


def update_run(
    key: str,
    data: Dict[str, Any],
    append: bool = False,
    id_field: str | None = None,
    *,
    staged_path: Path | None = None,
) -> Dict[str, Any]:
    manifest = load_manifest()
    runs = manifest.setdefault("runs", {})
    if append:
        items: List[Dict[str, Any]] = runs.get(key, [])
        if not isinstance(items, list):
            items = []
        if id_field is not None:
            items = [item for item in items if item.get(id_field) != data.get(id_field)]
        items.append(data)
        if id_field is not None:
            items.sort(key=lambda x: x.get(id_field, ""))
        runs[key] = items
    else:
        runs[key] = data
    save_manifest(manifest, staged_path=staged_path)
    return runs[key]


__all__ = [
    "ARTIFACTS_ROOT",
    "load_manifest",
    "save_manifest",
    "update_run",
    "describe_inputs",
    "MANIFEST_PATH",
]
