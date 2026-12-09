#!/usr/bin/env python3
"""Execute original packaging fragments with a tiny public executable fixture.

The macOS file-layout and universal-input tests run on POSIX and do not claim
Mach-O linking or a macOS application launch. AppImage network/download/tool
steps are outside this offline fixture. No slicer application is substituted
into native coverage by these packaging checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
BASELINE = "c45cc8216c184574c36873314ae7caea67c7a1ad"
FILES = ["CMakeLists.txt", "src/CMakeLists.txt", "version.inc", "build_release_macos.sh",
         "src/platform/unix/BuildLinuxImage.sh.in", "src/platform/unix/build_appimage.sh.in",
         "src/platform/unix/Orca-Flashforge.desktop"]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def tree_hashes(folder):
    return {p.relative_to(folder).as_posix(): digest(p.read_bytes())
            for p in sorted(folder.rglob("*")) if p.is_file()}


def require(value, message):
    if not value:
        raise AssertionError(message)


def text_between(text, begin, end):
    require(text.count(begin) == 1, f"ambiguous source marker: {begin}")
    start = text.index(begin) + len(begin)
    require(end in text[start:], f"missing source marker: {end}")
    return text[start:text.index(end, start)]


class Fixture:
    def __init__(self, repo, output, baseline=None):
        self.repo, self.output = Path(repo), Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.source = {name: subprocess.check_output(["git", "show", f"{baseline}:{name}"], cwd=repo).decode()
                       if baseline else (self.repo / name).read_text(encoding="utf-8") for name in FILES}
        self.baseline = baseline
        self.results = []
        self.log = []

    def run(self, argv, cwd, env=None):
        proc = subprocess.run(argv, cwd=cwd, text=True, capture_output=True, env=env)
        self.log.append({"argv": argv, "cwd": str(cwd), "returncode": proc.returncode,
                         "stdout": proc.stdout, "stderr": proc.stderr})
        require(proc.returncode == 0, f"command failed: {argv[0]} ({proc.returncode}): {proc.stderr[-1000:]}")
        return proc

    def value(self, name, source="src/CMakeLists.txt"):
        pattern = rf'set\(\s*{re.escape(name)}\s+"([^"\n]+)"\s*\)'
        matches = re.findall(pattern, self.source[source], re.I)
        require(len(set(matches)) == 1, f"ambiguous/missing CMake value {name} in {source}")
        return matches[0]

    def properties(self):
        match = re.search(r'set_target_properties\(Orca-Flashforge PROPERTIES\s+MACOSX_BUNDLE TRUE(.*?)\n\s*\)',
                          self.source["src/CMakeLists.txt"], re.S)
        require(match is not None, "missing app target properties")
        props = dict(re.findall(r'(\w+)\s+"([^"]+)"', match.group(1)))
        require(props["OUTPUT_NAME"] == props["BUNDLE_OUTPUT_NAME"], "bundle and executable names differ")
        return props

    def resources(self, dest):
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(self.repo / "resources/profiles", dest / "profiles")
        (dest / "images").mkdir()
        for size in [32, 128, 192]:
            path = self.repo / f"resources/images/Orca-Flashforge_{size}px.png"
            shutil.copy2(path, dest / "images" / path.name)
        return tree_hashes(dest / "profiles")

    def executable(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        source = directory / "sentinel.c"
        source.write_text('#include <stdio.h>\nint main(int n,char **v){for(int i=1;i<n;i++) puts(v[i]);return 0;}\n')
        binary = directory / self.properties()["OUTPUT_NAME"]
        self.run([os.environ.get("CC", "cc"), str(source), "-o", str(binary)], directory)
        source.unlink()
        return binary

    def linux_aliases(self, work):
        binary = self.executable(work)
        original = binary.read_bytes()
        block = text_between(self.source["src/CMakeLists.txt"],
                             'if (NOT WIN32 AND NOT APPLE)\n', '    configure_file(')
        commands = re.findall(r'COMMAND \$\{CMAKE_COMMAND\} -E create_symlink (.+)', block)
        require(len(commands) == 2, "expected two Linux alias commands")
        for command in commands:
            self.run([os.environ.get("CMAKE", "cmake"), "-E", "create_symlink", *shlex.split(command)], work)
        require(not binary.is_symlink() and binary.is_file() and binary.read_bytes() == original,
                "post-build aliases must preserve the real executable")
        for alias in ["FlashStudio", "flash studio"]:
            path = work / alias
            require(path.is_symlink() and path.resolve() == binary.resolve(), "alias resolves to actual executable")
            proc = self.run([str(path), "one argument with spaces", "two"], work)
            require(proc.stdout == "one argument with spaces\ntwo\n", "alias preserves argv")
        return {"binary_sha256": digest(original), "aliases": ["FlashStudio", "flash studio"]}

    def configured(self, name, command):
        values = {"SLIC3R_APP_CMD": command,
                  "SLIC3R_APP_KEY": self.value("SLIC3R_APP_KEY", "version.inc"),
                  "SoftFever_VERSION": self.value("SoftFever_VERSION", "version.inc")}
        text = self.source[name]
        for key, value in values.items():
            text = text.replace("@" + key + "@", value)
        require(not re.search(r'@[A-Za-z0-9_]+@', text), "unresolved template variable")
        return text

    def linux_package(self, work, appimage=False):
        source = work / "source directory with spaces"
        build = source / "build"
        (build / "src").mkdir(parents=True)
        expected = self.resources(source / "resources")
        command = self.value("SLIC3R_APP_CMD")
        binary = self.executable(build / "src")
        original = digest(binary.read_bytes())
        alias = binary.parent / command
        if alias != binary:
            alias.symlink_to(binary.name)
        script = build / "BuildLinuxImage.sh"
        script.write_text(self.configured("src/platform/unix/BuildLinuxImage.sh.in", command))
        env = dict(os.environ, XDG_SESSION_TYPE="x11")
        env.pop("BUILD_IMAGE", None)
        self.run(["bash", str(script)], build, env)
        wrapper = build / "package" / command
        packaged_binary = build / "package/bin" / command
        require(packaged_binary.is_file() and digest(packaged_binary.read_bytes()) == original,
                "Linux package must contain unmodified executable")
        require(wrapper.is_file() and os.access(wrapper, os.X_OK), "Linux package wrapper must be executable")
        args = ["model with spaces.3mf", "模型.stl"]
        proc = self.run([str(wrapper), *args], work, env)
        require(proc.stdout == "\n".join(args) + "\n", "Linux wrapper must preserve argv and its spaced directory")
        require(tree_hashes(build / "package/resources/profiles") == expected, "Linux package preserves all profile bytes")
        result = {"profile_files": len(expected), "binary_sha256": original,
                  "wrapper": command, "argv_preserved": True}
        if appimage:
            app_command = self.value("SLIC3R_APP_CMD", "CMakeLists.txt")
            require(app_command == command, "AppImage and package templates must use the same executable")
            configured = self.configured("src/platform/unix/build_appimage.sh.in", app_command)
            # Execute only resource/wrapper staging. The tool download and
            # architecture-specific AppImage creation are not emulated.
            fragment = text_between(configured, "sed -i -e", "\n\n\nif [ -f /.dockerenv ]")
            fragment = "sed -i -e" + fragment
            self.run(["bash", "-e", "-c", fragment], build / "package", env)
            app_run = build / "package/AppRun"
            require(app_run.is_file() and os.access(app_run, os.X_OK), "AppImage stages an executable AppRun")
            proc = self.run([str(app_run), *args], work, env)
            require(proc.stdout == "\n".join(args) + "\n", "AppRun preserves argv")
            require(tree_hashes(build / "package/resources/profiles") == expected, "AppImage staging preserves profiles")
            result.update(appimage_staging=True, appimage_tool_executed=False)
        return result

    def mac_copy(self, work, config=""):
        build = work / "build directory with spaces"
        source_app = build / "src" / config.lstrip("/") / (self.properties()["BUNDLE_OUTPUT_NAME"] + ".app")
        (source_app / "Contents/MacOS").mkdir(parents=True)
        (source_app / "Contents/MacOS" / self.properties()["OUTPUT_NAME"]).write_bytes(b"macOS layout sentinel\x00")
        expected = self.resources(work / "actual resources")
        (source_app / "Contents/Resources").symlink_to(work / "actual resources", target_is_directory=True)
        text = self.source["build_release_macos.sh"]
        fragment = text_between(text, '    echo "Fix macOS app package..."\n', '    # extract version')
        env = dict(os.environ, PROJECT_BUILD_DIR=str(build), BUILD_DIR_CONFIG_SUBDIR=config)
        self.run(["bash", "-e", "-c", fragment], work, env)
        packaged = build / "Orca-Flashforge/Orca-Flashforge.app/Contents"
        require(not (packaged / "Resources").is_symlink(), "macOS package must materialize resources")
        require(tree_hashes(packaged / "Resources/profiles") == expected, "macOS copy preserves all profile bytes")
        binary = packaged / "MacOS" / self.properties()["OUTPUT_NAME"]
        require(binary.read_bytes() == b"macOS layout sentinel\x00", "macOS copy preserves executable")
        return {"profile_files": len(expected), "config_subdir": config,
                "native_macos_application_executed": False}

    def mac_universal_inputs(self, work):
        output_name = self.properties()["OUTPUT_NAME"]
        for arch in ["x86_64", "arm64"]:
            app = work / f"build_{arch}/Orca-Flashforge/Orca-Flashforge.app/Contents/MacOS"
            app.mkdir(parents=True)
            (app / output_name).write_bytes(arch.encode())
        text = self.source["build_release_macos.sh"]
        fragment = text_between(text, "    # Create universal binary\n", "\n}\n\ncase ")
        # File-input assertion only. This test does not provide a replacement
        # lipo implementation or claim that concatenation creates a fat binary.
        fake = """lipo() {
  test "$#" -eq 5 && test "$1" = -create && test "$4" = -output || return 91
  test -f "$2" && test -f "$3" || return 92
  printf '%s\\n%s\\n' "$2" "$3" > "$ORCA_LIPO_INPUT_LOG"
  printf 'fixture output, not Mach-O\\n' > "$5"
}
"""
        env = dict(os.environ, PROJECT_DIR=str(work), ORCA_LIPO_INPUT_LOG=str(work / "lipo-inputs.txt"))
        self.run(["bash", "-e", "-c", fake + fragment], work, env)
        inputs = (work / "lipo-inputs.txt").read_text().splitlines()
        require([Path(p).read_bytes() for p in inputs] == [b"x86_64", b"arm64"], "universal staging resolves both binaries")
        return {"input_names": [Path(p).name for p in inputs], "native_lipo_executed": False}

    def desktop(self, work):
        line = next(line for line in self.source["src/platform/unix/Orca-Flashforge.desktop"].splitlines()
                    if line.startswith("Exec="))
        tokens = shlex.split(line[len("Exec="):])
        binary = self.executable(work)
        require(tokens == [binary.name, "%F"], "desktop Exec must name the installed target and retain file field")
        validator = shutil.which("desktop-file-validate")
        if validator:
            desktop = work / "Orca-Flashforge.desktop"
            desktop.write_text(self.source["src/platform/unix/Orca-Flashforge.desktop"])
            self.run([validator, str(desktop)], work)
        env = dict(os.environ, PATH=str(work) + os.pathsep + os.environ["PATH"])
        result = self.run([tokens[0], "file one.3mf", "file-two.stl"], work, env)
        require(result.stdout == "file one.3mf\nfile-two.stl\n", "desktop executable reference resolves via PATH")
        return {"exec_tokens": tokens, "desktop_file_validate": bool(validator),
                "desktop_environment_launched": False,
                "specification": "https://specifications.freedesktop.org/desktop-entry/1.4/exec-variables.html"}

    def resource_install(self, work):
        project = work / "project"
        project.mkdir()
        expected = self.resources(project / "resources")
        desktop = project / "src/platform/unix/Orca-Flashforge.desktop"
        desktop.parent.mkdir(parents=True)
        desktop.write_text(self.source["src/platform/unix/Orca-Flashforge.desktop"])
        fragment = text_between(self.source["CMakeLists.txt"],
                                "# Resources install target, configure fhs.hpp on UNIX\n",
                                'install(FILES ${CMAKE_SOURCE_DIR}/LICENSE.txt')
        header = """cmake_minimum_required(VERSION 3.16)
