#!/usr/bin/env python3
"""Verify pinned preset extraction. Does not compile or run the Android host."""
import argparse
import hashlib
from pathlib import Path
import tempfile
import unittest

from extract_plugin_presets import generate


class PresetSourcePortTests(unittest.TestCase):
    source: Path

    def test_read_bindings_remain_identical(self):
        original = self.source.read_text()
        output, receipt = generate(self.source)
        anchor = '    py::class_<Preset, std::unique_ptr<Preset, py::nodelete>>(host, "Preset")'
        self.assertEqual(original[original.index(anchor):], output[output.index(anchor):])
        self.assertEqual(hashlib.sha256(output.encode()).hexdigest(), receipt["output_sha256"])

    def test_desktop_mutation_is_explicitly_unavailable(self):
        output, _ = generate(self.source)
        self.assertIn('preset.attr("supports_mutation") = false;', output)
        self.assertIn('[[noreturn]] void unsupported_preset_mutation()', output)
        self.assertIn('throw std::runtime_error("Android\'s plugin host does not expose desktop preset transactions.', output)
        self.assertNotIn("set_filament_preset(", output)
        self.assertNotIn("GUI::", output)
        self.assertNotIn("PluginHostUi::", output)

    def test_unreviewed_source_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "PluginHostPresets.cpp"
            path.write_bytes(self.source.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "unreviewed preset bindings"):
                generate(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    args, remaining = parser.parse_known_args()
    PresetSourcePortTests.source = args.source
    unittest.main(argv=[__file__, *remaining])
