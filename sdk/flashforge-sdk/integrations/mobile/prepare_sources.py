#!/usr/bin/env python3
"""Prepare pinned OrcaStudio/core sources and apply this reviewed mobile overlay.

--prepare-only is sufficient for the independent Android dependency warm-up job.
It deliberately does not apply source patches or claim an application build.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


MOBILE_COMMIT = "4a0dfa370cc2fd2275e377be3f37c260a0450048"
ORIGINAL_CORE_COMMIT = "f8dd56053c52c729eab3acf871f1b75451eaeabb"
CORE_COMMIT = "40c05129f566f3aef354ef4f9a6b3761fc678365"
NDK_VERSION = "28.2.13676358"
HERE = Path(__file__).resolve().parent


def git(*arguments, cwd=None):
    run = subprocess.run(["git", *map(str, arguments)], cwd=cwd, text=True,
                         capture_output=True, check=False)
    if run.returncode:
        raise RuntimeError(f"git {arguments[0]} failed: {run.stderr.strip()}")
    return run.stdout.strip()


def checkout(directory: Path, repository: str, commit: str):
    if not (directory / ".git").exists():
        if directory.exists() and any(directory.iterdir()):
            raise ValueError(f"refusing to replace a nonempty source directory: {directory}")
        directory.parent.mkdir(parents=True, exist_ok=True)
        git("clone", "--filter=blob:none", "--no-checkout", "--depth", "1", repository, directory)
        git("fetch", "--depth", "1", "origin", commit, cwd=directory)
        git("checkout", "--detach", commit, cwd=directory)
    elif git("rev-parse", "HEAD", cwd=directory) != commit:
        raise ValueError(f"existing checkout is not the pinned commit: {directory}")
    if git("status", "--porcelain", "--untracked-files=no", cwd=directory):
        raise ValueError(f"existing checkout contains changes; use a fresh source directory: {directory}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cache_identity(directory: Path):
    core = directory / "src-orca"
    inputs = {"core_deps_tree": git("rev-parse", "HEAD:deps", cwd=core),
              "core_cmake_modules_tree": git("rev-parse", "HEAD:cmake/modules", cwd=core),
              "ndk": NDK_VERSION}
    files = [directory / "android/android-toolchain.cmake", *sorted((directory / "android/deps").rglob("*"))]
    inputs["mobile_recipes"] = {path.relative_to(directory).as_posix(): digest(path) for path in files if path.is_file()}
    key = hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return "ff-orcastudio-deps-ndk" + NDK_VERSION + "-" + key[:20], inputs


def apply_files(directory: Path, overlay: Path, *, dependencies=False):
    manifest_path = overlay / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("mobile_commit") != MOBILE_COMMIT or manifest.get("core_commit") != CORE_COMMIT:
        raise ValueError("overlay source pins do not match the preparation script")
    for entry in manifest["files"]:
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts or relative.parts[0] not in {"android", "docs"}:
            raise ValueError("overlay path is outside the reviewed mobile source areas")
        if dependencies and not (relative.as_posix().startswith("android/deps/")
                                 or relative.as_posix() == "android/android-toolchain.cmake"):
            raise ValueError("dependency overlay contains a non-dependency source file")
        source = overlay / "files" / relative
        if source.is_symlink() or not source.is_file() or digest(source) != entry["sha256"]:
            raise ValueError(f"overlay source hash does not match: {relative}")
        target = directory / relative
        if target.is_symlink():
            raise ValueError(f"refusing to overwrite a source symlink: {relative}")
        if not target.resolve().is_relative_to(directory.resolve()):
            raise ValueError("overlay target resolves outside the pinned source checkout")
        if "original_sha256" not in entry and target.exists():
            raise ValueError(f"new overlay file already exists: {relative}")
        if "original_sha256" in entry and (not target.is_file() or digest(target) != entry["original_sha256"]):
            raise ValueError(f"overlay base file differs from the reviewed source: {relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    removed = manifest.get("deleted_files", [])
    if dependencies and removed:
        raise ValueError("dependency overlay must not delete source files")
    for entry in removed:
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts or relative.parts[0] not in {"android", "docs"}:
            raise ValueError("overlay removal path is outside the reviewed source areas")
        target = directory / relative
        if target.is_symlink() or not target.resolve().is_relative_to(directory.resolve()):
            raise ValueError("overlay removal resolves outside the pinned source checkout")
        if not target.is_file() or digest(target) != entry["original_sha256"]:
            raise ValueError(f"overlay removal base differs from the reviewed source: {relative}")
        target.unlink()
    return {"manifest_sha256": digest(manifest_path), "files": len(manifest["files"]), "deleted_files": len(removed)}


def apply_overlay(directory: Path, overlay: Path):
    result = apply_files(directory, overlay)
    # Core source remains an exact upstream checkout; every necessary change is
    # an explicit patch, as required by the mobile project's contribution rules.
    patches = sorted((directory / "android/patches/src-orca").glob("*.patch"))
    for patch in patches:
        git("apply", "--check", patch, cwd=directory / "src-orca")
        git("apply", patch, cwd=directory / "src-orca")
    result["core_patches"] = [{"name": path.name, "sha256": digest(path)} for path in patches]
    return result


def main(args):
    receipt = {"schema_version": 1, "status": "failed", "mobile_commit": MOBILE_COMMIT,
               "original_core_commit": ORIGINAL_CORE_COMMIT, "core_commit": CORE_COMMIT,
               "started_at_utc": datetime.now(timezone.utc).isoformat(), "application_built": False}
    code = 1
    try:
        directory = args.directory.resolve()
        checkout(directory, "https://github.com/BaIanced/OrcaStudio-Android.git", MOBILE_COMMIT)
        original = git("ls-tree", "HEAD", "src-orca", cwd=directory).split()
        if len(original) < 3 or original[2] != ORIGINAL_CORE_COMMIT:
            raise ValueError("mobile upstream core gitlink differs from the reviewed baseline")
        checkout(directory / "src-orca", "https://github.com/OrcaSlicer/OrcaSlicer.git", CORE_COMMIT)
        receipt["dependency_overlay"] = apply_files(directory, args.dependencies.resolve(), dependencies=True)
        key, inputs = cache_identity(directory)
        receipt.update(directory=str(directory), deps_cache_key=key, deps_cache_inputs=inputs,
                       prepare_only=args.prepare_only)
        if not args.prepare_only:
            receipt["overlay"] = apply_overlay(directory, args.overlay.resolve())
        receipt["status"] = "passed"
        code = 0
    except Exception as error:
        receipt["error"] = f"{type(error).__name__}: {error}"
    finally:
        receipt["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt))
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--overlay", type=Path, default=HERE / "overlay")
    parser.add_argument("--dependencies", type=Path, default=HERE / "dependency_overlay")
    raise SystemExit(main(parser.parse_args()))