project(OrcaProfileResourceInstall NONE)
set(SLIC3R_RESOURCES_DIR "${CMAKE_CURRENT_SOURCE_DIR}/resources")
set(CMAKE_INSTALL_DATAROOTDIR share)
set(CMAKE_INSTALL_FULL_DATAROOTDIR "${CMAKE_INSTALL_PREFIX}/share")
if(LANE STREQUAL windows)
  set(WIN32 TRUE)
elseif(LANE STREQUAL fhs)
  set(SLIC3R_FHS TRUE)
elseif(LANE STREQUAL macos)
  set(CMAKE_MACOSX_BUNDLE TRUE)
endif()
"""
        (project / "CMakeLists.txt").write_text(header + fragment)
        lanes = []
        for lane in ["windows", "fhs", "portable", "macos"]:
            build, prefix = work / ("build-" + lane), work / ("install-" + lane)
            self.run([os.environ.get("CMAKE", "cmake"), "-S", str(project), "-B", str(build),
                      "-DLANE=" + lane, "-DCMAKE_INSTALL_PREFIX=" + str(prefix)], work)
            self.run([os.environ.get("CMAKE", "cmake"), "--install", str(build)], work)
            if lane == "macos":
                require(not prefix.exists(), "macOS resources are packaged by copy step, not this empty install branch")
                lanes.append({"selector": lane, "profile_files": 0, "resource_method": "mac_copy"})
                continue
            resource_dir = prefix / ("share/Orca-Flashforge" if lane == "fhs" else "resources")
            require(tree_hashes(resource_dir / "profiles") == expected, "install branch must preserve every profile byte")
            lanes.append({"selector": lane, "profile_files": len(expected)})
            shutil.rmtree(prefix)
        return {"lanes": lanes, "native_os_matrix": False,
                "fragment_sha256": digest(fragment.encode()), "profile_files": len(expected)}

    def execute(self, selected=None):
        groups = {"linux-aliases": self.linux_aliases,
                  "linux-package": self.linux_package,
                  "appimage-staging": lambda w: self.linux_package(w, True),
                  "macos-copy": self.mac_copy,
                  "macos-debug-copy": lambda w: self.mac_copy(w, "/Debug"),
                  "macos-universal-inputs": self.mac_universal_inputs,
                  "desktop-exec": self.desktop,
                  "resource-install": self.resource_install}
        for name, function in groups.items():
            if selected and name not in selected:
                continue
            with tempfile.TemporaryDirectory(prefix="orca-packaging-" + name + "-") as tmp:
                try:
                    details = function(Path(tmp))
                    self.results.append({"name": name, "pass": True, **details})
                except (AssertionError, OSError, subprocess.CalledProcessError) as exc:
                    self.results.append({"name": name, "pass": False, "failure": str(exc)})
        report = {"schema": "orca.public-packaging-contracts.v1", "baseline": self.baseline,
                  "source_sha256": {name: digest(value.encode()) for name, value in self.source.items()},
                  "groups": self.results, "all_pass": all(row["pass"] for row in self.results),
                  "native_application_coverage": False, "commands": self.log}
        (self.output / "results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--negative-controls", action="store_true")
    parser.add_argument("--isolated-controls-only", action="store_true")
    args = parser.parse_args()
    success = True
    if not args.isolated_controls_only:
        current = Fixture(args.repo, args.output / "repaired").execute()
        print(json.dumps({"repaired": current["groups"]}, indent=2))
        success = current["all_pass"]
    if args.negative_controls:
        original = Fixture(args.repo, args.output / "original", BASELINE).execute()
        required = {"linux-aliases", "linux-package", "appimage-staging", "macos-copy",
                    "macos-debug-copy", "macos-universal-inputs", "desktop-exec"}
        failed = {row["name"] for row in original["groups"] if not row["pass"]}
        require(required <= failed, "original defects must be rejected by independent packaging assertions")
        original_by_name = {row["name"]: row for row in original["groups"]}
        require(original_by_name["resource-install"]["pass"], "original unchanged install commands must still pass")
        require(original_by_name["linux-aliases"].get("failure") ==
                "post-build aliases must preserve the real executable", "alias control must fail at binary preservation")
        print(json.dumps({"original": original["groups"]}, indent=2))
    if args.negative_controls or args.isolated_controls_only:
        # The full old AppImage group stops at the old Linux package defect.
        # Isolate its two additional defects after preparing a valid package.
        controls = []
        for name, target in [("appimage-command", "CMakeLists.txt"),
                             ("appimage-quoting", "src/platform/unix/build_appimage.sh.in"),
                             ("wrapper-spaced-path", "src/platform/unix/BuildLinuxImage.sh.in")]:
            fixture = Fixture(args.repo, args.output / name)
            old = subprocess.check_output(["git", "show", BASELINE + ":" + target], cwd=args.repo).decode()
            if name == "wrapper-spaced-path":
                current_line = next(line for line in fixture.source[target].splitlines() if line.startswith("DIR="))
                old_line = next(line for line in old.splitlines() if line.startswith("DIR="))
                require(current_line != old_line, "wrapper path witness must change")
                fixture.source[target] = fixture.source[target].replace(current_line, old_line)
            else:
                fixture.source[target] = old
            group = "linux-package" if name == "wrapper-spaced-path" else "appimage-staging"
            report = fixture.execute({group})
            require(len(report["groups"]) == 1 and not report["groups"][0]["pass"], "isolated old packaging defect must fail")
            failure = report["groups"][0]["failure"]
            if name == "appimage-command":
                require(failure == "AppImage and package templates must use the same executable", "command witness must identify mismatch")
            elif name == "appimage-quoting":
                require("sed:" in failure and "bin/flash" in failure, "quoting witness must identify split path")
            else:
                require("bin/flash studio" in failure and "No such file" in failure, "wrapper witness must identify broken directory")
            controls.append({"name": name, "original_source": target, "failure": failure})
        (args.output / "isolated-controls.json").write_text(json.dumps(controls, indent=2) + "\n")
        print(json.dumps({"isolated_original_controls": controls}, indent=2))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
