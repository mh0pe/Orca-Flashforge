"""Independent, uninstrumented semantic failure controls for this suite."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
import subprocess
import sys

CONTROLS = [
    ("context_key_ignored", "PoRW.py", b'return msgctxt + "{+}" + msgid', b'return msgid',
     "test_message_keys_and_initial_state"),
    ("changed_translation_not_applied", "AutoMergeXlsx.py", b'and msg.msgStr != msgstr:',
     b'and msg.msgStr == msgstr:', "test_merge_xlsx_applies_updates_keeps_empty_identical_and_unlisted_values"),
    ("duplicate_translations_accepted", "AutoMergeDestPo.py",
     b'if key in orcaMsgKeySet or key in ffMsgKeySet:', b'if False:',
     "test_append_dest_no_duplicates_cross_duplicates_and_internal_duplicates"),
    ("fuzzy_translation_exported", "convertPoToXlsx.py", b'if not entry.fuzzy:', b'if True:',
     "test_export_po_to_xlsx_keeps_context_comments_and_fuzzy_row_gap"),
]

def run_controls(source: Path, build: Path, test_file: Path):
    results = []
    for name, filename, before, after, case in CONTROLS:
        output = build / "mutants" / name
        copies = output / "source"
        copies.mkdir(parents=True, exist_ok=True)
        for original in sorted(source.glob("*.py")):
            (copies / original.name).write_bytes(original.read_bytes())
        target = copies / filename
        content = target.read_bytes()
        if content.count(before) != 1:
            raise RuntimeError("Mutation pattern must match once: " + name)
        target.write_bytes(content.replace(before, after, 1))
        environment = os.environ.copy()
        environment.pop("COVERAGE_PROCESS_START", None)
        environment["FF_LOCALIZATION_SOURCE"] = str(copies)
        environment["FF_TEST_TMP"] = str(output)
        process = subprocess.run(
            [sys.executable, "-B", str(test_file), "LocalizationTests." + case],
            cwd=output, env=environment, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=15, check=False,
        )
        log = output / "test.log"
        log.write_text(process.stdout, encoding="utf-8")
        rejected = (process.returncode == 1 and "FAIL: " + case in process.stdout
                    and "AssertionError" in process.stdout and "ERROR: " not in process.stdout)
        results.append({
            "name": name, "path": "localization/tools/" + filename,
            "case": case, "exit_code": process.returncode,
            "status": "rejected_by_assertion" if rejected else "unexpected_result",
            "instrumented": False,
            "mutated_source_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
        })
    return results
