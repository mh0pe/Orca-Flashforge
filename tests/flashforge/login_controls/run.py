#!/usr/bin/env python3
"""Run complete original login-control TUs on real wx/GTK under a supplied Xvfb display."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
from support import ROOT, HERE, SOURCE, PIN, UNITS, TARGETS, configuration, digest, helpers, collect_coverage

CASES = [
    "constructors_ignore_supplied_text_style_validator_name_and_request_exact_real_icons",
    "native_frame_and_bound_paint_handlers_position_real_child_panels",
    "username_hint_modes_and_unicode_username_code_roundtrips_and_clear",
    "radius_setters_request_real_redraw_and_resize_repositions_children",
    "real_eye_release_handler_reveals_and_copies_masked_unicode_value",
    "plain_eye_layout_repair_and_reverse_unicode_synchronization",
    "show_encrypt_clears_masked_value_retains_hidden_plain_then_next_reveal_clears_it",
    "clear_txt_clears_both_actual_controls_in_each_mode_without_reloading_icons",
    "real_parent_destruction_releases_controls_native_children_and_queued_paints",
]

# Copies contain the whole original translation unit and exactly one unique
# textual edit. Baseline compilation always uses the original source path.
VARIANTS = [
    {"name": "restore_username_constructor_value", "source": "UserNameCtrl.cpp", "classification": "policy_restoration",
     "before": "m_text_ctrl = new wxTextCtrl(m_panel_page, wxID_ANY, wxEmptyString,", "after": "m_text_ctrl = new wxTextCtrl(m_panel_page, wxID_ANY, value,",
     "expected_assertion": "username.GetValue().empty()", "completed_cases": 0},
    {"name": "username_email_hint_changed", "source": "UserNameCtrl.cpp", "classification": "injected_fault",
     "before": 'm_text_ctrl->SetHint(_L("Email"));', "after": 'm_text_ctrl->SetHint(_L("Phone Number"));',
     "expected_assertion": 'username_parts.text->GetHint()==wxGetTranslation("Email")', "completed_cases": 2},
    {"name": "verify_icon_resource_changed", "source": "VerifyCodeCtrl.cpp", "classification": "injected_fault",
     "before": 'create_scaled_bitmap("login-verify", this, 18)', "after": 'create_scaled_bitmap("login-usr", this, 18)',
     "expected_assertion": 'icon_calls[4].name=="login-verify" && icon_calls[4].window==&verify && icon_calls[4].pixels==18', "completed_cases": 0},
    {"name": "verify_paint_skips_render", "source": "VerifyCodeCtrl.cpp", "classification": "injected_fault",
     "before": "    render(dc);", "after": "    (void)dc;",
     "expected_assertion": "verify_parts.page->GetPosition()==wxPoint(10,(verify.GetSize().y-18)/2)", "completed_cases": 1},
    {"name": "password_reveal_drops_text", "source": "PasswordCtrl.cpp", "classification": "injected_fault",
     "before": "m_plain_text_ctrl->SetValue(password);", "after": "m_plain_text_ctrl->SetValue(wxEmptyString);",
     "expected_assertion": "password_parts.plain->GetValue()==masked_value && password.GetValue()==masked_value", "completed_cases": 4},
    {"name": "password_remask_drops_text", "source": "PasswordCtrl.cpp", "classification": "injected_fault",
     "before": "m_text_ctrl->SetValue(plain_text);", "after": "m_text_ctrl->SetValue(wxEmptyString);",
     "expected_assertion": "password_parts.text->GetValue()==plain_value && password.GetValue()==plain_value", "completed_cases": 5},
    {"name": "password_plain_getter_uses_stale_masked_value", "source": "PasswordCtrl.cpp", "classification": "injected_fault",
     "before": "return m_plain_text_ctrl->GetValue();", "after": "return m_text_ctrl->GetValue();",
     "expected_assertion": "password.GetValue()==plain_value", "completed_cases": 5},
    {"name": "show_encrypt_preserves_masked_text", "source": "PasswordCtrl.cpp", "classification": "policy_change",
     "before": "    m_plain_text_ctrl->Hide();\n    m_text_ctrl->SetValue(wxEmptyString);\n    m_text_ctrl->Show();",
     "after": "    m_plain_text_ctrl->Hide();\n    (void)m_text_ctrl;\n    m_text_ctrl->Show();",
     "expected_assertion": "password.GetValue().empty()", "completed_cases": 6},
    {"name": "clear_txt_leaves_plain_text", "source": "PasswordCtrl.cpp", "classification": "injected_fault",
     "before": "    m_plain_text_ctrl->Clear();", "after": "    (void)m_plain_text_ctrl;",
     "expected_assertion": "password_parts.text->GetValue().empty() && password_parts.plain->GetValue().empty()", "completed_cases": 7},
    {"name": "reveal_uses_wrong_eye_bitmap", "source": "PasswordCtrl.cpp", "classification": "injected_fault",
     "before": "m_eye_show_icon->SetBitmap(m_eye_on_bitmap);", "after": "m_eye_show_icon->SetBitmap(m_eye_off_bitmap);",
     "expected_assertion": 'bitmap_color(*password_parts.eye)==icon_color("login-eye-on")', "completed_cases": 4},
    {"name": "explicit_eye_repair_disabled", "source": "PasswordCtrl.cpp", "classification": "injected_fault",
     "before": "void PasswordCtrl::RefreshEyePicPosition()\n{\n    if(!m_encrypt){",
     "after": "void PasswordCtrl::RefreshEyePicPosition()\n{\n    if(false){",
     "expected_assertion": "password_parts.eye->GetPosition()==original_eye_position && password_parts.eye->IsShown()", "completed_cases": 5},
    {"name": "paint_eye_repair_disabled", "source": "PasswordCtrl.cpp", "classification": "injected_fault",
     "before": "    if(!m_encrypt)\n    {\n        m_eye_show_icon->SetPosition(m_eye_pic_position);",
     "after": "    if(false)\n    {\n        m_eye_show_icon->SetPosition(m_eye_pic_position);",
     "expected_assertion": "password_parts.eye->GetPosition()==original_eye_position && password_parts.eye->IsShown()", "completed_cases": 5},
]


def external_identity(path, role):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size, "role": role,
            "artifact_retained": False, "coverage_credit": False}


def check_framework_output(output):
    if re.search(r"WX_ASSERT:|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|failed with error|Segmentation fault", output):
        raise RuntimeError("Native framework failure is not an accepted semantic test result")


def completed_cases(output):
    return [line[5:] for line in output.splitlines() if line.startswith("CASE ")]


def runtime_libraries(binary, env, build):
    output = helpers.execute(["ldd", str(binary)], build / "runtime-libraries.log", env=env)
    if "not found" in output:
        raise RuntimeError("Missing runtime shared library")
    files = set()
    for line in output.splitlines():
        match = re.search(r"(?:=>\s+)?(/[^\s]+)\s+\(0x", line)
        if match:
            files.add(Path(match.group(1)).resolve())
    if not files:
        raise RuntimeError("No runtime identity records")
    return [external_identity(path, "loaded_shared_library") for path in sorted(files)]


def mutations(build, cxx, flags, libraries, icon_object, env):
    base = build / "mutants/base"
    base.mkdir(parents=True, exist_ok=True)
    objects = {}
    for source in [*UNITS, HERE / "test_login_controls.cpp"]:
        obj = base / (source.stem + ".o")
        helpers.execute([cxx, *flags, "-c", str(source), "-o", str(obj)], base / (source.stem + ".compile.log"), env=env)
        objects[source.name] = obj
    records = []
    for variant in VARIANTS:
        original = (SOURCE / variant["source"]).read_text()
        if original.count(variant["before"]) != 1:
            raise RuntimeError("Nonunique mutation anchor: " + variant["name"])
        folder = build / "mutants" / variant["name"]
        folder.mkdir(parents=True, exist_ok=True)
        source = folder / variant["source"]
        source.write_text(original.replace(variant["before"], variant["after"], 1))
        obj = folder / (source.stem + ".o")
        binary = folder / "test_login_controls"
        helpers.execute([cxx, *flags, "-c", str(source), "-o", str(obj)], folder / "compile.log", env=env)
        others = [path for name, path in objects.items() if name != variant["source"]]
        helpers.execute([cxx, *flags, str(obj), *map(str, others), str(icon_object), *libraries, "-o", str(binary)], folder / "link.log", env=env)
        output = helpers.execute([str(binary)], folder / "run.log", env=env, timeout=50, expected_code=1)
        check_framework_output(output)
        failures = [line for line in output.splitlines() if line.startswith("FAIL login_controls:")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL login_controls: \d+: " + re.escape(variant["expected_assertion"]), failures[0]):
            raise RuntimeError("Mutation did not fail its specified assertion: " + variant["name"])
        if completed_cases(output) != CASES[:variant["completed_cases"]]:
            raise RuntimeError("Mutation failed outside its intended scenario: " + variant["name"])
        records.append({"name": variant["name"], "classification": variant["classification"], "status": "rejected_by_exact_assertion",
                        "expected_assertion": variant["expected_assertion"], "completed_cases_before_rejection": variant["completed_cases"],
                        "reason": failures[0], "instrumented": False, "source": str(source), "source_sha256": digest(source),
                        "binary": str(binary), "binary_sha256": digest(binary), "run_log": str(folder / "run.log"),
                        "run_log_sha256": digest(folder / "run.log")})
    if list((build / "mutants").rglob("*.gcda")) or list((build / "mutants").rglob("*.gcno")):
        raise RuntimeError("Mutation profiles must not exist")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/login-controls-characterization")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--skip-mutations", action="store_true", help="Development only; verification_complete remains false")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    result = {"schema_version": 2, "suite": "login_controls", "status": "failed", "source_commit": PIN,
        "platform": sys.platform, "coverage_mode": "gcov", "eligible_for_rebase": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "external_environment_dependencies": [],
        "mutation_checks_skipped": args.skip_mutations,
        "scope_notes": [
            "Complete original UserNameCtrl.cpp, PasswordCtrl.cpp and VerifyCodeCtrl.cpp compile directly from their original paths, with actual original target and GUI dependency headers and no include overlay or dead-section removal.",
            "The sole production collaborator is the exact existing global create_scaled_bitmap signature. It records requests and returns real opaque wxBitmap objects; this does not test application icon loading or image assets.",
            "Actual wx/GTK widgets, inline I18N translation helpers, public child inspection, shown-frame paint dispatch, bound mouse-release handler and parent/child destruction execute under the caller's Xvfb display.",
            "There is no target body replacement, private/protected access change, native GUI model, fabricated ownership state or direct invocation of private paint/click methods.",
            "SetRadius is observed to request native paint, but curve pixels are not independently asserted. Physical pointer hardware, IME entry and external translation catalogs are outside this component profile.",
            "Raw GCC coverage, including exception branches and separate inline/ODR emissions, remains intact. Declared-only or uninstantiated header code gets no invented coverage credit.",
            "Alternative constructor-value and ShowEncrypt policies are distinguished from injected faults. Their rejection characterizes current behavior and does not label the alternative policy defective.",
            "All controls run as separate uninstrumented whole-source variants; each must fail its exact assertion in its intended scenario without changing original profiles."],
        "source_findings": [
            "Constructor value, style, validator and name arguments are ignored by these controls; ids, positions and sizes are forwarded to wxPanel.",
            "ShowEncrypt clears the masked field but retains the hidden plain value; the next reveal overwrites that retained value from the now-empty masked field.",
            "UserNameCtrl.cpp and PasswordCtrl.cpp contain '#else ifdef __APPLE__'. On Linux the compiler treats this as the non-Windows else branch and diagnoses the extra tokens; the original source is not corrected.",
            "PasswordCtrl.hpp has method declarations and member initializers but no explicit method bodies. A missing emitted header record cannot become a 0/0 coverage success."],
        "environment_reconstruction": {"hermetic": False, "complete_sdk_preserved": False,
            "limits": ["Recorded compiler, coverage runtime, display tools and shared libraries remain external environment identities, not retained SDK payloads.",
                       "System headers omitted by -MMD, fonts, GTK theme and the complete operating system are not snapshotted. Reproduction needs compatible dependencies and a new verified run.",
                       "All target/dependency sources, fixture sources, executed binaries, objects, counters and raw compiler output remain mandatory retained artifacts."]}}
    try:
        if sys.platform != "linux" or not os.environ.get("DISPLAY"):
            raise RuntimeError("Run this Linux GUI profile inside the parent-owned real Xvfb display")
        subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
        if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT):
            raise RuntimeError("Untracked production source prevents a frozen-source claim")
        result["production_source_modified"] = False
        result["checkout_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result["source_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in TARGETS}
        for path in TARGETS:
            if subprocess.check_output(["git", "show", PIN + ":" + str(path.relative_to(ROOT))], cwd=ROOT) != path.read_bytes():
                raise RuntimeError("Original target differs from the frozen commit: " + str(path))
        inventory_path = HERE / "source-obligations.json"
        inventory = json.loads(inventory_path.read_text())
        if inventory["source_commit"] != PIN or {item["path"] for item in inventory["files"]} != set(result["source_sha256"]):
            raise RuntimeError("Source inventory scope mismatch")
        for item in inventory["files"]:
            if not item["parse_valid"] or digest(ROOT / item["path"]) != item["source_sha256"]:
                raise RuntimeError("Original source inventory hash or parse mismatch")
        for name, expected in inventory["original_dependencies_sha256"].items():
            if digest(ROOT / name) != expected:
                raise RuntimeError("Original inventory dependency changed: " + name)
        result["source_obligations"] = {"path": str(inventory_path), "sha256": digest(inventory_path)}
        fixture_files = [path for path in HERE.rglob("*") if path.is_file() and path.suffix in (".cpp", ".hpp", ".py", ".md")]
        fixture_files += [inventory_path, HERE.parent / "commands/build_support.py", HERE.parent / "multicom/run.py"]
        result["test_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in sorted(fixture_files)}
        flags, libraries, env = configuration(args.deps_prefix.resolve() if args.deps_prefix else None)
        memory_flags = ["--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384"]
        flags += memory_flags
        result["compiler_memory_parameters"] = memory_flags
        env["GCOV_ERROR_FILE"] = str(build / "gcov-runtime-errors.log")
        env["GCOV_EXIT_AT_ERROR"] = "1"
        result["compiler"] = subprocess.check_output([args.cxx, "--version"], text=True).splitlines()[0]
        result["gcov_version"] = subprocess.check_output([args.gcov, "--version"], text=True).splitlines()[0]
        cxx, gcov = Path(shutil.which(args.cxx)).resolve(), Path(shutil.which(args.gcov)).resolve()
        backend = Path(subprocess.check_output([args.cxx, "-print-prog-name=cc1plus"], text=True).strip()).resolve()
        libgcov = Path(subprocess.check_output([args.cxx, "-print-file-name=libgcov.a"], text=True).strip()).resolve()
        result["external_environment_dependencies"] += [external_identity(path, role) for path, role in (
            (cxx,"cxx_driver"),(gcov,"gcov_reader"),(backend,"compiler_backend"),(libgcov,"static_coverage_runtime"))]
        for command, role in (("Xvfb","display_server"),("xvfb-run","display_launcher"),("xauth","display_auth_tool")):
            path = shutil.which(command)
            if not path:
                raise RuntimeError("Required real display tool is missing: " + command)
            result["external_environment_dependencies"].append(external_identity(path,role))
        result["display_configuration"] = {"backend": "x11", "gdk_scale": "1", "gdk_dpi_scale": "1", "locale": "C.UTF-8",
            "native_display_probe": "NATIVE_ENV line in retained run.log", "authentication_cookie_files_captured": False}
        for pattern in ("*.gcno", "*.gcda", "*.gcov.json.gz", "gcov-runtime-errors.log"):
            for path in build.glob(pattern): path.unlink()
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        sources = [(path,True) for path in UNITS] + [(HERE / "test_login_controls.cpp",True),(HERE / "icons.cpp",False)]
        objects = []
        result["compilation_units"] = []
        for source, measured in sources:
            obj = build / (source.stem + ".o")
            command = [args.cxx,*flags,*(instrument if measured else []),"-MMD","-MF",str(obj.with_suffix(".d")),"-c",str(source),"-o",str(obj)]
            helpers.execute(command,build / (source.stem + ".compile.log"),env=env)
            objects.append(obj)
            result["compilation_units"].append({"source": str(source), "instrumented": measured, "command": command})
        original, external = set(), set()
        for depfile in build.glob("*.d"):
            for token in shlex.split(depfile.read_text().replace("\\\n"," ").partition(":")[2]):
                path = Path(token).resolve()
                if path.is_relative_to(ROOT / "src"): original.add(path)
                elif not path.is_relative_to(HERE): external.add(path)
        required = set(TARGETS + [ROOT / "src" / name for name in ("slic3r/GUI/wxExtensions.hpp","slic3r/GUI/BitmapCache.hpp",
                    "slic3r/GUI/Widgets/PopupWindow.hpp","slic3r/GUI/I18N.hpp")])
        if not required.issubset(original):
            raise RuntimeError("Actual original GUI dependency headers are missing from compiler records")
        result["original_dependencies_sha256"] = {str(path.relative_to(ROOT)):digest(path) for path in sorted(original)}
        result["external_environment_dependencies"] += [external_identity(path,"third_party_compile_dependency") for path in sorted(external)]
        for path in sorted(original):
            destination = build / "source" / path.relative_to(ROOT)
            destination.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(path,destination)
        for path in fixture_files:
            destination = build / "fixture" / path.relative_to(ROOT)
            destination.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(path,destination)
        binary = build / "test_login_controls"
        command = [args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-o",str(binary)]
        result["link_command"] = command
        helpers.execute(command,build / "link.log",env=env)
        result["external_environment_dependencies"] += runtime_libraries(binary,env,build)
        output = helpers.execute([str(binary)],build / "run.log",env=env,timeout=55)
        check_framework_output(output)
        if completed_cases(output) != CASES:
            raise RuntimeError("Missing or reordered native GUI scenarios")
        match = re.search(r"PASS login_controls cases=(\d+) assertions=(\d+)",output)
        if not match or int(match.group(1)) != len(CASES):
            raise RuntimeError("Missing complete native GUI result")
        result["cases_passed"],result["assertions_passed"] = map(int,match.groups())
        result["binary"],result["binary_sha256"] = str(binary),digest(binary)
        if (build / "gcov-runtime-errors.log").exists() and (build / "gcov-runtime-errors.log").stat().st_size:
            raise RuntimeError("GCC profiling reported an error")
        for (source,measured),obj in zip(sources,objects):
            if measured:
                helpers.execute([args.gcov,"--json-format","--branch-probabilities","--branch-counts",str(obj)],
                                build / (source.stem + ".gcov.log"),env=env,cwd=build)
        result["coverage"] = collect_coverage(build,inventory)
        profiles = {path.name:digest(path) for pattern in ("*.gcno","*.gcda","*.gcov.json.gz") for path in sorted(build.glob(pattern))}
        result["raw_coverage_artifacts_sha256"] = profiles
        result["mutation_controls"] = [] if args.skip_mutations else mutations(build,args.cxx,flags,libraries,objects[-1],env)
        for name,expected in profiles.items():
            if digest(build / name) != expected: raise RuntimeError("A mutation changed original profiles: " + name)
        for name,expected in {**result["original_dependencies_sha256"],**result["test_sha256"]}.items():
            if digest(ROOT / name) != expected: raise RuntimeError("An original source or fixture changed during the run: " + name)
        result["status"] = "passed"
        result["verification_complete"] = not args.skip_mutations
    except (OSError,RuntimeError,subprocess.SubprocessError,KeyError,TypeError,ValueError) as error:
        result["error"] = str(error)
    result["artifact_sha256"] = {str(path.relative_to(build)):digest(path) for path in sorted(build.rglob("*"))
                                 if path.is_file() and path.name != "results.json"}
    (build / "results.json").write_text(json.dumps(result,indent=2) + "\n")
    brief = {name:result.get(name) for name in ("suite","status","cases_passed","assertions_passed","verification_complete","error")}
    brief["coverage"] = {path:{key:value for key,value in data.items() if key not in ("function_records","uncovered_branch_records","body_observations")}
                         for path,data in result.get("coverage",{}).items()}
    print(json.dumps(brief,indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
