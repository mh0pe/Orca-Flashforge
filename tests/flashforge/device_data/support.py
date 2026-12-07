"""Small build helpers for the complete original DeviceData translation unit."""
from __future__ import annotations
import hashlib
import importlib.util
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "src/slic3r/GUI/FlashForge"
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
TARGETS = [SOURCE / "DeviceData.cpp", SOURCE / "DeviceData.hpp"]
_spec = importlib.util.spec_from_file_location("device_original_helpers", HERE.parent / "commands/build_support.py")
helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helpers)


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            value.update(chunk)
    return value.hexdigest()


def configuration(prefix):
    env = os.environ.copy()
    for key in ("GCOV_PREFIX", "GCOV_PREFIX_STRIP", "GCOV_ERROR_FILE", "GCOV_EXIT_AT_ERROR"):
        env.pop(key, None)
    includes, libraries = helpers.shared.wx_flags(prefix)
    flags = ["-std=c++17", "-O0", "-g0", "-pthread", f"-I{HERE / 'overlay'}", f"-I{HERE}",
             f"-I{SOURCE}", f"-I{ROOT / 'src'}", *includes, "-include", str(HERE / "prelude.hpp")]
    if prefix:
        library = prefix / "usr/lib/x86_64-linux-gnu"
        flags.append(f"-I{prefix / 'usr/include'}")
        libraries += [f"-L{library}", f"-Wl,-rpath,{library}"]
        env["LD_LIBRARY_PATH"] = str(library) + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    libraries += ["-lboost_thread", "-lboost_chrono", "-ldl"]
    return flags, libraries, env
