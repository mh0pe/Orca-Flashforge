#!/usr/bin/env python3
"""Paired original/repaired public-profile reference audit.

Success means the named reference regressions were repaired, not that every
remaining integration finding is closed. Both complete issue lists are saved.
"""
import argparse
from collections import Counter
import gzip
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASELINE = "c45cc8216c184574c36873314ae7caea67c7a1ad"
SPEC = importlib.util.spec_from_file_location("profile_audit", HERE / "audit.py")
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


def identity(issue):
    return issue["code"], issue["path"]


def compressed_json(path, value):
    with path.open("wb") as out:
        with gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as stream:
            stream.write((json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    current = audit.Auditor(args.repo).run(args.repo / "tests/flashforge/scope.json")
    with tempfile.TemporaryDirectory(prefix="orca-original-profiles-") as tmp:
        folder = Path(tmp)
        # Read only the nominated tree's objects. git archive may inspect
        # unrelated missing attributes blobs in a sparse/partial checkout.
        tree = subprocess.check_output(["git", "ls-tree", "-rz", BASELINE, "resources/profiles"], cwd=args.repo)
        with subprocess.Popen(["git", "cat-file", "--batch"], cwd=args.repo,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as objects:
            for entry in tree.split(b"\0"):
                if not entry:
                    continue
                metadata, name = entry.split(b"\t", 1)
                mode, kind, oid = metadata.split()
                assert kind == b"blob" and mode == b"100644"
                path = Path(name.decode())
                assert not path.is_absolute() and ".." not in path.parts
                objects.stdin.write(oid + b"\n")
                objects.stdin.flush()
                returned_oid, returned_kind, size = objects.stdout.readline().split()
                assert (returned_oid, returned_kind) == (oid, b"blob")
                raw = objects.stdout.read(int(size))
                assert objects.stdout.read(1) == b"\n" and len(raw) == int(size)
                target = folder / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
            objects.stdin.close()
            assert objects.wait() == 0
        scope = folder / "tests/flashforge/scope.json"
        scope.parent.mkdir(parents=True)
        shutil.copy2(args.repo / "tests/flashforge/scope.json", scope)
        original = audit.Auditor(folder).run(scope)

    prefix = "resources/profiles/Flashforge/machine/"
    expected = {
        ("missing-hotend_model", prefix + name + ".json")
        for name in ["Flashforge Adventurer 5M", "Flashforge Adventurer 5M Pro", "Flashforge Adventurer A5", "Flashforge AD5X"]}
    expected |= {("missing-bed_model", prefix + name + ".json")
                 for name in ["Flashforge Adventurer 3 Series", "Flashforge Guider 3 Ultra"]}
    expected |= {("manifest-name-mismatch", prefix + "fdm_adventurer3_common.json"),
                 ("manifest-name-mismatch", prefix + "FlashForge AD5X 0.25 nozzle.json"),
                 ("duplicate-manifest-entry", "resources/profiles/Flashforge.json"),
                 ("missing-default_print_profile", prefix + "Flashforge Adventurer 3 Series 0.6 nozzle.json")}
    expected |= {("manifest-name-mismatch", f"resources/profiles/Custom/process/{height}mm Extra Draft @{printer}.json")
                 for height in ["0.32", "0.40", "0.56"] for printer in ["MyKlipper", "MyToolChanger"]}
    before, after = {identity(i) for i in original["issues"]}, {identity(i) for i in current["issues"]}
    assert expected <= before, "original bytes must reproduce every named reference defect"
    assert not expected & after, "repaired bytes must remove every named reference defect"
    assert len(expected) == 16
    original_rows, current_rows = ({row["path"]: row for row in report["rows"]} for report in [original, current])
    assert original_rows.keys() == current_rows.keys(), "reference repairs must not enroll or delete profile files"
    for path, row in current_rows.items():
        if row["kind"] == "asset-or-helper":
            assert row["sha256"] == original_rows[path]["sha256"], "reference repairs must preserve assets"
    assert original["scope_paths_inspected"] == current["scope_paths_inspected"] == 747
    assert original["counts"]["kinds"]["dormant-profile"] == current["counts"]["kinds"]["dormant-profile"] == 40
    choice = args.repo / (prefix + "Flashforge Adventurer 3 Series 0.6 nozzle.json")
    chosen_name = json.loads(choice.read_text())["default_print_profile"]
    assert chosen_name == "0.30mm Standard @Flashforge AD3 0.6 Nozzle"
    preset = args.repo / "resources/profiles/Flashforge/process" / (chosen_name + ".json")
    chosen = json.loads(preset.read_text())
    assert chosen["layer_height"] == "0.3" and "Flashforge Adventurer 3 Series 0.6 Nozzle" in chosen["compatible_printers"]
    assert preset.read_bytes() == subprocess.check_output(["git", "show", BASELINE + ":" + preset.relative_to(args.repo).as_posix()], cwd=args.repo)

    compressed_json(args.output / "original-profile-audit.json.gz", original)
    compressed_json(args.output / "repaired-profile-audit.json.gz", current)
    summary = {"schema": "orca.profile-reference-repairs.v1", "original_commit": BASELINE,
        "named_reference_regressions_rejected_original": len(expected),
        "named_reference_regressions_fixed": len(expected),
        "files_in_each_bundle": len(current_rows), "surviving_custom_paths_inspected": 747,
        "dormant_profiles_retained": 40,
        "original_structural_errors": original["structural_errors"],
        "remaining_structural_errors": current["structural_errors"],
        "remaining_issue_codes": current["counts"]["issue_codes"],
        "all_integration_obligations_closed": current["structural_pass"] and not any(i["level"] == "native-review" for i in current["issues"]),
        "ad3_default_choice": {"old": "0.20mm Standard @Flashforge AD3 0.6 Nozzle", "new": chosen_name,
            "new_layer_height_mm": "0.3", "underlying_process_unchanged": True,
            "reason": "Explicit maintainer choice of the sole existing manifest-listed compatible standard process, not recovered original author intent."},
        "fixed_witnesses": [{"code": code, "path": path} for code, path in sorted(expected)]}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({key: value for key, value in summary.items() if key != "fixed_witnesses"}, indent=2))


if __name__ == "__main__":
    main()
