#!/usr/bin/env python3
"""Build and bundle the real Android CPython extension for the pinned mobile host.

Requires staged Chaquopy CPython 3.12 and NDK28.2.13676358. It does not claim
Android runtime loading, application installation or physical printer testing.
"""
from __future__ import annotations
import argparse
import base64
import csv
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

SDK = Path(__file__).resolve().parents[2]
TARGET = "aarch64-linux-android"
TAG = "cp312-abi3-android_29_arm64_v8a"
NDK = "28.2.13676358"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def native_wheel(library, output, metadata):
    info = "flashforge_sdk_native-0.1.0.dist-info"
    files = {
        "flashforge_sdk_native/__init__.py": b"from .flashforge_sdk_native import *\n",
        "flashforge_sdk_native/flashforge_sdk_native.abi3.so": library.read_bytes(),
        f"{info}/METADATA": b"Metadata-Version: 2.4\nName: flashforge-sdk-native\nVersion: 0.1.0\nRequires-Python: >=3.12\nLicense-Expression: AGPL-3.0-only\nLicense-File: LICENSE.txt\n\n",
        f"{info}/WHEEL": f"Wheel-Version: 1.0\nGenerator: flashforge-android-cpython-builder\nRoot-Is-Purelib: false\nTag: {TAG}\n".encode(),
        f"{info}/licenses/LICENSE.txt": (SDK / "LICENSE.txt").read_bytes(),
        f"{info}/android-build.json": json.dumps(metadata, sort_keys=True, indent=2).encode(),
    }
    records = io.StringIO(newline="")
    writer = csv.writer(records, lineterminator="\n")
    for name, raw in sorted(files.items()):
        writer.writerow((name, "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode(), len(raw)))
    writer.writerow((f"{info}/RECORD", "", ""))
    files[f"{info}/RECORD"] = records.getvalue().encode()
    path = output / f"flashforge_sdk_native-0.1.0-{TAG}.whl"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, raw in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, raw)
    return path

def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    receipt = {"schema_version": 1, "status": "failed", "target": TARGET, "wheel_tag": TAG,
               "minimum_android_api": 29, "runtime_loaded": False,
               "started_at_utc": datetime.now(timezone.utc).isoformat()}
    try:
        ndk = args.ndk.resolve(strict=True)
        properties = (ndk / "source.properties").read_text()
        if not re.search(r"Pkg.Revision\s*=\s*" + re.escape(NDK) + r"\s*(?:\n|$)", properties):
            raise ValueError("NDK revision differs from the pinned mobile toolchain")
        binaries = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
        clang = binaries / "aarch64-linux-android29-clang"
        lib_dir = args.build_root.resolve() / "python/prefix/lib"
        libpython = lib_dir / "libpython3.12.so"
        if not libpython.is_file():
            raise ValueError("stage_python.py must provide the pinned Android libpython3.12.so")
        target = Path(os.environ.get("CARGO_TARGET_DIR", str(args.build_root / "sdk-target"))).resolve()
        config = args.output.resolve() / "pyo3-android312.txt"
        config.write_text("implementation=CPython\nversion=3.12\nshared=true\nabi3=true\n"
                          f"lib_name=python3.12\nlib_dir={lib_dir}\npointer_width=64\nbuild_flags=\n", encoding="utf-8")
        environment = dict(os.environ, CARGO_TARGET_DIR=str(target), CARGO_BUILD_JOBS=os.environ.get("CARGO_BUILD_JOBS", "2"),
            PYO3_CONFIG_FILE=str(config), PYO3_CROSS="1", PYO3_BUILD_EXTENSION_MODULE="1",
            CC_aarch64_linux_android=str(clang), AR_aarch64_linux_android=str(binaries / "llvm-ar"),
            CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER=str(clang),
            CARGO_TARGET_AARCH64_LINUX_ANDROID_RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384 -C link-arg=-Wl,-z,common-page-size=16384")
        command = [args.cargo, "build", "--locked", "--release", "--target", TARGET, "-p", "flashforge-sdk-python"]
        receipt["build_command"] = command
        with (args.output / "native-build.log").open("w", encoding="utf-8") as log:
            subprocess.run(command, cwd=SDK, env=environment, stdout=log, stderr=subprocess.STDOUT, check=True)
        library = target / TARGET / "release/libflashforge_sdk_native.so"
        validation = module("flashforge_android_elf", SDK / "bindings/android/elf_validation.py")
        elf = validation.validate_android_elf(library.read_bytes())
        dynamic = subprocess.run([str(binaries / "llvm-readelf"), "--dynamic", str(library)], text=True,
                                 capture_output=True, check=True).stdout
        (args.output / "native-dynamic.txt").write_text(dynamic)
        needed = re.findall(r"\(NEEDED\).*?\[([^]]+)\]", dynamic)
        if "libpython3.12.so" not in needed:
            raise ValueError("Android extension does not link the staged CPython library")
        metadata = {"target": TARGET, "minimum_android_api": 29, "python_version": "3.12.12-0", "ndk": NDK,
                    "libpython_sha256": sha(libpython), "library_sha256": sha(library), "needed": needed, **elf}
        wheel = native_wheel(library, args.output, metadata)
        backend = module("flashforge_orca_wheel", SDK / "extensions/orca/wheel_backend.py")
        bundle = backend.bundle(args.output, wheel)
        combined = args.output / f"flashforge_orca-0.1.0-{TAG}.whl"
        assets = args.build_root / "python-assets/extensions"
        assets.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(combined, assets / combined.name)
        (assets / "manifest.json").write_text(json.dumps({"schema_version": 1, "filename": combined.name,
            "sha256": sha(combined), "bytes": combined.stat().st_size, "wheel_tag": TAG}, indent=2) + "\n")
        receipt.update(status="passed", metadata=metadata, files={path.name: {"sha256": sha(path), "bytes": path.stat().st_size}
            for path in (wheel, combined, bundle)}, asset_manifest_sha256=sha(assets / "manifest.json"))
        return 0
    except Exception as error:
        receipt["error"] = f"{type(error).__name__}: {error}"
        return 1
    finally:
        receipt["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        (args.output / "android-extension-build.json").write_text(json.dumps(receipt, indent=2) + "\n")
        print(json.dumps(receipt))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-root", type=Path, required=True)
    parser.add_argument("--ndk", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cargo", default="cargo")
    raise SystemExit(main(parser.parse_args()))
