#!/usr/bin/env python3
"""Adversarial transport and lifecycle checks. No authentication or remote work."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import warnings
import zipfile

import bundle
import cli
import remote


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def overlay(path, files=None, *, mutate=None, file_modes=None, extra=None, manifest_bytes=None):
    files = files if files is not None else {"tests/flashforge/example.cpp": b"fixture\n"}
    manifest = {"schema_version": 1, "fork_commit": remote.FROZEN,
                "fork_url": "https://github.com/FlashForge/Orca-Flashforge.git",
                "production_changes": [], "overlay_type": "tests_only_with_three_inherited_test_repairs",
                "files": {name: {"bytes": len(value), "sha256": sha(value)} for name, value in files.items()}}
    if mutate:
        mutate(manifest)
    with warnings.catch_warnings(), zipfile.ZipFile(path, "w") as archive:
        warnings.simplefilter("ignore", UserWarning)
        for name, payload in files.items():
            info = zipfile.ZipInfo(name)
            info.external_attr = (file_modes or {}).get(name, stat.S_IFREG | 0o644) << 16
            archive.writestr(info, payload)
        archive.writestr("BUNDLE_MANIFEST.json", manifest_bytes or json.dumps(manifest))
        if extra:
            archive.writestr(*extra)
    return manifest


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "input.zip"
        self.repo = self.root / "repository"
        self.repo.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def test_valid_test_overlay_and_inherited_repair(self):
        files = {"tests/flashforge/a.cpp": b"source", "tests/libslic3r/test_png_io.cpp": b"repair"}
        overlay(self.archive, files)
        self.assertEqual(set(bundle.verify(self.archive)["files"]), set(files))
        remote.unpack_overlay(self.archive, self.repo)
        for name, value in files.items():
            self.assertEqual((self.repo / name).read_bytes(), value)

    def test_declared_obj_helper_repair_requires_the_exact_explicit_manifest(self):
        files = {"tests/test_utils.hpp": b"test-only OBJ signature repair fixture"}
        overlay(self.archive, files)
        with self.assertRaisesRegex(RuntimeError, "Non-test overlay"):
            remote.unpack_overlay(self.archive, self.repo)
        self.assertFalse((self.repo / "tests/test_utils.hpp").exists())
        overlay(self.archive, files, mutate=lambda manifest: manifest.update(
            overlay_type="tests_only_with_declared_inherited_test_repairs", inherited_test_repairs=sorted(remote.REPAIRS)))
        remote.unpack_overlay(self.archive, self.repo)
        self.assertEqual((self.repo / "tests/test_utils.hpp").read_bytes(), files["tests/test_utils.hpp"])

    def test_declared_repair_manifest_cannot_expand_or_omit_fixed_paths(self):
        fixed = sorted(remote.REPAIRS)
        for repairs in (fixed + ["src/libslic3r/Config.cpp"], fixed[:-1], list(reversed(fixed)), True):
            with self.subTest(repairs=repairs):
                overlay(self.archive, {"tests/test_utils.hpp": b"fixture"}, mutate=lambda manifest: manifest.update(
                    overlay_type="tests_only_with_declared_inherited_test_repairs", inherited_test_repairs=repairs))
                with self.assertRaisesRegex(RuntimeError, "repair contract"):
                    remote.unpack_overlay(self.archive, self.repo)
        self.assertEqual(list(self.repo.iterdir()), [])

    def test_four_repair_contract_does_not_admit_later_type_repairs(self):
        def contract(paths):
            return lambda manifest: manifest.update(
                overlay_type="tests_only_with_declared_inherited_test_repairs",
                inherited_test_repairs=sorted(paths))
        overlay(self.archive, {"tests/test_utils.hpp": b"existing OBJ helper"},
                mutate=contract(remote.OBJ_REPAIRS))
        self.assertEqual(set(bundle.verify(self.archive)["files"]), {"tests/test_utils.hpp"})
        later = remote.REPAIRS - remote.OBJ_REPAIRS
        self.assertEqual(later, {"tests/libslic3r/test_clipper_utils.cpp", "tests/libslic3r/test_marchingsquares.cpp"})
        for name in sorted(later):
            with self.subTest(name=name):
                overlay(self.archive, {name: b"type repair"}, mutate=contract(remote.OBJ_REPAIRS))
                with self.assertRaisesRegex(RuntimeError, "Non-test overlay"):
                    remote.unpack_overlay(self.archive, self.repo)
                self.assertFalse((self.repo / name).exists())
        files = {name: b"explicitly declared type repair" for name in later}
        overlay(self.archive, files, mutate=contract(remote.REPAIRS))
        remote.unpack_overlay(self.archive, self.repo)
        for name, value in files.items():
            self.assertEqual((self.repo / name).read_bytes(), value)

    def test_explicit_repair_contract_still_rejects_other_inherited_files(self):
        for name in ("tests/CMakeLists.txt", "tests/test_utils.cpp", "src/libslic3r/Format/OBJ.cpp"):
            with self.subTest(name=name):
                overlay(self.archive, {name: b"forbidden"}, mutate=lambda manifest: manifest.update(
                    overlay_type="tests_only_with_declared_inherited_test_repairs", inherited_test_repairs=sorted(remote.REPAIRS)))
                with self.assertRaisesRegex(RuntimeError, "Non-test overlay"):
                    remote.unpack_overlay(self.archive, self.repo)
        self.assertEqual(list(self.repo.iterdir()), [])

    def test_late_hash_failure_leaves_earlier_destination_untouched(self):
        target = self.repo / "tests/flashforge/a.cpp"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"old")
        overlay(self.archive, {"tests/flashforge/a.cpp": b"new", "tests/flashforge/z.cpp": b"bad"},
                mutate=lambda manifest: manifest["files"]["tests/flashforge/z.cpp"].update(sha256="0" * 64))
        with self.assertRaisesRegex(RuntimeError, "bytes changed"):
            remote.unpack_overlay(self.archive, self.repo)
        self.assertEqual(target.read_bytes(), b"old")

    def test_path_aliases_and_production_paths_are_rejected(self):
        bad = ["/tests/flashforge/a", "tests/flashforge/../src/a", "tests/flashforge/./a",
               "tests//flashforge/a", "tests\\flashforge\\a", "tests/flashforge/a\n", "src/libslic3r/a.cpp"]
        for name in bad:
            with self.subTest(name=name):
                overlay(self.archive, {name: b"x"})
                with self.assertRaises(RuntimeError):
                    remote.unpack_overlay(self.archive, self.repo)
        self.assertEqual(list(self.repo.iterdir()), [])

    def test_duplicate_zip_members_and_json_keys_rejected(self):
        overlay(self.archive, extra=("tests/flashforge/example.cpp", b"duplicate"))
        with self.assertRaisesRegex(RuntimeError, "Duplicate"):
            bundle.verify(self.archive)
        manifest = overlay(self.archive)
        raw = json.dumps(manifest).replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1')
        overlay(self.archive, manifest_bytes=raw)
        with self.assertRaisesRegex(RuntimeError, "Duplicate JSON"):
            bundle.verify(self.archive)

    def test_symlink_and_special_zip_members_rejected(self):
        name = "tests/flashforge/alias"
        for mode in [stat.S_IFLNK | 0o777, stat.S_IFIFO | 0o600, stat.S_IFDIR | 0o755]:
            with self.subTest(mode=mode):
                overlay(self.archive, {name: b"../../src"}, file_modes={name: mode})
                with self.assertRaisesRegex(RuntimeError, "Non-regular"):
                    bundle.verify(self.archive)

    def test_destination_symlink_into_production_rejected(self):
        (self.repo / "src").mkdir()
        (self.repo / "tests").mkdir()
        (self.repo / "tests/flashforge").symlink_to(self.repo / "src", target_is_directory=True)
        overlay(self.archive)
        with self.assertRaisesRegex(RuntimeError, "traverses a symlink"):
            remote.unpack_overlay(self.archive, self.repo)
        self.assertEqual(list((self.repo / "src").iterdir()), [])

    def test_file_directory_conflict_rejected_before_writes(self):
        overlay(self.archive, {"tests/flashforge/alias": b"file", "tests/flashforge/alias/x": b"child"})
        with self.assertRaisesRegex(RuntimeError, "conflicts with a directory"):
            remote.unpack_overlay(self.archive, self.repo)
        self.assertEqual(list(self.repo.iterdir()), [])

    def test_baseline_and_production_metadata_rejected(self):
        for key, value in [("fork_commit", "0" * 40), ("schema_version", True),
                           ("production_changes", ["src/x.cpp"]), ("fork_url", "https://invalid.example/fork")]:
            with self.subTest(key=key):
                overlay(self.archive, mutate=lambda manifest: manifest.update({key: value}))
                with self.assertRaises(RuntimeError):
                    bundle.verify(self.archive)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.work = Path(self.temp.name)
        self.repo = self.work / "Orca-Flashforge"
        self.build = self.repo / "build/native"
        self.build.mkdir(parents=True)
        (self.work / "logs").mkdir()
        self.state = {"status": "passed", "bundle_sha256": "a" * 64}

    def tearDown(self):
        self.temp.cleanup()

    def result(self, payloads):
        hashes = {}
        for name, payload in payloads.items():
            path = self.build / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
            hashes[name] = sha(payload)
        (self.build / "RESULT.json").write_text(json.dumps({"artifact_sha256": hashes}))

    def test_all_declared_artifacts_exported_regardless_extension(self):
        payloads = {"fixture-source.cpp": b"fixture", "runner-source.py": b"runner",
                    "proof/lakefile.toml": b"config", "native-test": b"executable fixture", "unusual.payload": b"raw"}
        self.result(payloads)
        info = remote.export_evidence(self.work, self.repo, self.state)
        manifest = cli.validate_export(Path(info["path"]), info["sha256"])
        for name, payload in payloads.items():
            entry = "Orca-Flashforge/build/native/" + name
            self.assertEqual(manifest["files"][entry]["sha256"], sha(payload))
            self.assertEqual(manifest["report_artifact_bindings"][entry], sha(payload))

    def test_missing_or_changed_bound_artifact_marks_export_failed(self):
        for change in ["missing", "changed"]:
            with self.subTest(change=change):
                self.state = {"status": "passed", "bundle_sha256": "a" * 64}
                self.result({"unusual.payload": b"recorded"})
                if change == "missing":
                    (self.build / "unusual.payload").unlink()
                else:
                    (self.build / "unusual.payload").write_bytes(b"changed")
                info = remote.export_evidence(self.work, self.repo, self.state)
                manifest = cli.validate_export(Path(info["path"]), info["sha256"])
                self.assertEqual(self.state["status"], "failed")
                self.assertEqual(manifest["remote_job_status"], "failed")
                self.assertTrue(manifest["integrity_errors"])

    def test_declared_fixture_and_original_dependency_maps_are_retained(self):
        records = {}
        for key, name in [("test_sha256", "tests/flashforge/fixture.data"),
                          ("original_dependencies_sha256", "src/original.data")]:
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(key.encode())
            records[key] = {name: sha(key.encode())}
        (self.build / "RESULT.json").write_text(json.dumps(records))
        info = remote.export_evidence(self.work, self.repo, self.state)
        manifest = cli.validate_export(Path(info["path"]), info["sha256"])
        for key, values in records.items():
            for name, expected in values.items():
                self.assertEqual(manifest["report_artifact_bindings"]["Orca-Flashforge/" + name], expected)
                self.assertEqual(manifest["files"]["Orca-Flashforge/" + name]["sha256"], expected)

    def test_changed_fixture_or_original_dependency_fails_export(self):
        for key in ("test_sha256", "original_dependencies_sha256"):
            with self.subTest(key=key):
                self.state = {"status": "passed", "bundle_sha256": "a" * 64}
                path = self.repo / "src/changed.source"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"changed")
                (self.build / "RESULT.json").write_text(json.dumps({key: {"src/changed.source": sha(b"original")}}))
                info = remote.export_evidence(self.work, self.repo, self.state)
                manifest = cli.validate_export(Path(info["path"]), info["sha256"])
                self.assertEqual(self.state["status"], "failed")
                self.assertTrue(any("Changed bound artifact" in x["error"] for x in manifest["integrity_errors"]))

    def test_external_environment_reference_is_verified_and_explicitly_unretained(self):
        with tempfile.TemporaryDirectory() as tmp:
            dependency = Path(tmp) / "compiler"
            dependency.write_bytes(b"installed compiler fixture")
            entry = {"path": str(dependency), "sha256": sha(dependency.read_bytes()), "bytes": dependency.stat().st_size,
                     "role": "compiler_backend", "artifact_retained": False, "coverage_credit": False}
            (self.build / "RESULT.json").write_text(json.dumps({"external_environment_dependencies": [entry]}))
            info = remote.export_evidence(self.work, self.repo, self.state)
            manifest = cli.validate_export(Path(info["path"]), info["sha256"])
            self.assertFalse(manifest["integrity_errors"])
            self.assertEqual(len(manifest["external_dependencies"]), 1)
            observed = manifest["external_dependencies"][0]
            for key, value in entry.items():
                self.assertEqual(observed[key], value)
            self.assertEqual(observed["classification"], "reference_only_environment_dependency")
            self.assertIs(observed["included"], False)
            self.assertIs(observed["verified_on_runtime"], True)
            self.assertNotIn(entry["sha256"], [x["sha256"] for x in manifest["files"].values()])

    def test_bad_external_environment_classification_cannot_hide_integrity_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            dependency = Path(tmp) / "compiler"
            dependency.write_bytes(b"installed compiler fixture")
            internal = self.build / "must-retain-binary"
            internal.write_bytes(dependency.read_bytes())
            base = {"path": str(dependency), "sha256": sha(dependency.read_bytes()), "bytes": dependency.stat().st_size,
                    "role": "compiler_backend", "artifact_retained": False, "coverage_credit": False}
            invalid = [{"artifact_retained": True}, {"coverage_credit": True}, {"bytes": True}, {"bytes": 1},
                       {"sha256": "0" * 64}, {"role": "executed_test_binary"}, {"role": []}, {"path": "relative/compiler"},
                       {"path": str(internal)}, {"unexpected": "unclassified"}]
            for mutation in invalid:
                with self.subTest(mutation=mutation):
                    self.state = {"status": "passed", "bundle_sha256": "a" * 64}
                    (self.build / "RESULT.json").write_text(json.dumps({"external_environment_dependencies": [dict(base, **mutation)]}))
                    info = remote.export_evidence(self.work, self.repo, self.state)
                    manifest = cli.validate_export(Path(info["path"]), info["sha256"])
                    self.assertEqual(self.state["status"], "failed")
                    self.assertTrue(manifest["integrity_errors"])

    def test_display_and_cairo_references_require_exact_external_bytes_and_cannot_hide_job_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            dependency = Path(tmp) / "display-tool"
            dependency.write_bytes(b"installed display executable fixture")
            internal = self.build / "test-binary"
            internal.write_bytes(dependency.read_bytes())
            for role in ("display_server", "display_launcher", "display_auth_tool", "cairo_dependency_configuration"):
                base = {"path": str(dependency), "sha256": sha(dependency.read_bytes()),
                        "bytes": dependency.stat().st_size, "role": role,
                        "artifact_retained": False, "coverage_credit": False}
                for mutation in ({}, {"sha256": "0" * 64}, {"bytes": True}, {"bytes": 1},
                                 {"coverage_credit": True}, {"artifact_retained": True},
                                 {"path": str(internal)}, {"path": "relative/display"},
                                 {"role": []}, {"cookie": "must-not-be-exported"}):
                    with self.subTest(role=role, mutation=mutation):
                        self.state = {"status": "passed", "bundle_sha256": "a" * 64}
                        (self.build / "RESULT.json").write_text(json.dumps({
                            "external_environment_dependencies": [dict(base, **mutation)]}))
                        info = remote.export_evidence(self.work, self.repo, self.state)
                        manifest = cli.validate_export(Path(info["path"]), info["sha256"])
                        if mutation:
                            self.assertEqual(self.state["status"], "failed")
                            self.assertTrue(manifest["integrity_errors"])
                        else:
                            self.assertEqual(self.state["status"], "passed")
                            self.assertFalse(manifest["integrity_errors"])
                            observed, = manifest["external_dependencies"]
                            self.assertEqual(observed["role"], role)
                            self.assertEqual(observed["sha256"], base["sha256"])
                            self.assertIs(observed["included"], False)
                            self.assertIs(observed["coverage_credit"], False)
                            self.assertIs(observed["verified_on_runtime"], True)

    def test_rehashed_outer_zip_does_not_hide_payload_tampering(self):
        self.result({"fixture-source.cpp": b"original"})
        info = remote.export_evidence(self.work, self.repo, self.state)
        source = Path(info["path"])
        changed = self.work / "tampered.zip"
        with zipfile.ZipFile(source) as old, zipfile.ZipFile(changed, "w") as new:
            for item in old.infolist():
                value = old.read(item.filename)
                if item.filename.endswith("fixture-source.cpp"):
                    value = b"tampered"
                new.writestr(item, value)
        with self.assertRaisesRegex(RuntimeError, "bytes changed"):
            cli.validate_export(changed, remote.digest(changed))

    def test_evidence_from_another_job_is_rejected(self):
        self.result({"fixture-source.cpp": b"fixture"})
        info = remote.export_evidence(self.work, self.repo, self.state)
        wrong = {"work_root": "/content/some-other-job", "status": "passed"}
        with self.assertRaisesRegex(RuntimeError, "another job"):
            cli.validate_export(Path(info["path"]), info["sha256"], expected_job=wrong)


class VenvInterpreterTests(unittest.TestCase):
    """Package/interpreter fixtures validate bootstrap selection, not coverage."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.executable = self.bin / "python3.12"
        self.executable.write_text("synthetic executable identity fixture\n")
        self.executable.chmod(0o700)
        self.default = self.bin / "python3"
        self.default.write_text("synthetic Colab default: Python 3.13 without ensurepip\n")
        self.default.chmod(0o700)
        self.ensurepip = self.root / "ensurepip.py"
        self.ensurepip.write_text("# synthetic ensurepip module identity fixture\n")
        self.log = self.root / "selection.json"
        self.depends = "python3.12-venv (>= 3.12.3-0ubuntu2.1), python3 (= 3.12.3-0ubuntu2.1)"

    def tearDown(self):
        self.temp.cleanup()

    def identity(self):
        return {"executable": str(self.executable), "version": "3.12.3 synthetic fixture", "version_info": [3, 12, 3],
                "implementation": "cpython", "ensurepip_file": str(self.ensurepip), "ensurepip_version": "24.0"}

    def inspect(self, *, dependencies=None, identity=None, probe_exit=0, probe_stderr=""):
        calls = []
        def run(command, **kwargs):
            calls.append(command)
            self.assertEqual(kwargs["timeout"], 30)
            if command == ["dpkg-query", "-W", "-f=${Depends}", "python3-venv"]:
                return subprocess.CompletedProcess(command, 0, self.depends if dependencies is None else dependencies, "")
            self.assertEqual(command[0], str(self.executable))
            self.assertEqual(command[1:3], ["-I", "-c"])
            value = self.identity() if identity is None else identity
            return subprocess.CompletedProcess(command, probe_exit, json.dumps(value) if probe_exit == 0 else "", probe_stderr)
        with patch.object(remote.subprocess, "run", run):
            result = remote.resolve_venv_interpreter(self.log, dict(os.environ), bin_dir=self.bin)
        return result, calls

    def test_distro_312_dependency_wins_over_colab_313_default(self):
        with patch.object(remote.sys, "executable", str(self.default)):
            (executable, audit), calls = self.inspect()
        self.assertEqual(executable, self.executable)
        self.assertEqual(audit["identity"]["version_info"], [3, 12, 3])
        self.assertEqual(audit["package"], "python3.12-venv")
        self.assertEqual(audit["executable_sha256"], remote.digest(self.executable))
        self.assertEqual(audit["ensurepip_sha256"], remote.digest(self.ensurepip))
        self.assertEqual(json.loads(self.log.read_text()), audit)
        self.assertEqual(len(calls), 2)
        self.assertFalse(any(str(self.default) in command for command in calls))

    def test_malformed_missing_and_ambiguous_package_dependencies_are_rejected(self):
        cases = ["", "python3 (= 3.12.3)", "python3.12-venv | python3.13-venv",
                 "python3.12-venv, python3.12-venv", "python3.12-venv; run-other-command",
                 "python3.12-venv/../../other", "python3.12-venv (>= 3.12),", "python3.012-venv",
                 "python3.10-venv", "python3.12-venv\npython3.13-venv"]
        for dependencies in cases:
            with self.subTest(dependencies=dependencies):
                with self.assertRaises(RuntimeError):
                    self.inspect(dependencies=dependencies)
                audit = json.loads(self.log.read_text())
                self.assertEqual(audit["status"], "failed")
                self.assertEqual(len(audit["commands"]), 1)
                self.assertEqual(audit["commands"][0]["stdout"], dependencies)

    def test_missing_or_nonexecutable_versioned_interpreter_never_falls_back(self):
        for missing in [False, True]:
            with self.subTest(missing=missing):
                if missing:
                    self.executable.unlink()
                else:
                    self.executable.chmod(0o600)
                with self.assertRaisesRegex(RuntimeError, "not executable"):
                    self.inspect()
                audit = json.loads(self.log.read_text())
                self.assertEqual(audit["status"], "failed")
                self.assertEqual(len(audit["commands"]), 1)

    def test_wrong_runtime_version_and_missing_ensurepip_are_recorded_failures(self):
        identity = self.identity()
        identity["version_info"] = [3, 13, 18]
        with self.assertRaisesRegex(RuntimeError, "version differs"):
            self.inspect(identity=identity)
        audit = json.loads(self.log.read_text())
        self.assertEqual(audit["identity"]["version_info"], [3, 13, 18])
        self.assertEqual(audit["status"], "failed")
        failure = "ModuleNotFoundError: No module named 'ensurepip'\n"
        with self.assertRaisesRegex(RuntimeError, "No module named 'ensurepip'"):
            self.inspect(probe_exit=1, probe_stderr=failure)
        audit = json.loads(self.log.read_text())
        self.assertEqual(audit["status"], "failed")
        self.assertEqual(audit["commands"][-1]["exit_code"], 1)
        self.assertEqual(audit["commands"][-1]["stderr"], failure)

    def test_real_versioned_interpreter_and_ensurepip_probe(self):
        minor = sys.version_info.minor
        executable = self.bin / ("python3." + str(minor))
        if executable.exists():
            executable.unlink()
        executable.symlink_to(Path(sys.executable).resolve())
        actual_run = subprocess.run
        def run(command, **kwargs):
            if command[0] == "dpkg-query":
                return subprocess.CompletedProcess(command, 0, "python3." + str(minor) + "-venv, python3", "")
            return actual_run(command, **kwargs)
        with patch.object(remote.subprocess, "run", run):
            selected, audit = remote.resolve_venv_interpreter(self.log, dict(os.environ), bin_dir=self.bin)
        self.assertEqual(selected, executable)
        self.assertEqual(audit["status"], "passed")
        self.assertEqual(audit["identity"]["version_info"], list(sys.version_info[:3]))
        self.assertTrue(Path(audit["identity"]["ensurepip_file"]).is_file())
        self.assertTrue(audit["identity"]["ensurepip_version"])


