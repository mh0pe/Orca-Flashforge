#!/usr/bin/env python3
"""Check the Android audit source transformation without running plugin code.

Usage: python test_extract_plugin_audit.py --source /path/to/PluginAuditManager.cpp
These checks do not claim compilation, hook execution, or a permission-dialog test.
"""
import argparse
import hashlib
from pathlib import Path
import tempfile
import unittest

from extract_plugin_audit import generate


class AuditSourcePortTests(unittest.TestCase):
    source: Path

    def test_every_retained_segment_is_identical(self):
        output, receipt = generate(self.source)
        original, generated = self.source.read_bytes(), output.encode("utf-8")
        self.assertEqual(hashlib.sha256(generated).hexdigest(), receipt["output_sha256"])
        self.assertGreater(sum(x["bytes"] for x in receipt["retained_segments"]), 70000)
        for segment in receipt["retained_segments"]:
            a, b, size = segment["source_byte_offset"], segment["output_byte_offset"], segment["bytes"]
            self.assertEqual(original[a:a + size], generated[b:b + size])
            self.assertEqual(hashlib.sha256(generated[b:b + size]).hexdigest(), segment["sha256"])

    def test_hook_and_core_decisions_are_present(self):
        output, _ = generate(self.source)
        for required in ("PySys_AddAuditHook(audit_hook, this)", "is_denied_path_keyword",
                         "InstallStateReadStatus::Unreadable", "covered_by_root_frame",
                         "PyErr_SetString(PyExc_PermissionError", "persist_grant(plugin_key, category, by_event, keys)"):
            self.assertIn(required, output)
        self.assertNotIn("audit hook not installed", output)
        self.assertNotIn("s_permission_prompt_for_testing", output)
        self.assertNotIn("s_permission_message_prompt_for_testing", output)
        self.assertIn('throw std::logic_error("Permission test prompts are unavailable', output)

    def test_unknown_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "PluginAuditManager.cpp"
            source.write_bytes(self.source.read_bytes() + b"\n")
            source.with_suffix(".hpp").write_bytes(self.source.with_suffix(".hpp").read_bytes())
            with self.assertRaisesRegex(ValueError, "unreviewed audit source"):
                generate(source)

    def test_unknown_header_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "PluginAuditManager.cpp"
            source.write_bytes(self.source.read_bytes())
            source.with_suffix(".hpp").write_bytes(self.source.with_suffix(".hpp").read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "unreviewed audit header"):
                generate(source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args, remaining = parser.parse_known_args()
    AuditSourcePortTests.source = args.source
    unittest.main(argv=[__file__, *remaining])
