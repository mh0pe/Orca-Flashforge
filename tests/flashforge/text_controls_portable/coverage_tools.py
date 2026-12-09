"""Collect compiler-native coverage without mixing GCC and LLVM denominators."""
import gzip
import hashlib
import json
import posixpath
from pathlib import Path
import re
import shutil


class CoverageError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def normalized_source(path, working_directory=""):
    """Compare exported native Windows or POSIX paths on either host."""
    value = str(path).replace("\\", "/")
    if not value.startswith("/") and not re.match(r"^[A-Za-z]:/", value):
        value = posixpath.join(str(working_directory).replace("\\", "/"), value)
    value = posixpath.normpath(value)
    if re.match(r"^[A-Za-z]:/", value) or value.startswith("//"):
        value = value.casefold()
    return value


def exact_source(entries, expected, working_directory="", filename_key="file"):
    wanted = normalized_source(expected)
    matches = [entry for entry in entries if normalized_source(
        entry.get(filename_key, ""), working_directory) == wanted]
    if len(matches) != 1:
        raise CoverageError("source_match_failed",
                            f"Expected one exact production source, found {len(matches)}: {wanted}")
    return matches[0]


def gcov_summary(document, expected):
    entry = exact_source(document["files"], expected,
                         document.get("current_working_directory", ""))
    lines = entry["lines"]
    physical_lines = {}
    for line in lines:
        number = line["line_number"]
        physical_lines[number] = physical_lines.get(number, False) or line["count"] > 0
    branches = [branch for line in lines for branch in line.get("branches", [])]
    functions = entry["functions"]
    return {
        "backend": "gcov",
        "export_format_version": document.get("format_version"),
        "producer_version": document.get("gcc_version"),
        "source": entry["file"],
        "metrics": {
            "line_records": {"count": len(lines), "covered": sum(line["count"] > 0 for line in lines)},
            "unique_lines": {"count": len(physical_lines), "covered": sum(physical_lines.values())},
            "functions": {"count": len(functions), "covered": sum(fn["execution_count"] > 0 for fn in functions)},
            "raw_branch_outcomes": {"count": len(branches), "covered": sum(branch["count"] > 0 for branch in branches)},
        },
        "metric_semantics": "GCC emitted records; unique lines merge repeated line numbers. Raw branches include compiler exception edges.",
    }


def llvm_summary(document, expected):
    if document.get("type") != "llvm.coverage.json.export":
        raise CoverageError("invalid_export", "Unexpected LLVM export type")
    entries = [entry for unit in document["data"] for entry in unit["files"]]
    entry = exact_source(entries, expected, filename_key="filename")
    metrics = entry["summary"]
    for required in ("lines", "functions", "regions"):
        if required not in metrics:
            raise CoverageError("invalid_export", f"LLVM export lacks {required} summary")
    return {
        "backend": "llvm-source-coverage",
        "export_format_version": document.get("version"),
        "source": entry["filename"],
        # These are the exporter's per-file counts. The global functions list
        # can include other files even when export was given a source filter.
        "metrics": {**metrics, **{key: None for key in
            ("instantiations", "branches") if key not in metrics}},
        "metric_semantics": "LLVM per-file summary, retaining native lines/functions/instantiations/regions/branches. Missing optional metrics are unavailable, not zero.",
    }


def compiler_path(build):
    for line in (build / "CMakeCache.txt").read_text(encoding="utf-8").splitlines():
        match = re.match(r"CMAKE_CXX_COMPILER(?::[^=]+)?=(.+)", line)
        if match:
            return Path(match.group(1)).resolve()
    return None


def nearby_tool(name, toolchain, compiler):
    major = toolchain.get("compiler_version", "").split(".")[0]
    names = [f"{name}-{major}", name] if major else [name]
    if compiler:
        for candidate in names:
            found = shutil.which(str(compiler.parent / candidate))
            if found:
                return found
    for candidate in names:
        found = shutil.which(candidate)
        if found:
            return found
    raise CoverageError("missing_tools", f"No compatible candidate for {name}")


def checked_run(run, name, command, **kwargs):
    process = run(name, command, **kwargs)
    if process.returncode:
        raise CoverageError("tool_failed", f"{name} exited {process.returncode}; see retained log")
    return process


