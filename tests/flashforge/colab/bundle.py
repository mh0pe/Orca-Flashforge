#!/usr/bin/env python3
"""Create a source-only, hash-bound coverage overlay for the Colab worker."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

from remote import FROZEN, REPAIRS, canonical_member, validate_overlay

HERE = Path(__file__).resolve().parent
# Prepared launchers may live in a shallow directory such as /tmp/colab-job.
# Only create() needs a repository; importing the portable driver must work there.
ROOT = HERE.parent.parent.parent
EXCLUDED = {".lake", "__pycache__", "build"}


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def allowed(name):
    try:
        canonical_member(name)
    except RuntimeError:
        return False
    return name.startswith("tests/flashforge/") or name in REPAIRS


def verify(path):
    with zipfile.ZipFile(path) as archive:
        manifest, _ = validate_overlay(archive)
        return manifest


def create(output):
    subprocess.run(["git", "diff", "--exit-code", FROZEN, "--", "src", "cmake", "CMakeLists.txt", "version.inc"],
                   cwd=ROOT, check=True)
    untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT)
    if untracked.strip():
        raise ValueError("Untracked production files are not a frozen baseline")
    paths = []
    for path in (ROOT / "tests/flashforge").rglob("*"):
        if EXCLUDED.intersection(path.relative_to(ROOT).parts):
            continue
        if path.is_symlink():
            raise ValueError("Test overlay must not contain symlinks: " + str(path))
        if path.is_file():
            paths.append(path)
    paths += [ROOT / name for name in REPAIRS]
    manifest = {"schema_version": 1, "fork_url": "https://github.com/FlashForge/Orca-Flashforge.git",
                "fork_commit": FROZEN, "overlay_type": "tests_only_with_declared_inherited_test_repairs",
                "inherited_test_repairs": sorted(REPAIRS),
                "production_changes": [], "files": {}}
    output = Path(output).resolve()
    if output.is_relative_to(ROOT / "tests/flashforge"):
        raise ValueError("Write the bundle outside its input tree")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp.zip")
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(set(paths)):
            if path.is_symlink() or not path.is_file():
                raise ValueError("Overlay input is not a regular file: " + str(path))
            name = path.relative_to(ROOT).as_posix()
            if not allowed(name):
                raise ValueError("Non-test member: " + name)
            payload = path.read_bytes()
            manifest["files"][name] = {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, payload)
        info = zipfile.ZipInfo("BUNDLE_MANIFEST.json", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    verify(temporary)
    temporary.replace(output)
    return {"path": str(output), "bytes": output.stat().st_size, "sha256": sha256(output),
            "files": len(manifest["files"]), "fork_commit": FROZEN}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(create(args.output), indent=2))


if __name__ == "__main__":
    main()
