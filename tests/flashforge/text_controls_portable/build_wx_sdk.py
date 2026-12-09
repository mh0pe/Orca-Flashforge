#!/usr/bin/env python3
"""Build a private, pinned wxWidgets SDK with real library assertions enabled."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

VERSION = "3.2.12"
ARCHIVE_NAME = "wxWidgets-3.2.12.tar.bz2"
SOURCE_URL = "https://github.com/wxWidgets/wxWidgets/releases/download/v3.2.12/" + ARCHIVE_NAME
SOURCE_SHA256 = "a62719bb5e1dcc41c1a6fc1eecd499c7ee8521f70402c7b1bb3342a1e16344e0"
# Official release API asset 625289824 supplies this SHA-256 digest.
RELEASE_API = "https://api.github.com/repos/wxWidgets/wxWidgets/releases/tags/v3.2.12"

PROBE_CMAKE = r'''cmake_minimum_required(VERSION 3.16)
project(wx_assertion_probe LANGUAGES CXX)
find_package(wxWidgets 3.2 REQUIRED COMPONENTS core base)
include(${wxWidgets_USE_FILE})
include("${CMAKE_CURRENT_LIST_DIR}/assertions_enabled.cmake")
add_executable(wx_assertion_probe probe.cpp)
target_compile_features(wx_assertion_probe PRIVATE cxx_std_17)
target_link_libraries(wx_assertion_probe PRIVATE ${wxWidgets_LIBRARIES})
'''
PROBE_CPP = r'''#include <wx/debug.h>
#include <wx/string.h>
#include <wx/version.h>
#include <cstdio>
static int assertions = 0;
static void assertion(const wxString&, int, const wxString&, const wxString&, const wxString&) { ++assertions; }
int main() {
    wxSetAssertHandler(assertion);
    wxFAIL_MSG("Expected assertion from the private native SDK probe");
    std::printf("WX_SDK_PROBE header_version=%d.%d.%d wx_debug_level=%d assertions=%d\n",
        wxMAJOR_VERSION, wxMINOR_VERSION, wxRELEASE_NUMBER, wxDEBUG_LEVEL, assertions);
    return wxDEBUG_LEVEL == 1 && assertions == 1 ? 0 : 1;
}
'''


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sdk_options(toolkit):
    options = [
        "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_CXX_STANDARD=17",
        "-DwxBUILD_SHARED=ON", "-DwxBUILD_MONOLITHIC=OFF", "-DwxBUILD_DEBUG_LEVEL=1",
        "-DwxBUILD_INSTALL=ON", "-DwxBUILD_PRECOMP=ON", "-DwxBUILD_LOCALES=OFF",
        "-DwxBUILD_SAMPLES=OFF", "-DwxBUILD_TESTS=OFF", "-DwxBUILD_DEMOS=OFF",
        "-DwxBUILD_BENCHMARKS=OFF", "-DwxBUILD_TOOLKIT=" + toolkit,
        "-DwxBUILD_WIN32_MSVC_NAMING=OFF", "-DwxBUILD_INSTALL_PLATFORM_SUBDIR=OFF",
        "-DwxBUILD_INSTALL_USE_SYMLINK=OFF", "-DwxBUILD_USE_STATIC_RUNTIME=OFF",
        "-DwxUSE_CLIPBOARD=ON", "-DwxUSE_UIACTIONSIMULATOR=ON", "-DwxUSE_IMAGE=ON",
    ]
    for component in ("AUI", "PROPGRID", "RIBBON", "STC", "RICHTEXT", "WEBVIEW",
                      "WXHTML_HELP", "DEBUGREPORT", "WEBREQUEST", "MEDIACTRL", "OPENGL", "HTML", "XRC", "XML"):
        options.append("-DwxUSE_" + component + "=OFF")
    # Use the third-party sources included in the verified release archive.
    for library in ("REGEX", "ZLIB", "LIBJPEG", "LIBPNG", "LIBTIFF"):
        options.append("-DwxUSE_" + library + "=builtin")
    return options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 2))
    parser.add_argument("--github-env", action="store_true",
                        help="Publish the verified prefix to GITHUB_ENV and GITHUB_PATH after the native probe passes")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    toolkit = {"darwin": "osx_cocoa", "win32": "msw"}.get(sys.platform)
    if toolkit is None:
        parser.error("This SDK builder is for native macOS and Windows; Linux uses its existing debug-enabled distro SDK")
    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    prefix, build = work / "install", work / "build"
    result = {
        "schema_version": 1, "status": "preparing", "platform": platform.platform(),
        "source": {"version": VERSION, "url": SOURCE_URL, "sha256": SOURCE_SHA256,
                   "digest_provenance": RELEASE_API, "official_asset_id": 625289824},
        "toolkit": toolkit, "debug_level": 1, "prefix": str(prefix), "jobs": args.jobs,
        "builder_sha256": sha(Path(__file__)), "commands": [],
        "native_application_regression_passed": False,
    }
    started = time.monotonic()

    def run(name, argv, env=None):
        print(f"SDK_STEP {name}: {argv}", flush=True)
        lines = []
        with (work / (name + ".log")).open("w", encoding="utf-8") as log:
            process = subprocess.Popen(argv, cwd=work, env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
            for line in process.stdout:
                log.write(line)
                lines.append(line)
                print(line, end="", flush=True)
            code = process.wait()
        result["commands"].append({"name": name, "argv": argv, "exit_code": code})
        if code:
            raise RuntimeError(f"{name} failed with exit {code}; see {name}.log")
        return "".join(lines)

    try:
        archive = work / ARCHIVE_NAME
        with urllib.request.urlopen(SOURCE_URL, timeout=60) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        observed = sha(archive)
        result["source"]["observed_sha256"] = observed
        if observed != SOURCE_SHA256:
            raise RuntimeError("Official wxWidgets archive SHA-256 does not match the pinned digest")
        with tarfile.open(archive) as package:
            package.extractall(work / "source", filter="data")
        source = work / "source" / ("wxWidgets-" + VERSION)
        if not (source / "CMakeLists.txt").is_file():
            raise RuntimeError("Verified release archive has an unexpected source layout")
        compiler_options = []
        if sys.platform == "win32":
            compiler_options = ["-DCMAKE_C_COMPILER=" + os.environ.get("CC", "gcc"),
                                "-DCMAKE_CXX_COMPILER=" + os.environ.get("CXX", "g++")]
        run("configure", ["cmake", "-S", str(source), "-B", str(build),
            "-DCMAKE_INSTALL_PREFIX=" + prefix.as_posix(), *compiler_options, *sdk_options(toolkit)])
        cache = (build / "CMakeCache.txt").read_text(encoding="utf-8")
        (work / "cmake-sdk-cache.txt").write_text(cache, encoding="utf-8")
        result["compilers"] = {}
        for language in ("C", "CXX"):
            match = re.search(r"^CMAKE_" + language + r"_COMPILER:[^=]*=(.+)$", cache, re.MULTILINE)
            if not match:
                raise RuntimeError("Configured SDK did not identify its " + language + " compiler")
            compiler = match.group(1).strip()
            result["compilers"][language] = {"path": compiler,
                "version": run("compiler-" + language.lower(), [compiler, "--version"]).strip()}
        run("build", ["cmake", "--build", str(build), "--parallel", str(args.jobs)])
        run("install", ["cmake", "--install", str(build), "--config", "Release"])
        wx_config = prefix / "bin/wx-config"
        if not wx_config.is_file():
            raise RuntimeError("Installed SDK is missing its own wx-config")
        prefix_search = prefix.as_posix()
        if os.environ.get("CMAKE_PREFIX_PATH"):
            prefix_search += os.pathsep + os.environ["CMAKE_PREFIX_PATH"]
        environment = {"WX_CONFIG": wx_config.as_posix(), "CMAKE_PREFIX_PATH": prefix_search}
        sdk_env = dict(os.environ, **environment)
        sdk_env["PATH"] = str(prefix / "bin") + os.pathsep + os.environ.get("PATH", "")
        result["wx_config_version"] = run("wx-config-version", ["sh", wx_config.as_posix(), "--version-full"], env=sdk_env).strip()
        result["wx_config_flags"] = run("wx-config-flags", ["sh", wx_config.as_posix(), "--cxxflags", "--libs", "core,base"], env=sdk_env).strip()
        probe_source, probe_build = work / "probe-source", work / "probe-build"
        probe_source.mkdir()
        (probe_source / "CMakeLists.txt").write_text(PROBE_CMAKE, encoding="utf-8")
        (probe_source / "probe.cpp").write_text(PROBE_CPP, encoding="utf-8")
        shutil.copy2(Path(__file__).with_name("assertions_enabled.cmake"), probe_source)
        run("probe-configure", ["cmake", "-S", str(probe_source), "-B", str(probe_build),
            "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", *compiler_options,
            "-DwxWidgets_CONFIG_EXECUTABLE=" + wx_config.as_posix()], env=sdk_env)
        run("probe-build", ["cmake", "--build", str(probe_build), "--parallel", "2"], env=sdk_env)
        binary = probe_build / ("wx_assertion_probe.exe" if sys.platform == "win32" else "wx_assertion_probe")
        result["probe_binary_sha256"] = sha(binary)
        result["probe_stdout"] = run("probe-native", [str(binary)], env=sdk_env).strip()
        if sys.platform == "darwin":
            run("probe-dependencies", ["otool", "-L", str(binary)], env=sdk_env)
        else:
            run("probe-dependencies", ["objdump", "-p", str(binary)], env=sdk_env)
        result["installed_artifact_sha256"] = {
            path.relative_to(prefix).as_posix(): sha(path)
            for path in sorted(prefix.rglob("*")) if path.is_file() and (
                path.suffix in (".dll", ".dylib", ".a") or path.name in ("wx-config", "setup.h", "version.h"))
        }
        result["environment"] = {**environment, "prepend_path": str(prefix / "bin")}
        (work / "environment.json").write_text(json.dumps(result["environment"], indent=2) + "\n", encoding="utf-8")
        if args.github_env:
            for name in ("GITHUB_ENV", "GITHUB_PATH"):
                if not os.environ.get(name):
                    raise RuntimeError(f"--github-env requires {name}")
            with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as target:
                for name, value in environment.items():
                    target.write(f"{name}={value}\n")
            with Path(os.environ["GITHUB_PATH"]).open("a", encoding="utf-8") as target:
                target.write(str(prefix / "bin") + "\n")
        result["status"] = "sdk_probe_passed"
        return 0
    except (OSError, RuntimeError, tarfile.TarError) as error:
        result.update(status="failed", error=str(error))
        print("SDK_FAILED " + str(error), file=sys.stderr, flush=True)
        return 1
    finally:
        result["elapsed_seconds"] = round(time.monotonic() - started, 3)
        (work / "SDK_RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    sys.exit(main())
