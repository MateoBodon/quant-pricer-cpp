"""Stage one calibration report, including all dates, before replacing any result."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from manifest_utils import ARTIFACTS_ROOT, MANIFEST_PATH, describe_inputs


def dated_files(directory: Path, day: date) -> tuple[Path, Path, Path]:
    suffix = day.strftime("%Y%m%d")
    return (
        directory / f"params_{suffix}.json",
        directory / f"fit_{suffix}.png",
        directory / f"fit_{suffix}.csv",
    )


def _check_paths(reserved: list[Path], outputs: list[Path]) -> None:
    # Resolving names catches aliases through parent directories even for
    # future files. The filesystem identities also catch existing hard links.
    names = {p.resolve() for p in reserved}
    files = {}
    for path in reserved:
        # A manifest may not exist yet. Its name is still reserved.
        if not path.exists():
            continue
        info = path.stat()
        files[(info.st_dev, info.st_ino)] = path
    for path in outputs:
        if path.is_symlink():
            raise ValueError(f"Choose a regular output file, not a symlink: {path}")
        name = path.resolve()
        if name in names:
            raise ValueError(f"Output conflicts with another file in this run: {path}")
        names.add(name)
        if path.exists():
            info = path.stat()
            key = (info.st_dev, info.st_ino)
            if key in files:
                raise ValueError(f"Output {path} aliases {files[key]}")
            if not stat.S_ISREG(info.st_mode):
                raise ValueError(f"Expected an output file: {path}")
            files[key] = path

    for path in outputs:
        if any(parent in names for parent in path.resolve().parents):
            raise ValueError(f"A planned file is also an output directory: {path}")


@contextmanager
def stage_report(
    inputs: list[Path], outputs: list[Path], *, write_manifest: bool = False
):
    """Yield a map of final to temporary paths and the checked input descriptors.

    Render beside the destinations so each rename stays on one filesystem.
    Protect a complete earlier report from failed fits, plots and ordinary
    write errors. This does not coordinate concurrent writers or survive a
    crash between renames.
    """

    def check_destinations() -> None:
        # --skip-manifest must never repurpose the manifest as a report file.
        _check_paths(
            [*inputs, MANIFEST_PATH, ARTIFACTS_ROOT / "manifest.json"], outputs
        )
        if write_manifest:
            _check_paths(inputs, [MANIFEST_PATH])

    check_destinations()
    targets = [*outputs, MANIFEST_PATH] if write_manifest else outputs
    sources = describe_inputs(inputs)
    if not all(row.get("sha256") for row in sources):
        raise OSError("Could not fingerprint all input surfaces")

    directories: dict[tuple[int, int], Path] = {}
    staged: dict[Path, Path] = {}
    keep = set()
    try:
        for target in targets:
            parent = target.parent
            parent.mkdir(parents=True, exist_ok=True)
            info = parent.stat()
            key = (info.st_dev, info.st_ino)
            if key not in directories:
                directories[key] = Path(tempfile.mkdtemp(dir=parent, prefix=".heston-"))
                (directories[key] / "new").mkdir()
            scratch = directories[key] / "new" / target.name
            # Let the destination filesystem decide whether two spellings
            # denote the same name, including on case-insensitive volumes.
            scratch.touch(mode=0o600, exist_ok=False)
            staged[target] = scratch

        yield staged, sources

        check_destinations()
        if describe_inputs(inputs) != sources:
            raise ValueError("An input surface changed during calibration")
        for target, scratch in staged.items():
            if not scratch.is_file() or not scratch.stat().st_size:
                raise OSError(f"No report was written for {target}")

        # Install the manifest last. Keep the previous files until every
        # destination succeeds, including those in a different directory.
        replaced = []
        try:
            for target, scratch in staged.items():
                backup = None
                if target.exists():
                    backup = scratch.parent.parent / ("old-" + str(len(replaced)))
                    shutil.copy2(target, backup)
                os.replace(scratch, target)
                replaced.append((target, backup))
        except BaseException:
            failed = []
            for target, backup in reversed(replaced):
                try:
                    if backup is None:
                        target.unlink()
                    else:
                        os.replace(backup, target)
                except OSError:
                    if backup is not None:
                        keep.add(backup.parent)
                    failed.append(str(backup or target))
            if failed:
                raise OSError("Restore these files manually: " + ", ".join(failed))
            raise
    finally:
        for directory in directories.values():
            if directory not in keep:
                shutil.rmtree(directory, ignore_errors=True)
