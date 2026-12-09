"""Independent malformed-bundle and resource witnesses for the offline auditor."""
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

SPEC = importlib.util.spec_from_file_location("profile_audit", Path(__file__).with_name("audit.py"))
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


def triangle():
    return b"generated public fixture".ljust(80, b"\0") + struct.pack("<I12fH", 1,
        0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0)


def png():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0\xff\0\0")) + chunk(b"IEND", b""))


class ProfileContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.folder = self.root / "resources/profiles"
        self.vendor = self.folder / "Example"
        self.manifest = {"name": "Example", "version": "01.00.00.00",
            "machine_model_list": [{"name": "Model", "sub_path": "machine/model.json"}],
            "process_list": [{"name": "process-base", "sub_path": "process/base.json"},
                             {"name": "Fine", "sub_path": "process/fine.json"}],
            "filament_list": [{"name": "filament-base", "sub_path": "filament/base.json"},
                              {"name": "PLA", "sub_path": "filament/pla.json"}],
            "machine_list": [{"name": "machine-base", "sub_path": "machine/base.json"},
                             {"name": "Model 0.4", "sub_path": "machine/0.4.json"}]}
        documents = {
            "machine/model.json": {"name": "Model", "nozzle_diameter": "0.4", "bed_model": "bed.stl",
                                   "bed_texture": "bed.png", "hotend_model": "", "default_materials": "PLA"},
            "process/base.json": {"name": "process-base", "instantiation": "false", "compatible_printers": ["Model 0.4"]},
            "process/fine.json": {"name": "Fine", "instantiation": "true", "inherits": "process-base"},
            "filament/base.json": {"name": "filament-base", "instantiation": "false", "filament_id": "F1",
                                    "compatible_printers": ["Model 0.4"]},
            "filament/pla.json": {"name": "PLA", "instantiation": "true", "inherits": "filament-base"},
            "machine/base.json": {"name": "machine-base", "instantiation": "false", "printer_model": "Model",
                                   "printer_variant": "0.4", "default_print_profile": "Fine", "default_filament_profile": ["PLA"]},
            "machine/0.4.json": {"name": "Model 0.4", "instantiation": "true", "inherits": "machine-base"},
        }
        for path, value in documents.items():
            self.put(path, value)
        self.save_manifest()
        (self.vendor / "bed.stl").write_bytes(triangle())
        (self.folder / "hotend.stl").write_bytes(triangle())
        (self.vendor / "bed.png").write_bytes(png())
        (self.vendor / "Model_cover.png").write_bytes(png())

    def tearDown(self):
        self.temp.cleanup()

    def put(self, path, value):
        file = self.vendor / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(value), encoding="utf-8")

    def change(self, path, **updates):
        value = json.loads((self.vendor / path).read_text())
        value.update(updates)
        self.put(path, value)

    def save_manifest(self):
        (self.folder / "Example.json").write_text(json.dumps(self.manifest))

    def result(self):
        return audit.Auditor(self.root).run()

    def codes(self):
        return {row["code"] for row in self.result()["issues"]}

    def test_valid_declared_bundle_and_effective_values(self):
        result = self.result()
        self.assertEqual(result["structural_errors"], 0)
        self.assertEqual(result["counts"]["declared_profiles"], 7)
        self.assertEqual(result["counts"]["resolved_inheritance_profiles"], 6)
        self.assertEqual(result["counts"]["issue_codes"], {"guide-compatibility-is-inherited": 1})

    def test_manifest_order_is_the_loader_order(self):
        self.manifest["filament_list"].reverse()
        self.save_manifest()
        self.assertIn("missing-or-late-parent", self.codes())

    def test_file_on_disk_is_not_a_declared_parent(self):
        self.manifest["filament_list"].pop(0)
        self.save_manifest()
        self.assertIn("missing-or-late-parent", self.codes())
        self.assertEqual(self.result()["counts"]["kinds"]["dormant-profile"], 1)

    def test_empty_parent_is_not_missing_parent_attribute(self):
        self.change("filament/pla.json", inherits="")
        self.assertIn("invalid-inherits", self.codes())

    def test_parent_cycle_is_rejected_even_with_child_values(self):
        self.change("filament/base.json", inherits="PLA")
        self.change("filament/pla.json", compatible_printers=["Model 0.4"])
        self.assertIn("missing-or-late-parent", self.codes())

    def test_explicit_empty_compatibility_overrides_parent(self):
        self.change("filament/pla.json", compatible_printers=[])
        self.assertNotIn("guide-compatibility-is-inherited", self.codes())

    def test_library_scope_is_fallback(self):
        lib = self.folder / "OrcaFilamentLibrary/filament"
        lib.mkdir(parents=True)
        (lib / "global.json").write_text(json.dumps({"name": "global", "instantiation": "false",
            "compatible_printers": ["Model 0.4"], "filament_id": "global-id"}))
        (self.folder / "OrcaFilamentLibrary.json").write_text(json.dumps({"name": "OrcaFilamentLibrary",
            "filament_list": [{"name": "global", "sub_path": "filament/global.json"}]}))
        self.change("filament/pla.json", inherits="global")
        self.assertEqual(self.result()["structural_errors"], 0)

    def test_manifest_display_name_must_match_native_profile(self):
        self.manifest["machine_list"][1]["name"] = "MODEL 0.4"
        self.save_manifest()
        self.assertIn("manifest-name-mismatch", self.codes())

    def test_duplicate_manifest_identity(self):
        self.manifest["machine_list"].append(self.manifest["machine_list"][1])
        self.save_manifest()
        self.assertIn("duplicate-manifest-entry", self.codes())

    def test_manifest_path_cannot_escape_vendor(self):
        self.manifest["machine_list"][1]["sub_path"] = "../Example/machine/0.4.json"
        self.save_manifest()
        self.assertIn("invalid-manifest-path", self.codes())

    def test_asset_names_are_case_sensitive_on_every_host(self):
        self.change("machine/model.json", bed_model="BED.stl")
        self.assertIn("missing-bed_model", self.codes())

    def test_missing_hotend_uses_declared_global_fallback(self):
        (self.folder / "hotend.stl").unlink()
        self.assertIn("missing-hotend_model", self.codes())

    def test_default_filament_must_be_instantiable(self):
        self.change("machine/0.4.json", default_filament_profile=["filament-base"])
        self.assertIn("missing-default_filament_profile", self.codes())

    def test_model_template_default_requires_native_resolution_review(self):
        self.change("machine/model.json", default_materials="filament-base")
        result = self.result()
        self.assertIn("default-material-is-template", {r["code"] for r in result["issues"]})
        candidates = result["template_default_descendant_candidates"]
        self.assertEqual(candidates[0]["compatible_instantiated_descendants"][0]["name"], "PLA")

    def test_nonexistent_default_process(self):
        self.change("machine/0.4.json", default_print_profile="Absent")
        self.assertIn("missing-default_print_profile", self.codes())

    def test_existing_but_incompatible_process_default(self):
        self.change("process/fine.json", compatible_printers=["A different printer"])
        self.assertIn("incompatible-default", self.codes())

    def test_model_default_must_support_a_printer_of_that_model(self):
        self.change("filament/pla.json", compatible_printers=["A different printer"])
        self.assertIn("model-default-incompatible", self.codes())

    def test_model_variant_must_be_declared(self):
        self.change("machine/0.4.json", printer_variant="0.8")
        self.assertIn("unknown-model-variant", self.codes())

    def test_dormant_profile_is_parsed_but_not_enrolled(self):
        self.put("filament/dormant.json", {"name": "Dormant", "instantiation": "true", "inherits": "PLA"})
        result = self.result()
        self.assertEqual(result["counts"]["declared_profiles"], 7)
        row = next(r for r in result["rows"] if r["path"].endswith("dormant.json"))
        self.assertEqual(row["kind"], "dormant-profile")
        self.assertEqual(len(row["dormant_dependency_chain"]), 3)

    def test_dormant_broken_parent_is_reported(self):
        self.put("filament/dormant.json", {"name": "Dormant", "inherits": "Absent"})
        self.assertIn("invalid-dormant-chain", self.codes())

    def test_duplicate_json_members_are_rejected(self):
        (self.vendor / "filament/pla.json").write_text('{"name":"PLA","name":"other"}')
        self.assertIn("invalid-resource", self.codes())

    def test_png_corruption_is_detected(self):
        data = bytearray(png())
        data[40] ^= 1
        with self.assertRaisesRegex(ValueError, "CRC"):
            audit.inspect_asset(Path("x.png"), data)

    def test_stl_nonfinite_coordinate_is_rejected(self):
        data = bytearray(triangle())
        struct.pack_into("<f", data, 96, float("nan"))
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            audit.inspect_asset(Path("x.stl"), data)

    def test_truncated_stl_is_rejected(self):
        with self.assertRaises((ValueError, UnicodeError)):
            audit.inspect_asset(Path("x.stl"), triangle()[:-1])

    def test_native_semicolon_grammar(self):
        for text, expected in [("", []), ("A;B;", ["A", "B", ""]),
                               ('"A;B";"C\\nD"', ["A;B", "C\nD"]),
                               ('  "A" \t; B ', ["A", "B "])]:
            with self.subTest(text=text):
                self.assertEqual(audit.cstyle_list(text), expected)
        for text in ['"A"oops', '"unterminated', '"A\\']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                audit.cstyle_list(text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
