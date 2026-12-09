"""Package a real Android AArch64 JNI shared library and Java wrapper as an AAR.

This script performs Java compilation and validates ELF target/type and load alignment. It does not
claim Android app installation or runtime execution.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from elf_validation import validate_android_elf

parser = argparse.ArgumentParser()
parser.add_argument("--library", required=True, type=Path)
parser.add_argument("--output", required=True, type=Path)
parser.add_argument("--javac", default=shutil.which("javac"))
args = parser.parse_args()
if not args.javac:
    parser.error("javac is required")
root = Path(__file__).resolve().parent
library = args.library.resolve(strict=True)
raw = library.read_bytes()
try:
    elf_metadata = validate_android_elf(raw)
except ValueError as error:
    raise SystemExit(str(error)) from error
license_path = root.parents[1] / "LICENSE.txt"
if not license_path.is_file():
    raise SystemExit("the project's LICENSE.txt is required for packaging")


def add(archive, name, data):
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o644 << 16
    archive.writestr(info, data)


with tempfile.TemporaryDirectory(prefix="flashforge-aar-") as tmp:
    classes = Path(tmp) / "classes"
    classes.mkdir()
    sources = sorted((root / "src/main/java").rglob("*.java"))
    subprocess.run([args.javac, "--release", "8", "-encoding", "UTF-8", "-d", str(classes), *map(str, sources)], check=True)
    jar_bytes = io.BytesIO()
    with zipfile.ZipFile(jar_bytes, "w") as jar:
        for path in sorted(classes.rglob("*.class")):
            add(jar, path.relative_to(classes).as_posix(), path.read_bytes())
    metadata = {"api_version": 1, "abi": "arm64-v8a", "minimum_android_api": 26,
                **elf_metadata,
                "library_sha256": hashlib.sha256(raw).hexdigest()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w") as aar:
        add(aar, "AndroidManifest.xml", (root / "src/main/AndroidManifest.xml").read_bytes())
        add(aar, "classes.jar", jar_bytes.getvalue())
        add(aar, "jni/arm64-v8a/libflashforge_sdk_jni.so", raw)
        add(aar, "proguard.txt", (root / "consumer-rules.pro").read_bytes())
        add(aar, "R.txt", b"")
        add(aar, "META-INF/flashforge-sdk.json", json.dumps(metadata, sort_keys=True).encode())
        add(aar, "META-INF/LICENSE.txt", license_path.read_bytes())
    with zipfile.ZipFile(args.output) as aar:
        assert aar.testzip() is None
        assert aar.read("META-INF/LICENSE.txt") == license_path.read_bytes()
        with zipfile.ZipFile(io.BytesIO(aar.read("classes.jar"))) as jar:
            assert "io/github/mh0pe/flashforge/FlashforgeSdk.class" in jar.namelist()
    print(json.dumps({"status": "packaged", "output": str(args.output), "bytes": args.output.stat().st_size,
                      "sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(), **metadata}))