class ProcessTests(unittest.TestCase):
    def test_archive_alone_does_not_establish_completed_test_compilation(self):
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            command = build / "tests/libslic3r/CMakeFiles/libslic3r_tests.dir/link.txt"
            command.parent.mkdir(parents=True)
            library = build / "src/libslic3r/liblibslic3r.a"
            library.parent.mkdir(parents=True)
            library.write_bytes(b"synthetic archive fixture")
            command.write_text("c++ test.o ../../src/libslic3r/liblibslic3r.a -o tests\n")
            with self.assertRaisesRegex(RuntimeError, "missing objects"):
                remote.validate_link_inputs(build)
            (command.parents[2] / "test.o").write_bytes(b"synthetic object fixture")
            self.assertEqual(remote.validate_link_inputs(build)["object_inputs"], 1)

    def test_actual_child_failure_and_timeout_have_retained_exit_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "logs").mkdir()
            state = {"steps": []}
            with self.assertRaisesRegex(RuntimeError, "exit 7"):
                remote.execute_step(state, work, "fail", [sys.executable, "-c", "raise SystemExit(7)"], cwd=work, env=os.environ)
            self.assertEqual(state["steps"][-1]["exit_code"], 7)
            with self.assertRaises(RuntimeError):
                remote.execute_step(state, work, "timeout", [sys.executable, "-c", "import time; time.sleep(30)"],
                                    cwd=work, env=os.environ, timeout=0.1)
            self.assertTrue(state["steps"][-1]["timed_out"])
            self.assertLess(state["steps"][-1]["exit_code"], 0)
            self.assertEqual(json.loads((work / "job.json").read_text())["steps"], state["steps"])

    def test_foreground_launcher_retains_real_failure_before_job_file_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            bootstrap = work / "bootstrap.py"
            bootstrap.write_text("import time\nprint('boot failure',flush=True)\ntime.sleep(0.2)\nraise SystemExit(7)\n")
            metadata = {"remote_bootstrap": str(bootstrap), "remote_bundle": str(work / "bundle.zip"),
                        "bundle": {"sha256": "0" * 64}, "remote_work": str(work / "job"), "jobs": 1,
                        "components": False, "remote_launch_record": str(work / "launch.json"),
                        "remote_driver_log": str(work / "driver.log")}
            script = work / "start.py"
            script.write_text(cli.launcher(metadata))
            started = time.monotonic()
            run = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=5)
            self.assertGreaterEqual(time.monotonic() - started, 0.2)
            self.assertNotEqual(run.returncode, 0)
            record = json.loads((work / "launch.json").read_text())
            self.assertEqual((record["status"], record["exit_code"]), ("finished", 7))
            self.assertIn("boot failure", (work / "driver.log").read_text())
            again = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=5)
            self.assertNotEqual(again.returncode, 0)
            self.assertEqual(json.loads((work / "launch.json").read_text()), record)


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.prepared = self.root / "prepared"

    def tearDown(self):
        self.temp.cleanup()

    def test_control_timeout_terminates_real_child_without_timing_out_foreground_exec(self):
        program = self.root / "test-cli"
        program.write_text("#!" + sys.executable + "\nimport sys,time\ntime.sleep(0.12 if sys.argv[4]=='exec' else 5)\n")
        program.chmod(0o700)
        base = [str(program), "--auth=oauth2", "--config", str(self.root / "sessions.json")]
        with patch.object(cli, "CLI_CONTROL_TIMEOUT_SECONDS", 0.05), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(subprocess.TimeoutExpired):
                cli.checked([*base, "upload"])
            self.assertEqual(cli.checked([*base, "exec"]), 0)

    def test_control_attempt_retains_real_child_stdout_stderr_and_failure(self):
        program = self.root / "failing-cli"
        program.write_text("#!" + sys.executable + "\nimport sys\nprint('synthetic transfer output',flush=True)\n"
                           "print('HTTPError: 503 Service Unavailable',file=sys.stderr,flush=True)\nraise SystemExit(7)\n")
        program.chmod(0o700)
        base = [str(program), "--auth=adc", "--config", str(self.root / "sessions.json")]
        log = self.root / "attempt.log"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(subprocess.CalledProcessError) as raised:
            cli.checked([*base, "upload"], timeout=1, log_path=log)
        self.assertEqual(raised.exception.returncode, 7)
        self.assertEqual(log.read_text(), "synthetic transfer output\nHTTPError: 503 Service Unavailable\n")
        self.assertTrue(cli.transient_readiness_error(raised.exception, log.read_text()))

    def test_readiness_auth_and_validation_errors_override_incidental_retry_text(self):
        error = subprocess.CalledProcessError(1, ["synthetic-cli", "upload"])
        rejected = ["HTTPError: 403 Forbidden\nRetry status policy: [502,503,504]",
                    "DefaultCredentialsError: credentials unavailable\nConnectionError handling enabled",
                    "ValueError: invalid upload path /content/503/payload",
                    "HTTPError: 401 Unauthorized\nConnectionError: connection reset by peer",
                    "status_code=403\n503 Server Error: Service Unavailable",
                    "ValidationError: upload input invalid\nHTTP/1.1 503 Service Unavailable",
                    "Retry status policy: [502,503,504]", "upload /content/503/payload failed",
                    "ConnectionError handling enabled"]
        for message in rejected:
            with self.subTest(message=message):
                self.assertFalse(cli.transient_readiness_error(error, message))
        timeout = subprocess.TimeoutExpired(["synthetic-cli", "upload"], 10)
        self.assertFalse(cli.transient_readiness_error(timeout, "HTTPError: 403 Forbidden"))
        self.assertTrue(cli.transient_readiness_error(timeout, ""))

    def test_recognizable_http_and_connection_failures_are_retryable(self):
        error = subprocess.CalledProcessError(1, ["synthetic-cli", "upload"])
        messages = ["HTTPError: 503 Service Unavailable", "502 Server Error: Bad Gateway for url: https://example.test/",
                    "HTTP/1.1 504 Gateway Timeout", "status_code=503", "HTTP status: 503",
                    "requests.exceptions.ConnectionError: connection reset by peer",
                    "ReadTimeoutError('read timed out')", "Failed to establish a new connection"]
        for message in messages:
            with self.subTest(message=message):
                self.assertTrue(cli.transient_readiness_error(error, message))

    def test_diagnostic_redactor_preserves_status_and_removes_known_secret_values(self):
        raw = ('HTTPError: 503 Service Unavailable for url: https://example.test/api?authuser=0'
               '&colab-runtime-proxy-token=synthetic-proxy-secret&access_token=synthetic-access-secret'
               '&code=synthetic-auth-code\nAuthorization: Bearer synthetic-bearer-secret\n'
               '{"refresh_token": "synthetic-refresh-secret", "status": 503}\n'
               'X-Colab-Runtime-Proxy-Token: synthetic-header-secret\nCookie: synthetic-cookie-secret\n')
        sanitized = cli.redact_sensitive(raw)
        for secret in ['synthetic-proxy-secret', 'synthetic-access-secret', 'synthetic-auth-code',
                       'synthetic-bearer-secret', 'synthetic-refresh-secret', 'synthetic-header-secret', 'synthetic-cookie-secret']:
            self.assertNotIn(secret, sanitized)
        self.assertIn('HTTPError: 503 Service Unavailable', sanitized)
        self.assertIn('https://example.test/api?authuser=0&colab-runtime-proxy-token=[REDACTED]', sanitized)
        self.assertIn('"status": 503', sanitized)
        self.assertEqual(cli.redact_sensitive(sanitized), sanitized)

    def test_control_attempt_redacts_proxy_token_before_retaining_log_or_exception_output(self):
        program = self.root / "token-error-cli"
        message = ('[colab] Upload failed: 503 Server Error: Service Unavailable for url: https://example.test/api?authuser=0'
                   '&colab-runtime-proxy-token=synthetic-proxy-secret&path=fixture')
        program.write_text("#!" + sys.executable + "\nimport sys\nprint(" + repr(message) + ",file=sys.stderr,flush=True)\nraise SystemExit(1)\n")
        program.chmod(0o700)
        base = [str(program), "--auth=adc", "--config", str(self.root / "sessions.json")]
        log = self.root / "sanitized-attempt.log"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(subprocess.CalledProcessError) as raised:
            cli.checked([*base, "upload"], timeout=1, log_path=log)
        self.assertNotIn('synthetic-proxy-secret', log.read_text())
        self.assertNotIn(b'synthetic-proxy-secret', raised.exception.output)
        self.assertEqual(log.read_text(), cli.redact_sensitive(message) + '\n')
        self.assertIn('&path=fixture', log.read_text())
        self.assertTrue(cli.transient_readiness_error(raised.exception, log.read_text()))

    def prepare(self, *, binary=False):
        def create_test_bundle(path):
            manifest = overlay(path)
            return {"path": str(path), "sha256": remote.digest(path), "bytes": path.stat().st_size,
                    "files": len(manifest["files"]), "fork_commit": remote.FROZEN}
        source = self.root / "verifier-fixture"
        source.write_bytes(b"binary transport fixture, never executed as a verifier")
        args = argparse.Namespace(output=self.prepared, jobs=1, components=False, turbo_binary=source if binary else None)
        with patch.object(cli, "create", create_test_bundle), patch.object(cli, "TURBO_SHA256", remote.digest(source)), contextlib.redirect_stdout(io.StringIO()):
            metadata = cli.prepare(args)
        return metadata, source

    def finished_export(self, metadata, *, status="passed", integrity_errors=None):
        """Synthetic transport evidence, never a production coverage result."""
        metadata["session_created_by_driver"] = True
        cli.write(self.prepared / "job.json", metadata)
        payloads = {"logs/synthetic.log": b"synthetic transport evidence\n",
                    "Orca-Flashforge/build/synthetic/payload": b"z" * 8192}
        manifest = {"schema_version": 1, "fork_commit": remote.FROZEN,
                    "work_root": metadata["remote_work"], "source_root": metadata["remote_work"] + "/Orca-Flashforge",
                    "bundle_sha256": metadata["bundle"]["sha256"], "remote_job_status": status,
                    "integrity_errors": integrity_errors or [], "report_artifact_bindings": {},
                    "files": {name: {"bytes": len(value), "sha256": sha(value)} for name, value in payloads.items()}}
        archive = self.root / "synthetic-export.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as stream:
            for name, value in payloads.items():
                stream.writestr(name, value)
            stream.writestr("EVIDENCE_MANIFEST.json", json.dumps(manifest))
        job = {"fork_commit": remote.FROZEN, "work_root": metadata["remote_work"],
               "source_root": manifest["source_root"], "bundle_sha256": manifest["bundle_sha256"], "status": status,
               "evidence": {"path": metadata["remote_work"] + "/coverage-evidence.zip", "sha256": remote.digest(archive),
                            "bytes": archive.stat().st_size, "files": len(payloads)}}
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "download" in command:
                source, target = str(command[-2]), Path(command[-1])
                if source == metadata["remote_launch_record"]:
                    target.write_text(json.dumps({"status": "finished", "work": metadata["remote_work"],
                                                  "exit_code": 0 if status == "passed" else 7}))
                elif source == metadata["remote_work"] + "/job.json":
                    target.write_text(json.dumps(job))
                elif source == metadata["remote_driver_log"]:
                    target.write_text("synthetic bootstrap log\n")
                else:
                    shutil.copyfile(archive, target)
        return archive, job, calls, checked

    def test_transient_upload_readiness_uses_same_allocation_and_remaining_budget(self):
        metadata, _ = self.prepare()
        clock = SimpleNamespace(now=0.0)
        calls, timeouts = [], []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "upload" in command:
                timeouts.append(kwargs["timeout"])
                if len(timeouts) == 1:
                    Path(kwargs["log_path"]).write_text("HTTPError: 503 Service Unavailable\n")
                    clock.now += 4
                    raise subprocess.CalledProcessError(1, command)
                clock.now += 1
            elif "download" in command:
                Path(command[-1]).write_text(json.dumps({"work": metadata["remote_work"], "status": "finished", "exit_code": 0}))
        def sleep(seconds):
            clock.now += seconds
        with patch.object(cli, "checked", checked), patch.object(cli.time, "monotonic", lambda: clock.now), \
                patch.object(cli.time, "sleep", sleep), patch.object(cli, "CLI_READINESS_TIMEOUT_SECONDS", 25), \
                patch.object(cli, "CLI_READINESS_ATTEMPT_TIMEOUT_SECONDS", 20), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["start", "--output", str(self.prepared)]), 0)
        self.assertEqual(timeouts, [20, 11, 10])
        self.assertEqual(sum("new" in command for command in calls), 1)
        self.assertEqual(sum("exec" in command for command in calls), 1)
        self.assertFalse(any("stop" in command for command in calls))
        self.assertTrue(all(command[command.index("-s") + 1] == metadata["session"] for command in calls))
        saved = json.loads((self.prepared / "job.json").read_text())
        self.assertEqual(saved["readiness_status"], "ready")
        attempt = saved["readiness_attempts"][0]
        self.assertTrue(attempt["transient"])
        self.assertEqual(remote.digest(self.prepared / attempt["log"]), attempt["log_sha256"])
        self.assertIn("503 Service Unavailable", (self.prepared / attempt["log"]).read_text())

    def test_readiness_deadline_retains_runtime_and_resume_does_not_allocate_again(self):
        metadata, _ = self.prepare()
        clock = SimpleNamespace(now=0.0, failing=True)
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "upload" in command and clock.failing:
                clock.now += kwargs["timeout"]
                Path(kwargs["log_path"]).write_text("Connection timed out during readiness\n")
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])
            elif "download" in command:
                Path(command[-1]).write_text(json.dumps({"work": metadata["remote_work"], "status": "finished", "exit_code": 0}))
        def sleep(seconds):
            clock.now += seconds
        with patch.object(cli, "checked", checked), patch.object(cli.time, "monotonic", lambda: clock.now), \
                patch.object(cli.time, "sleep", sleep), patch.object(cli, "CLI_READINESS_TIMEOUT_SECONDS", 25), \
                patch.object(cli, "CLI_READINESS_ATTEMPT_TIMEOUT_SECONDS", 10), patch.object(cli, "CLI_READINESS_POLL_SECONDS", 5), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "readiness budget exhausted"):
                cli.main(["start", "--output", str(self.prepared)])
            self.assertEqual(clock.now, 25)
            self.assertFalse(any("exec" in command or "stop" in command for command in calls))
            saved = json.loads((self.prepared / "job.json").read_text())
            self.assertTrue(saved["session_created_by_driver"])
            self.assertTrue(all(item["timed_out"] for item in saved["readiness_attempts"]))
            clock.failing = False
            self.assertEqual(cli.main(["start", "--output", str(self.prepared)]), 0)
        self.assertEqual(sum("new" in command for command in calls), 1)
        self.assertEqual(sum("exec" in command for command in calls), 1)
        self.assertFalse(any("stop" in command for command in calls))

    def test_uncertain_allocation_cannot_be_repeated_blindly(self):
        self.prepare()
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            raise subprocess.CalledProcessError(1, command)
        with patch.object(cli, "checked", checked):
            with self.assertRaises(subprocess.CalledProcessError):
                cli.main(["start", "--output", str(self.prepared)])
            with self.assertRaisesRegex(RuntimeError, "allocation is uncertain"):
                cli.main(["start", "--output", str(self.prepared)])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][4], "new")

    def test_archive_only_verifies_all_payloads_without_extraction_then_stops(self):
        metadata, _ = self.prepare()
        archive, job, calls, checked = self.finished_export(metadata)
        with patch.object(cli, "checked", checked), patch.object(zipfile.ZipFile, "extractall", side_effect=AssertionError("must not extract")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["collect", "--archive-only", "--output", str(self.prepared)]), 0)
        saved = json.loads((self.prepared / "job.json").read_text())
        record = saved["collected_evidence"]
        self.assertTrue(record["complete_export"] and record["archive_verified"] and record["archive_only"])
        self.assertFalse(record["extracted"])
        self.assertEqual(remote.digest(self.prepared / record["archive"]["path"]), remote.digest(archive))
        self.assertFalse((self.prepared / record["directory"] / "evidence").exists())
        self.assertEqual(calls[-1][4], "stop")
        self.assertTrue(saved["session_stopped"])

    def test_archive_only_checks_inner_hashes_after_outer_zip_is_rehashed(self):
        metadata, _ = self.prepare()
        archive, job, calls, checked = self.finished_export(metadata)
        changed = self.root / "changed-export.zip"
        with zipfile.ZipFile(archive) as source, zipfile.ZipFile(changed, "w", zipfile.ZIP_DEFLATED) as target:
            for info in source.infolist():
                payload = source.read(info.filename)
                if info.filename.endswith("/payload"):
                    payload = b"x" * len(payload)
                target.writestr(info, payload)
        changed.replace(archive)
        job["evidence"].update(bytes=archive.stat().st_size, sha256=remote.digest(archive))
        with patch.object(cli, "checked", checked):
            with self.assertRaisesRegex(RuntimeError, "bytes changed"):
                cli.main(["collect", "--archive-only", "--output", str(self.prepared)])
        self.assertFalse(any("stop" in command for command in calls))

    def test_missing_export_and_export_error_preserve_runtime(self):
        for error in ["missing", "export_error"]:
            with self.subTest(error=error):
                self.prepared = self.root / ("prepared-" + error)
                metadata, _ = self.prepare()
                archive, job, calls, checked = self.finished_export(metadata, status="failed")
                if error == "missing":
                    del job["evidence"]
                else:
                    job["export_error"] = "OSError: disk full during evidence export"
                with patch.object(cli, "checked", checked):
                    with self.assertRaisesRegex(RuntimeError, "Missing or incomplete evidence export"):
                        cli.main(["collect", "--archive-only", "--output", str(self.prepared)])
                self.assertFalse(any("stop" in command for command in calls))
                saved = json.loads((self.prepared / "job.json").read_text())["collected_evidence"]
                self.assertFalse(saved["complete_export"])
                self.assertTrue((self.prepared / saved["directory"] / "driver.log").is_file())

    def test_incomplete_bound_artifacts_keep_verified_archive_and_runtime(self):
        metadata, _ = self.prepare()
        archive, job, calls, checked = self.finished_export(metadata, status="failed", integrity_errors=[{"error": "Missing bound artifact"}])
        with patch.object(cli, "checked", checked):
            with self.assertRaisesRegex(RuntimeError, "Incomplete exported artifacts"):
                cli.main(["collect", "--archive-only", "--output", str(self.prepared)])
        saved = json.loads((self.prepared / "job.json").read_text())["collected_evidence"]
        self.assertTrue(saved["archive_verified"])
        self.assertFalse(saved["complete_export"])
        self.assertTrue((self.prepared / saved["archive"]["path"]).is_file())
        self.assertFalse(any("stop" in command for command in calls))

    def test_download_space_check_retains_runtime_before_large_transfer(self):
        metadata, _ = self.prepare()
        archive, job, calls, checked = self.finished_export(metadata)
        free = SimpleNamespace(free=archive.stat().st_size + cli.DISK_RESERVE_BYTES - 1)
        with patch.object(cli, "checked", checked), patch.object(cli.shutil, "disk_usage", return_value=free):
            with self.assertRaisesRegex(RuntimeError, "Evidence download needs"):
                cli.main(["collect", "--archive-only", "--output", str(self.prepared)])
        self.assertFalse(any("stop" in command or command[-2] == job["evidence"]["path"] for command in calls))

    def test_extraction_space_check_keeps_verified_archive_and_runtime(self):
        metadata, _ = self.prepare()
        archive, job, calls, checked = self.finished_export(metadata)
        free = [SimpleNamespace(free=archive.stat().st_size + cli.DISK_RESERVE_BYTES), SimpleNamespace(free=cli.DISK_RESERVE_BYTES)]
        with patch.object(cli, "checked", checked), patch.object(cli.shutil, "disk_usage", side_effect=free), \
                patch.object(zipfile.ZipFile, "extractall", side_effect=AssertionError("space check must precede extraction")):
            with self.assertRaisesRegex(RuntimeError, "Evidence extraction needs"):
                cli.main(["collect", "--output", str(self.prepared)])
        saved = json.loads((self.prepared / "job.json").read_text())["collected_evidence"]
        self.assertTrue(saved["archive_verified"])
        self.assertFalse(saved["complete_export"])
        self.assertTrue((self.prepared / saved["archive"]["path"]).is_file())
        self.assertFalse(any("stop" in command for command in calls))

    def test_extraction_io_failure_does_not_stop_runtime(self):
        metadata, _ = self.prepare()
        archive, job, calls, checked = self.finished_export(metadata)
        with patch.object(cli, "checked", checked), patch.object(zipfile.ZipFile, "extractall", side_effect=OSError("injected write failure")):
            with self.assertRaisesRegex(OSError, "injected write failure"):
                cli.main(["collect", "--output", str(self.prepared)])
        self.assertFalse(any("stop" in command for command in calls))
        saved = json.loads((self.prepared / "job.json").read_text())["collected_evidence"]
        self.assertTrue(saved["archive_verified"])
        self.assertFalse(saved["complete_export"])

    def test_complete_failed_build_export_stops_only_after_verified_collection(self):
        metadata, _ = self.prepare()
        archive, job, calls, checked = self.finished_export(metadata, status="failed")
        with patch.object(cli, "checked", checked), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["collect", "--archive-only", "--output", str(self.prepared)]), 1)
        saved = json.loads((self.prepared / "job.json").read_text())
        self.assertTrue(saved["collected_evidence"]["complete_export"])
        self.assertEqual(saved["collected_evidence"]["status"], "failed")
        self.assertEqual(calls[-1][4], "stop")
        self.assertTrue(saved["session_stopped"])

    def test_prepared_folder_moves_with_binary_sources_and_session_state(self):
        metadata, binary = self.prepare(binary=True)
        moved = self.root / "moved"
        shutil.move(self.prepared, moved)
        expected_binary = remote.digest(binary)
        binary.unlink()
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "download" in command:
                Path(command[-1]).write_text(json.dumps({"work": metadata["remote_work"], "status": "finished", "exit_code": 0}))
        with patch.object(cli, "TURBO_SHA256", expected_binary), patch.object(cli, "checked", checked):
            self.assertEqual(cli.main(["start", "--output", str(moved), "--colab", "mock-colab"]), 0)
        self.assertTrue(all(command[command.index("--config") + 1] == str(moved / "cli-state/sessions.json") for command in calls))
        uploads = [command for command in calls if "upload" in command]
        self.assertTrue(any(str(moved / "turbo-lean") in command for command in uploads))
        self.assertTrue((moved / "cli.py").is_file() and (moved / "bundle.py").is_file() and (moved / "remote.py").is_file())
        execution = next(command for command in calls if "exec" in command)
        self.assertEqual(execution[execution.index("--timeout") + 1], "0")
        self.assertFalse(any("stop" in command for command in calls))
        saved = json.loads((moved / "job.json").read_text())
        self.assertEqual(saved["foreground_cli_exit_code"], 0)
        self.assertEqual(saved["bootstrap_exit_code"], 0)
        self.assertEqual(remote.digest(moved / saved["foreground_launch_record"]["path"]),
                         saved["foreground_launch_record"]["sha256"])

    def test_zero_cli_exit_does_not_hide_remote_bootstrap_failure(self):
        metadata, _ = self.prepare()
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "download" in command:
                Path(command[-1]).write_text(json.dumps({"work": metadata["remote_work"], "status": "finished", "exit_code": 7}))
        with patch.object(cli, "checked", checked), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Remote bootstrap failed"):
                cli.main(["start", "--output", str(self.prepared)])
        saved = json.loads((self.prepared / "job.json").read_text())
        self.assertEqual(saved["foreground_cli_exit_code"], 0)
        self.assertEqual(saved["bootstrap_exit_code"], 7)
        self.assertFalse(any("stop" in command for command in calls))

    def test_zero_cli_exit_without_launch_record_is_not_completion(self):
        self.prepare()
        calls = []
        with patch.object(cli, "checked", lambda command, **kwargs: calls.append(list(map(str, command)))), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "launch record unavailable"):
                cli.main(["start", "--output", str(self.prepared)])
        saved = json.loads((self.prepared / "job.json").read_text())
        self.assertEqual(saved["foreground_cli_exit_code"], 0)
        self.assertNotIn("bootstrap_exit_code", saved)
        self.assertFalse(any("stop" in command for command in calls))

    def test_zero_cli_exit_with_unfinished_or_wrong_launch_record_rejected(self):
        for change, message in [({"status": "running", "exit_code": None}, "still running"),
                                ({"work": "/content/another-job"}, "another job"),
                                ({"exit_code": False}, "bootstrap failed"),
                                ({"exit_code": "0"}, "bootstrap failed"),
                                ({"error": "interrupted"}, "bootstrap failed")]:
            with self.subTest(change=change):
                self.prepared = self.root / ("prepared-" + str(len(list(self.root.iterdir()))))
                metadata, _ = self.prepare()
                calls = []
                def checked(command, **kwargs):
                    calls.append(list(map(str, command)))
                    if "download" in command:
                        value = {"work": metadata["remote_work"], "status": "finished", "exit_code": 0}
                        value.update(change)
                        Path(command[-1]).write_text(json.dumps(value))
                with patch.object(cli, "checked", checked), contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaisesRegex(RuntimeError, message):
                        cli.main(["start", "--output", str(self.prepared)])
                self.assertFalse(any("stop" in command for command in calls))

    def test_copied_launchers_import_from_shallow_directory(self):
        with tempfile.TemporaryDirectory(prefix="orca-colab-shallow-", dir="/tmp") as directory:
            output = Path(directory)
            for name in ["cli.py", "bundle.py", "remote.py"]:
                shutil.copy2(Path(cli.__file__).parent / name, output / name)
            run = subprocess.run([sys.executable, output / "cli.py", "--help"],
                                 capture_output=True, text=True, timeout=5)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("prepare", run.stdout)
            self.assertIn("collect", run.stdout)

    def test_started_failure_does_not_stop_before_evidence_collection(self):
        self.prepare()
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "exec" in command:
                raise subprocess.CalledProcessError(9, command)
        with patch.object(cli, "checked", checked), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(subprocess.CalledProcessError):
                cli.main(["start", "--output", str(self.prepared)])
        self.assertFalse(any("stop" in command for command in calls))
        saved = json.loads((self.prepared / "job.json").read_text())
        self.assertTrue(saved["launch_attempted"])
        self.assertEqual(saved["foreground_cli_exit_code"], 9)

    def test_nontransient_upload_failure_retains_owned_session_without_retry(self):
        metadata, _ = self.prepare()
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "upload" in command:
                Path(kwargs["log_path"]).write_text("HTTPError: 403 Forbidden\n")
                raise subprocess.CalledProcessError(4, command)
        with patch.object(cli, "checked", checked), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(subprocess.CalledProcessError):
                cli.main(["start", "--output", str(self.prepared)])
        self.assertFalse(any("stop" in command for command in calls))
        self.assertEqual(sum("upload" in command for command in calls), 1)
        saved = json.loads((self.prepared / "job.json").read_text())
        self.assertTrue(saved["session_created_by_driver"])
        self.assertFalse(saved.get("session_stopped", False))
        self.assertFalse(saved["readiness_attempts"][0]["transient"])
        self.assertEqual((self.prepared / saved["readiness_attempts"][0]["log"]).read_text(), "HTTPError: 403 Forbidden\n")

    def test_status_never_queues_a_second_kernel_execution(self):
        metadata, _ = self.prepare()
        metadata["session_created_by_driver"] = True
        cli.write(self.prepared / "job.json", metadata)
        calls = []
        with patch.object(cli, "checked", lambda command, **kwargs: calls.append(list(map(str, command)))):
            cli.main(["status", "--output", str(self.prepared)])
        self.assertTrue(any("status" in command for command in calls))
        self.assertFalse(any("exec" in command for command in calls))

    def test_early_bootstrap_failure_retains_logs_and_runtime_without_complete_export(self):
        metadata, _ = self.prepare()
        metadata["session_created_by_driver"] = True
        cli.write(self.prepared / "job.json", metadata)
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "download" in command:
                source, target = str(command[-2]), Path(command[-1])
                if source == metadata["remote_launch_record"]:
                    target.write_text(json.dumps({"status": "finished", "work": metadata["remote_work"], "exit_code": 7}))
                elif source == metadata["remote_driver_log"]:
                    target.write_text("actual bootstrap process failed before job.json\n")
                else:
                    raise subprocess.CalledProcessError(1, command)
        with patch.object(cli, "checked", checked), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Remote result unavailable"):
                cli.main(["collect", "--output", str(self.prepared)])
        self.assertFalse(any("stop" in command for command in calls))
        saved = json.loads((self.prepared / "job.json").read_text())
        self.assertFalse(saved.get("session_stopped", False))
        self.assertFalse(saved["collected_evidence"]["complete_export"])
        self.assertEqual(saved["collected_evidence"]["bootstrap_exit_code"], 7)
        folder = self.prepared / saved["collected_evidence"]["directory"]
        self.assertTrue((folder / "driver.log").is_file() and (folder / "launch.json").is_file())

    def test_running_foreground_job_cannot_be_collected_or_stopped_implicitly(self):
        metadata, _ = self.prepare()
        metadata["session_created_by_driver"] = True
        cli.write(self.prepared / "job.json", metadata)
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "download" in command:
                source, target = str(command[-2]), Path(command[-1])
                if source == metadata["remote_launch_record"]:
                    target.write_text(json.dumps({"status": "running", "work": metadata["remote_work"], "exit_code": None}))
                elif source == metadata["remote_driver_log"]:
                    target.write_text("building\n")
                else:
                    raise subprocess.CalledProcessError(1, command)
        with patch.object(cli, "checked", checked):
            with self.assertRaisesRegex(RuntimeError, "still running"):
                cli.main(["collect", "--output", str(self.prepared)])
        self.assertFalse(any("stop" in command for command in calls))

    def test_corrupt_export_keeps_runtime_after_download_for_inspection(self):
        metadata, _ = self.prepare()
        metadata["session_created_by_driver"] = True
        cli.write(self.prepared / "job.json", metadata)
        job = {"fork_commit": remote.FROZEN, "work_root": metadata["remote_work"],
               "source_root": metadata["remote_work"] + "/Orca-Flashforge", "bundle_sha256": metadata["bundle"]["sha256"],
               "status": "failed", "evidence": {"path": metadata["remote_work"] + "/coverage-evidence.zip", "sha256": "0" * 64,
                                                  "bytes": len(b"truncated archive"), "files": 1}}
        calls = []
        def checked(command, **kwargs):
            calls.append(list(map(str, command)))
            if "download" in command:
                source, target = str(command[-2]), Path(command[-1])
                if source == metadata["remote_launch_record"]:
                    target.write_text(json.dumps({"status": "finished", "work": metadata["remote_work"], "exit_code": 1}))
                elif source == metadata["remote_work"] + "/job.json":
                    target.write_text(json.dumps(job))
                elif source == metadata["remote_driver_log"]:
                    target.write_text("failed build\n")
                else:
                    target.write_bytes(b"truncated archive")
        with patch.object(cli, "checked", checked):
            with self.assertRaisesRegex(RuntimeError, "archive digest differs"):
                cli.main(["collect", "--output", str(self.prepared)])
        self.assertFalse(any("stop" in command for command in calls))

    def test_changed_launcher_and_unowned_stop_rejected(self):
        metadata, _ = self.prepare()
        (self.prepared / "start.py").write_text("raise SystemExit(0)\n")
        with patch.object(cli, "checked") as checked:
            with self.assertRaisesRegex(RuntimeError, "launcher changed"):
                cli.main(["start", "--output", str(self.prepared)])
            with self.assertRaisesRegex(RuntimeError, "not created"):
                cli.main(["stop", "--output", str(self.prepared)])
            checked.assert_not_called()


class IncompleteComponentExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.work = Path(self.temp.name) / "work"
        (self.work / "logs").mkdir(parents=True)
        self.repository = self.work / "Orca-Flashforge"
        self.build = self.repository / "build/colab-ffutils_alloc"
        self.build.mkdir(parents=True)
        self.state = {"status": "failed", "bundle_sha256": "0" * 64,
                      "source_root": str(self.repository), "work_root": str(self.work)}

    def tearDown(self):
        self.temp.cleanup()

    def test_interrupted_run_exports_extensionless_binary_trace_dependencies_and_pixels(self):
        values = {"native-test": b"binary", "objects/original.d": b"dependencies",
                  "allocator-events.jsonl": b'{"event":"allocation"}\n',
                  "captures/pixel.png": b"retained capture", "original.gcno": b"notes",
                  "original.gcda": b"counters"}
        for name, value in values.items():
            destination = self.build / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(value)
        unrelated = self.work.parent / "unrelated-runtime-file"
        unrelated.write_bytes(b"outside the selected job")
        self.state["status"] = "passed"  # Even a zero exit cannot replace the absent runner report.
        remote.retain_incomplete_component_artifacts(self.work, self.repository, "ffutils_alloc", self.state)
        self.assertEqual(self.state["status"], "failed")
        report = json.loads((self.build / "incomplete-artifacts.json").read_text())
        self.assertIs(report["coverage_credit"], False)
        self.assertEqual(report["artifact_sha256"], {str(self.build / name): sha(value) for name, value in values.items()})
        exported = remote.export_evidence(self.work, self.repository, self.state)
        manifest = cli.validate_export(Path(exported["path"]), exported["sha256"], expected_job=self.state)
        self.assertEqual(manifest["remote_job_status"], "failed")
        self.assertEqual(manifest["integrity_errors"], [])
        self.assertEqual(set(manifest["report_artifact_bindings"]),
                         {"Orca-Flashforge/build/colab-ffutils_alloc/" + name for name in values})
        with zipfile.ZipFile(exported["path"]) as archive:
            for name, value in values.items():
                self.assertEqual(archive.read("Orca-Flashforge/build/colab-ffutils_alloc/" + name), value)
            self.assertNotIn(unrelated.name, archive.namelist())

    def test_changed_incomplete_artifact_is_an_export_integrity_failure(self):
        binary = self.build / "native-test"
        binary.write_bytes(b"original")
        remote.retain_incomplete_component_artifacts(self.work, self.repository, "ffutils_alloc", self.state)
        binary.write_bytes(b"changed")
        exported = remote.export_evidence(self.work, self.repository, self.state)
        manifest = cli.validate_export(Path(exported["path"]), exported["sha256"], expected_job=self.state)
        self.assertEqual(manifest["remote_job_status"], "failed")
        self.assertEqual(len(manifest["integrity_errors"]), 1)
        self.assertIn("Changed bound artifact", manifest["integrity_errors"][0]["error"])

    def test_symlinked_build_ancestor_or_artifact_is_rejected(self):
        external = self.work.parent / "external"
        external.mkdir()
        for name in ("borrowed", "results.json"):
            with self.subTest(name=name):
                link = self.build / name
                link.symlink_to(external, target_is_directory=True)
                with self.assertRaisesRegex(RuntimeError, "symlink"):
                    remote.retain_incomplete_component_artifacts(self.work, self.repository, "ffutils_alloc", self.state)
                self.assertFalse((self.build / "incomplete-artifacts.json").exists())
                link.unlink()
        self.build.rmdir()
        self.build.symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            remote.retain_incomplete_component_artifacts(self.work, self.repository, "ffutils_alloc", self.state)

    def test_existing_runner_report_is_preserved_without_a_failure_inventory(self):
        payload = b'{"status":"failed","diagnostic":"retained by runner"}\n'
        (self.build / "results.json").write_bytes(payload)
        before = dict(self.state)
        remote.retain_incomplete_component_artifacts(self.work, self.repository, "ffutils_alloc", self.state)
        self.assertEqual(self.state, before)
        self.assertEqual((self.build / "results.json").read_bytes(), payload)
        self.assertFalse((self.build / "incomplete-artifacts.json").exists())

    def test_missing_build_cannot_pass_and_other_component_names_cannot_expand_scope(self):
        self.build.rmdir()
        remote.retain_incomplete_component_artifacts(self.work, self.repository, "ffutils_alloc", self.state)
        self.state["status"] = "passed"
        with self.assertRaisesRegex(RuntimeError, "no build directory"):
            remote.retain_incomplete_component_artifacts(self.work, self.repository, "ffutils_alloc", self.state)
        with self.assertRaisesRegex(RuntimeError, "Unsupported isolated component"):
            remote.retain_incomplete_component_artifacts(self.work, self.repository, "../outside", self.state)
        with self.assertRaisesRegex(RuntimeError, "repository root"):
            remote.retain_incomplete_component_artifacts(self.work, self.work.parent, "ffutils_alloc", self.state)

    def test_executed_worker_and_validated_upload_survive_export_exactly(self):
        uploaded = self.work.parent / "upload.zip"
        overlay(uploaded)
        self.state.update(runner_sha256=remote.digest(Path(remote.__file__)), bundle_sha256=remote.digest(uploaded))
        remote.retain_worker_inputs(self.work, uploaded, self.state)
        exported = remote.export_evidence(self.work, self.repository, self.state)
        with zipfile.ZipFile(exported["path"]) as archive:
            self.assertEqual(archive.read("logs/remote-bootstrap.py"), Path(remote.__file__).read_bytes())
            self.assertEqual(archive.read("logs/input-bundle.zip"), uploaded.read_bytes())
        with self.assertRaises(FileExistsError):
            remote.retain_worker_inputs(self.work, uploaded, self.state)

    def test_changed_retained_upload_fails_export_against_the_validated_input_digest(self):
        uploaded = self.work.parent / "upload.zip"
        overlay(uploaded)
        self.state.update(status="passed", runner_sha256=remote.digest(Path(remote.__file__)),
                          bundle_sha256=remote.digest(uploaded))
        remote.retain_worker_inputs(self.work, uploaded, self.state)
        (self.work / "logs/input-bundle.zip").write_bytes(b"changed after validation")
        exported = remote.export_evidence(self.work, self.repository, self.state)
        manifest = cli.validate_export(Path(exported["path"]), exported["sha256"], expected_job=self.state)
        self.assertEqual(manifest["remote_job_status"], "failed")
        self.assertEqual(len(manifest["integrity_errors"]), 1)
        self.assertEqual(manifest["integrity_errors"][0]["report"], "job.json")
        self.assertIn("Changed bound artifact", manifest["integrity_errors"][0]["error"])
        self.assertEqual(manifest["report_artifact_bindings"]["logs/remote-bootstrap.py"], self.state["runner_sha256"])