def collect(build, binary, source, source_sha256, toolchain, run):
    directory = build / "coverage"
    directory.mkdir(exist_ok=True)
    result = {"backend": toolchain["backend"], "toolchain": toolchain,
              "status": "not_collected", "tools": {}}
    summary = None
    try:
        compiler = compiler_path(build)
        result["compiler_path"] = str(compiler) if compiler else None
        if toolchain["backend"] == "gcov":
            notes = [path for path in build.rglob("*.gcno") if path.name.casefold() in
                     ("fftextctrl.cpp.gcno", "fftextctrl.cpp.obj.gcno", "fftextctrl.cpp.o.gcno")]
            if len(notes) != 1:
                raise CoverageError("missing_profiles", f"Expected one production GCOV note file, found {len(notes)}")
            if not notes[0].with_suffix(".gcda").is_file():
                raise CoverageError("missing_profiles", "Native run did not write the production .gcda profile")
            gcov = nearby_tool("gcov", toolchain, compiler)
            version = checked_run(run, "gcov-version", [gcov, "--version"])
            result["tools"]["gcov"] = {"path": gcov, "version": version.stdout.strip()}
            checked_run(run, "gcov-export", [gcov, "-j", "-b", "-c", str(notes[0])], cwd=directory)
            documents = [json.loads(gzip.decompress(path.read_bytes()))
                         for path in directory.glob("*.gcov.json.gz")]
            matches = []
            for document in documents:
                try:
                    matches.append(gcov_summary(document, source))
                except CoverageError as error:
                    if error.status != "source_match_failed":
                        raise
                    # gcov may export prerequisites too. Only an exact source
                    # match is accepted, and multiple matching exports fail.
                    if any(normalized_source(entry.get("file", ""), document.get("current_working_directory", ""))
                           == normalized_source(source) for entry in document.get("files", [])):
                        raise
            if len(matches) != 1:
                raise CoverageError("source_match_failed", f"Expected one matching GCOV export, found {len(matches)}")
            summary = matches[0]
        elif toolchain["backend"] == "llvm-source-coverage":
            profiles = sorted(directory.glob("*.profraw"))
            if not profiles:
                raise CoverageError("missing_profiles", "Native run did not write an LLVM .profraw profile")
            commands = {}
            for name in ("llvm-profdata", "llvm-cov"):
                if toolchain.get("compiler_id") == "AppleClang" and shutil.which("xcrun"):
                    located = checked_run(run, name + "-find", [shutil.which("xcrun"), "--find", name])
                    executable = located.stdout.strip()
                    if not Path(executable).is_file():
                        raise CoverageError("missing_tools", f"xcrun did not resolve {name} to a file")
                else:
                    executable = nearby_tool(name, toolchain, compiler)
                version = checked_run(run, name + "-version", [executable, "--version"])
                result["tools"][name] = {"path": executable, "version": version.stdout.strip()}
                commands[name] = executable
            merged = directory / "fftextctrl.profdata"
            checked_run(run, "llvm-profdata-merge", [commands["llvm-profdata"], "merge", "-sparse",
                *map(str, profiles), "-o", str(merged)])
            exported = directory / "llvm-export.json"
            checked_run(run, "llvm-cov-export", [commands["llvm-cov"], "export", str(binary),
                "-instr-profile=" + str(merged), str(source)], stdout_path=exported)
            summary = llvm_summary(json.loads(exported.read_text(encoding="utf-8")), source)
        else:
            raise CoverageError("unsupported_compiler", "No coverage instrumentation backend for this compiler")
        summary["source_sha256"] = source_sha256
        result["status"] = "collected"
    except CoverageError as error:
        result.update(status=error.status, error=str(error))
    except (KeyError, TypeError, ValueError) as error:
        result.update(status="invalid_export", error=str(error))
    except OSError as error:
        result.update(status="io_failed", error=str(error))
    finally:
        artifacts = set(path for path in directory.rglob("*") if path.is_file())
        artifacts.update(build.rglob("*.gcno"))
        artifacts.update(build.rglob("*.gcda"))
        result["artifact_sha256"] = {
            path.relative_to(build).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(artifacts)
        }
    return result, summary
