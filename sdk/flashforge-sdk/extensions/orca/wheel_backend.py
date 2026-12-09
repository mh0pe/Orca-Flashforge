"""Small dependency-free PEP 517 wheel backend and offline bundle builder.

The portable wheel declares its native dependency. The platform wheel vendors
that dependency so Orca's single-file installer can load it without a registry.
No installer state or permission settings are created by this tool.
"""

import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
NAME = "flashforge_orca"
VERSION = "0.1.0"
DIST_INFO = f"{NAME}-{VERSION}.dist-info"
UPSTREAM = "40c05129f566f3aef354ef4f9a6b3761fc678365"


def _license():
    candidate = ROOT / "LICENSE.txt"
    if not candidate.is_file():
        candidate = ROOT.parents[1] / "LICENSE.txt"
    return candidate.read_bytes()


def _metadata(*, vendored=False, native_licenses=()):
    metadata = (
        "Metadata-Version: 2.5\n"
        "Name: flashforge-orca\n"
        f"Version: {VERSION}\n"
        "Summary: Flashforge Rust SDK printer-agent adapter for OrcaSlicer\n"
        "Requires-Python: >=3.12\n"
        "License-Expression: AGPL-3.0-only\n"
        "License-File: LICENSE.txt\n"
        "Import-Name: flashforge_orca\n"
    )
    if not vendored:
        metadata += "Requires-Dist: flashforge-sdk-native==0.1.0\n"
    for name in native_licenses:
        metadata += "License-File: " + name + "\n"
    return (metadata + "\nTargets OrcaSlicer stable " + UPSTREAM + ".\n").encode()


def get_requires_for_build_wheel(config_settings=None):
    return []


def prepare_metadata_for_build_wheel(metadata_directory, config_settings=None):
    directory = Path(metadata_directory) / DIST_INFO
    (directory / "licenses").mkdir(parents=True, exist_ok=True)
    (directory / "METADATA").write_bytes(_metadata())
    (directory / "licenses" / "LICENSE.txt").write_bytes(_license())
    return DIST_INFO


def _write_zip(path, files):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as output:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            output.writestr(info, data)


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    return build(Path(wheel_directory)).name


def build(output, native_wheel=None):
    output.mkdir(parents=True, exist_ok=True)
    files = {path.relative_to(ROOT).as_posix(): path.read_bytes()
             for path in sorted((ROOT / NAME).rglob("*.py"))}
    tag = "py3-none-any"
    native_receipt = None
    native_licenses = []
    if native_wheel is not None:
        native_wheel = Path(native_wheel)
        with zipfile.ZipFile(native_wheel) as archive:
            entries = archive.namelist()
            wheel_entries = [name for name in entries if name.endswith(".dist-info/WHEEL")]
            metadata_entries = [name for name in entries if name.endswith(".dist-info/METADATA")]
            if len(wheel_entries) != 1 or len(metadata_entries) != 1:
                raise ValueError("native wheel must contain one distribution")
            metadata = archive.read(metadata_entries[0]).decode()
            if "Name: flashforge-sdk-native\n" not in metadata or f"Version: {VERSION}\n" not in metadata:
                raise ValueError("native wheel distribution or version does not match")
            tags = [line[5:].strip() for line in archive.read(wheel_entries[0]).decode().splitlines() if line.startswith("Tag: ")]
            if len(tags) != 1 or not tags[0].startswith("cp312-abi3-"):
                raise ValueError("expected one CPython 3.12 stable-ABI native wheel tag")
            tag = tags[0]
            module_entries = [name for name in entries if name.startswith("flashforge_sdk_native/") and not name.endswith("/")]
            if not any(name.endswith((".so", ".pyd")) for name in module_entries):
                raise ValueError("native wheel does not contain a native module")
            for name in module_entries:
                if ".." in Path(name).parts or "\\" in name:
                    raise ValueError("invalid native archive path")
                files[name] = archive.read(name)
            licenses = [name for name in entries if ".dist-info/licenses/" in name and not name.endswith("/")]
            if not licenses:
                raise ValueError("native wheel must include its license")
            for index, name in enumerate(licenses):
                license_name = f"native-{index}-{Path(name).name}"
                native_licenses.append(license_name)
                files[f"{DIST_INFO}/licenses/{license_name}"] = archive.read(name)
            native_receipt = {"filename": native_wheel.name, "sha256": hashlib.sha256(native_wheel.read_bytes()).hexdigest(), "tag": tag}
    files[f"{DIST_INFO}/METADATA"] = _metadata(vendored=native_wheel is not None, native_licenses=native_licenses)
    files[f"{DIST_INFO}/WHEEL"] = (
        "Wheel-Version: 1.0\nGenerator: flashforge-orca-wheel-backend\n"
        f"Root-Is-Purelib: {'true' if native_wheel is None else 'false'}\nTag: {tag}\n"
    ).encode()
    files[f"{DIST_INFO}/top_level.txt"] = b"flashforge_orca\n" if native_wheel is None else b"flashforge_orca\nflashforge_sdk_native\n"
    files[f"{DIST_INFO}/licenses/LICENSE.txt"] = _license()
    files[f"{DIST_INFO}/flashforge-build.json"] = json.dumps({
        "adapter_version": VERSION, "upstream_commit": UPSTREAM, "native": native_receipt,
        "source_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in files.items() if name.endswith(".py")},
    }, sort_keys=True, indent=2).encode()
    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for name, data in sorted(files.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        writer.writerow((name, "sha256=" + digest, len(data)))
    writer.writerow((f"{DIST_INFO}/RECORD", "", ""))
    files[f"{DIST_INFO}/RECORD"] = record.getvalue().encode()
    path = output / f"{NAME}-{VERSION}-{tag}.whl"
    _write_zip(path, files)
    return path


def bundle(output, native_wheel):
    pure = build(output)
    combined = build(output, native_wheel)
    files = {pure.name: pure.read_bytes(), combined.name: combined.read_bytes(), Path(native_wheel).name: Path(native_wheel).read_bytes(),
             "LICENSE.txt": _license(), "README.md": (ROOT / "README.md").read_bytes(),
             "docs/FEATURE_MAPPING.md": (ROOT / "docs/FEATURE_MAPPING.md").read_bytes()}
    manifest = {"schema_version": 1, "upstream_commit": UPSTREAM, "installable_wheel": combined.name,
                "files": {name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)} for name, data in files.items()}}
    files["manifest.json"] = json.dumps(manifest, sort_keys=True, indent=2).encode()
    path = output / (combined.stem + "-offline.zip")
    _write_zip(path, files)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--native-wheel", type=Path)
    parser.add_argument("--bundle", action="store_true")
    args = parser.parse_args()
    if args.bundle and not args.native_wheel:
        parser.error("--bundle requires --native-wheel")
    artifact = bundle(args.output, args.native_wheel) if args.bundle else build(args.output, args.native_wheel)
    print(json.dumps({"path": str(artifact.resolve()), "bytes": artifact.stat().st_size,
                      "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()}))