class IsolatedComponentTests(unittest.TestCase):
    def test_isolated_runner_keeps_required_native_controls(self):
        calls = []
        def step(name, command, **kwargs):
            calls.append((name, list(map(str, command)), kwargs))
        with patch.object(remote.shutil, "which", side_effect=lambda name: "/usr/bin/" + name):
            remote.run_isolated_component("device_data", Path("/frozen/repo"), Path("/venv/python"), step)
        self.assertEqual([name for name, _, _ in calls],
                         ["compiler-identity", "gcov-identity", "dependency-versions", "component-device_data"])
        self.assertEqual(calls[-1][1], ["/venv/python", "/frozen/repo/tests/flashforge/device_data/run.py",
                         "--build-dir", "/frozen/repo/build/colab-device_data", "--cxx", "/usr/bin/g++", "--gcov", "/usr/bin/gcov"])
        self.assertEqual(calls[-1][2]["cwd"], Path("/frozen/repo"))
        self.assertNotIn("--skip-mutations", calls[-1][1])

    def test_gui_suite_is_run_inside_the_display_wrapper(self):
        for component in ("login_controls", "toggle_controls", "button_controls", "choice_controls", "progress_controls", "ffutils", "scroll_controls", "static_box", "device_filter"):
            with self.subTest(component=component):
                calls = []
                def step(name, command, **kwargs):
                    calls.append((name, list(map(str, command)), kwargs))
                with patch.object(remote.shutil, "which", side_effect=lambda name: "/usr/bin/" + name):
                    remote.run_isolated_component(component, Path("/frozen/repo"), Path("/venv/python"), step)
                self.assertEqual([name for name, _, _ in calls],
                                 ["compiler-identity", "gcov-identity", "dependency-versions", "component-" + component])
                self.assertEqual(calls[-1][1], ["/usr/bin/xvfb-run", "-a",
                                 "--server-args=-screen 0 1280x1024x24 -nolisten tcp",
                                 "/venv/python", "/frozen/repo/tests/flashforge/" + component + "/run.py",
                                 "--build-dir", "/frozen/repo/build/colab-" + component,
                                 "--cxx", "/usr/bin/g++", "--gcov", "/usr/bin/gcov"] +
                                 (["--job-work-root", "/frozen"] if component in ("ffutils", "static_box", "device_filter") else []))
                self.assertEqual(calls[-1][2]["cwd"], Path("/frozen/repo"))
                self.assertNotIn("--skip-mutations", calls[-1][1])

    def test_allocator_suite_needs_no_display_but_keeps_its_work_root_and_controls(self):
        calls = []
        def step(name, command, **kwargs):
            calls.append((name, list(map(str, command)), kwargs))
        def which(name):
            self.assertNotIn(name, {"xvfb-run", "Xvfb", "xauth"})
            return "/usr/bin/" + name
        with patch.object(remote.shutil, "which", side_effect=which):
            remote.run_isolated_component("ffutils_alloc", Path("/frozen/repo"), Path("/venv/python"), step)
        self.assertEqual([name for name, _, _ in calls],
                         ["compiler-identity", "gcov-identity", "dependency-versions", "component-ffutils_alloc"])
        self.assertEqual(calls[-1][1], ["/venv/python", "/frozen/repo/tests/flashforge/ffutils_alloc/run.py",
                         "--build-dir", "/frozen/repo/build/colab-ffutils_alloc", "--cxx", "/usr/bin/g++",
                         "--gcov", "/usr/bin/gcov", "--job-work-root", "/frozen"])
        self.assertEqual(calls[-1][2]["cwd"], Path("/frozen/repo"))
        self.assertNotIn("--skip-mutations", calls[-1][1])

    def test_missing_display_dependency_prevents_any_gui_execution(self):
        for component in ("login_controls", "toggle_controls", "button_controls", "choice_controls", "progress_controls", "ffutils", "scroll_controls", "static_box", "device_filter"):
            for missing in ("xvfb-run", "Xvfb", "xauth"):
                with self.subTest(component=component, missing=missing), patch.object(
                        remote.shutil, "which", side_effect=lambda name: None if name == missing else "/usr/bin/" + name):
                    with self.assertRaisesRegex(RuntimeError, "xvfb-run, Xvfb and xauth"):
                        remote.run_isolated_component(component, Path("/repo"), Path("/python"),
                                                      lambda *a, **k: self.fail("Unexpected execution"))

    def test_gui_failure_is_not_swallowed(self):
        for component in ("login_controls", "toggle_controls", "button_controls", "choice_controls", "progress_controls", "ffutils", "scroll_controls", "static_box", "device_filter"):
            with self.subTest(component=component):
                def step(name, command, **kwargs):
                    if name == "component-" + component:
                        raise RuntimeError("GTK event assertion failed")
                with patch.object(remote.shutil, "which", side_effect=lambda name: "/usr/bin/" + name):
                    with self.assertRaisesRegex(RuntimeError, "GTK event assertion"):
                        remote.run_isolated_component(component, Path("/repo"), Path("/python"), step)

    def test_remote_profiles_select_their_own_installed_dependencies(self):
        class CapturedDependencies(Exception):
            pass
        expected = {
            "device_data": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                            "libboost-thread-dev", "libboost-chrono-dev", "libwxgtk3.2-dev"},
            "login_controls": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                               "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "xvfb", "xauth"},
            "toggle_controls": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                                "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "xvfb", "xauth"},
            "button_controls": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                                "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "libcairo2-dev", "xvfb", "xauth"},
            "scroll_controls": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                                "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "libcairo2-dev",
                                "xvfb", "xauth", "fonts-dejavu-core"},
            "choice_controls": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                                "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "xvfb", "xauth"},
            "progress_controls": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                                "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "xvfb", "xauth"},
            "ffutils": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                        "libwxgtk3.2-dev", "libgtk-3-dev", "libcurl4-openssl-dev", "libssl-dev",
                        "libboost-all-dev", "libeigen3-dev", "libtbb-dev", "libcereal-dev",
                        "xvfb", "xauth", "fonts-dejavu-core"},
            "ffutils_alloc": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                              "libwxgtk3.2-dev", "libgtk-3-dev", "libcurl4-openssl-dev", "libssl-dev",
                              "libboost-all-dev", "libeigen3-dev", "libtbb-dev", "libcereal-dev",
                              "xvfb", "xauth", "fonts-dejavu-core"},
            "static_box": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv", "python3",
                           "libwxgtk3.2-dev", "libgtk-3-dev", "libcairo2-dev", "libboost-dev",
                           "libboost-log-dev", "libboost-thread-dev", "libeigen3-dev", "libtbb-dev",
                           "libcereal-dev", "libssl-dev", "xvfb", "xauth"},
            "device_filter": {"build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                              "libwxgtk3.2-dev", "libgtk-3-dev", "libcairo2-dev",
                              "libcurl4-openssl-dev", "libssl-dev", "libboost-all-dev",
                              "libeigen3-dev", "libtbb-dev", "libcereal-dev",
                              "xvfb", "xauth", "fonts-dejavu-core"},
        }
        for component, packages in expected.items():
            with self.subTest(component=component), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                archive = root / "input.zip"
                overlay(archive)
                work = root / "work"
                arguments = ["remote.py", "--bundle", str(archive), "--bundle-sha256", remote.digest(archive),
                             "--work", str(work), "--component-only", component]
                captured = []
                def step(state, work, name, command, **kwargs):
                    captured.append((name, command))
                    if name == "apt-dependencies":
                        raise CapturedDependencies()
                # Only the package command is observed; no package manager or network process runs.
                with patch.object(sys, "argv", arguments), patch.object(remote.os, "geteuid", return_value=0), \
                        patch.object(remote.shutil, "disk_usage", return_value=(32 * 1024**3, 0, 32 * 1024**3)), \
                        patch.object(remote.signal, "signal"), \
                        patch.object(remote, "execute_step", side_effect=step), \
                        patch.object(remote, "export_evidence", return_value={}), \
                        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(remote.main(), 1)
                self.assertEqual([name for name, command in captured], ["apt-update", "apt-dependencies"])
                command = captured[-1][1]
                self.assertEqual(command[:4], ["apt-get", "install", "-y", "--no-install-recommends"])
                self.assertEqual(set(command[4:]), packages)
                self.assertEqual(len(command[4:]), len(packages))
                self.assertEqual(json.loads((work / "job.json").read_text())["error"], "CapturedDependencies: ")

    def test_unknown_component_is_rejected_before_toolchain_or_execution(self):
        for name in ("../core", "core", "device_data --skip-mutations", "toggle_controls --skip-mutations", "button_controls --skip-mutations", "choice_controls --skip-mutations", "progress_controls --skip-mutations", "ffutils --skip-mutations", "scroll_controls --skip-mutations", "device_filter --skip-mutations"):
            with self.subTest(name=name), patch.object(remote.shutil, "which") as which:
                with self.assertRaisesRegex(RuntimeError, "Unsupported isolated"):
                    remote.run_isolated_component(name, Path("/repo"), Path("/python"), lambda *a, **k: self.fail("Unexpected execution"))
                which.assert_not_called()

    def test_missing_toolchain_cannot_start_component(self):
        with patch.object(remote.shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "GCC and gcov"):
                remote.run_isolated_component("device_data", Path("/repo"), Path("/python"), lambda *a, **k: self.fail("Unexpected execution"))

    def test_component_assertion_failure_is_not_swallowed(self):
        def step(name, command, **kwargs):
            if name == "component-device_data":
                raise RuntimeError("Native mutation did not fail the expected assertion")
        with patch.object(remote.shutil, "which", side_effect=lambda name: "/usr/bin/" + name):
            with self.assertRaisesRegex(RuntimeError, "Native mutation"):
                remote.run_isolated_component("device_data", Path("/repo"), Path("/python"), step)

    def test_foreground_launcher_retains_exact_component_arguments(self):
        for component in ("device_data", "login_controls", "toggle_controls", "button_controls", "choice_controls", "progress_controls", "ffutils", "scroll_controls", "device_filter"):
            with self.subTest(component=component), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                bootstrap = work / "bootstrap.py"
                bootstrap.write_text("import json,sys\nprint(json.dumps(sys.argv),flush=True)\n")
                metadata = {"remote_bootstrap": str(bootstrap), "remote_bundle": str(work / "input.zip"),
                            "bundle": {"sha256": "0" * 64}, "remote_work": str(work / "job"), "jobs": 1,
                            "components": False, "component_only": component,
                            "remote_launch_record": str(work / "launch.json"), "remote_driver_log": str(work / "driver.log")}
                script = work / "start.py"
                script.write_text(cli.launcher(metadata))
                completed = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=5)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                arguments = json.loads((work / "driver.log").read_text())
                self.assertEqual(arguments[-2:], ["--component-only", component])
                self.assertNotIn("--components", arguments)
                self.assertNotIn("--turbo-binary", arguments)
                self.assertEqual(json.loads((work / "launch.json").read_text())["exit_code"], 0)
                for mixed in ({"components": True}, {"turbo_binary": "turbo-lean"}, {"component_only": "../core"}):
                    with self.subTest(mixed=mixed), self.assertRaises(RuntimeError):
                        cli.launcher(dict(metadata, **mixed))

    def test_remote_mixed_profiles_fail_before_creating_work(self):
        for component in ("device_data", "login_controls", "toggle_controls", "button_controls", "choice_controls", "progress_controls", "ffutils", "scroll_controls", "device_filter"):
            with self.subTest(component=component), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp) / "uncreated"
                common = ["remote.py", "--bundle", str(Path(tmp) / "input.zip"), "--bundle-sha256", "0" * 64,
                          "--work", str(work), "--component-only", component]
                for extra in (["--components"], ["--turbo-binary", str(Path(tmp) / "turbo")]):
                    with self.subTest(extra=extra), patch.object(sys, "argv", common + extra):
                        with self.assertRaisesRegex(RuntimeError, "cannot also request"):
                            remote.main()
                        self.assertFalse(work.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
