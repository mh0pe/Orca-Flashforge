#!/usr/bin/env python3
"""Tests for exact default identities and the bounded migration contract."""
import json
from pathlib import Path
import tempfile
import unittest

import profile_defaults as migration


def catalog(documents):
    files = {}
    for vendor in (migration.LIBRARY, "Custom", "Flashforge"):
        manifest = {kind + "_list": [] for kind in migration.KINDS}
        for name, value in documents.get(vendor, {}).items():
            kind = value["type"]
            subpath = f"{kind}/{name}.json"
            manifest[kind + "_list"].append({"name": name, "sub_path": subpath})
            files[f"resources/profiles/{vendor}/{subpath}"] = json.dumps({"name": name, **value}).encode()
        files[f"resources/profiles/{vendor}.json"] = json.dumps(manifest).encode()
    return migration.Catalog(files.__getitem__)


class ResolutionTests(unittest.TestCase):
    def test_empty_leaf_default_overrides_parent(self):
        profiles = catalog({"Custom": {
            "base": {"type": "machine", "default_print_profile": "Standard"},
            "leaf": {"type": "machine", "inherits": "base", "default_print_profile": ""},
        }})
        self.assertEqual(profiles.resolve("Custom", "leaf")["default_print_profile"], "")

    def test_declared_rename_does_not_propagate_to_a_different_product(self):
        profiles = catalog({"Flashforge": {
            "Generic": {"type": "filament", "renamed_from": "Old Generic"},
            "Commercial": {"type": "filament", "inherits": "Generic"},
        }})
        self.assertEqual(migration.declared_aliases(profiles.raw("Flashforge", "Generic")), ["Old Generic"])
        self.assertEqual(migration.declared_aliases(profiles.raw("Flashforge", "Commercial")), [])

    def test_library_parent_chain_cannot_be_shadowed_by_vendor_name(self):
        profiles = catalog({
            migration.LIBRARY: {
                "root": {"type": "filament", "filament_type": ["PLA"]},
                "library": {"type": "filament", "inherits": "root"},
            },
            "Flashforge": {
                "root": {"type": "filament", "filament_type": ["ABS"]},
                "leaf": {"type": "filament", "inherits": "library"},
            },
        })
        self.assertEqual(profiles.resolve("Flashforge", "leaf")["filament_type"], ["PLA"])

    def test_cycle_is_rejected(self):
        profiles = catalog({"Custom": {
            "a": {"type": "machine", "inherits": "b"},
            "b": {"type": "machine", "inherits": "a"},
        }})
        with self.assertRaisesRegex(ValueError, "cycle"):
            profiles.resolve("Custom", "a")

    def test_source_check_refuses_native_expression_and_include_approximations(self):
        profiles = catalog({"Flashforge": {
            "condition": {"type": "filament", "instantiation": "true", "compatible_printers_condition": "some_native_expression"},
            "include": {"type": "filament", "include": "template"},
        }})
        with self.assertRaisesRegex(ValueError, "native evaluation"):
            profiles.compatible("Flashforge", "condition", "filament", "printer")
        with self.assertRaisesRegex(ValueError, "include composition"):
            profiles.resolve("Flashforge", "include")

    def test_source_check_refuses_unqualified_library_alias_exclusions(self):
        profiles = catalog({migration.LIBRARY: {
            "global": {"type": "filament", "instantiation": "true"},
        }})
        with self.assertRaisesRegex(ValueError, "alias exclusions"):
            profiles.compatible("Flashforge", "global", "filament", "printer")

    def test_explicit_printer_list_uses_exact_case_and_variant(self):
        profiles = catalog({"Flashforge": {
            "PLA": {"type": "filament", "instantiation": "true", "compatible_printers": ["Model 0.4HF"]},
        }})
        self.assertTrue(profiles.compatible("Flashforge", "PLA", "filament", "Model 0.4HF"))
        self.assertFalse(profiles.compatible("Flashforge", "PLA", "filament", "Model 0.4"))
        self.assertFalse(profiles.compatible("Flashforge", "PLA", "filament", "model 0.4HF"))

    def test_multiple_model_declared_products_do_not_choose_the_first(self):
        profiles = catalog({"Flashforge": {
            "model": {"type": "machine_model", "default_materials": "One;Two"},
            "printer": {"type": "machine", "printer_model": "model"},
            "old": {"type": "filament", "filament_type": ["PLA"]},
            "One": {"type": "filament", "filament_type": ["PLA"], "instantiation": "true", "compatible_printers": ["printer"]},
            "Two": {"type": "filament", "filament_type": ["PLA"], "instantiation": "true", "compatible_printers": ["printer"]},
        }})
        with self.assertRaisesRegex(ValueError, "Expected one"):
            migration.unique_model_material(profiles, "Flashforge", "printer", "old")

    def test_duplicate_json_keys_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            migration.parse_json('{"instantiation":"false","instantiation":"true"}')

    def test_json_field_edits_preserve_unrelated_text_and_literal_gcode(self):
        text = '{\r\n\t"name": "Printer",\r\n\t"machine_start_gcode": "M118 \\"default_print_profile\\"",\r\n\t"default_print_profile": "Wrong"\r\n}\r\n'
        changed = migration.replace_field(text, "default_print_profile", "")
        self.assertEqual(migration.parse_json(changed)["machine_start_gcode"], 'M118 "default_print_profile"')
        self.assertEqual(changed, text.replace('"Wrong"', '""'))
        inserted = migration.replace_field(changed, "default_filament_profile", ["PLA"])
        self.assertEqual(migration.parse_json(inserted)["default_filament_profile"], ["PLA"])
        self.assertTrue(inserted.endswith("\r\n}\r\n"))


class MigrationContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = migration.build_report(migration.ROOT)

    def test_original_denominator_and_source_gate_are_preserved(self):
        report = self.report
        identities = {(row["original"]["vendor"], row["original"]["owner"], row["original"]["field"], row["original"]["name"]) for row in report["rows"]}
        self.assertEqual(len(identities), 119)
        self.assertFalse(report["original_evidence_modified"])
        self.assertFalse(report["original_source_eligibility_changed"])
        self.assertFalse(report["settings_equivalence_claimed"])
        self.assertFalse(report["native_execution_claimed"])

    def test_every_original_default_has_a_reproducible_disposition(self):
        self.assertEqual(self.report["counts"], {
            "adopt_upstream_mapping": 76,
            "align_with_declared_model_material": 8,
            "leave_process_unspecified": 2,
            "remove_incompatible_model_default": 33,
        })
        self.assertEqual(self.report, migration.parse_json(migration.LEDGER.read_bytes()))
        self.assertEqual(self.report["validation"]["invalid_scoped_default_references"], 0)
        self.assertEqual(self.report["validation"]["valid_scoped_default_references"], 125)

    def test_generic_printers_do_not_gain_an_invented_quality_default(self):
        rows = [row for row in self.report["rows"] if row["decision"] == "leave_process_unspecified"]
        self.assertEqual({row["original"]["owner"] for row in rows}, {"MyKlipper 0.2 nozzle", "MyToolChanger 0.2 nozzle"})
        self.assertTrue(all(row["selected_name"] is None for row in rows))
        self.assertEqual(self.report["validation"]["unspecified_process_defaults"], 2)

    def test_a5_commercial_material_change_is_explicit(self):
        rows = [row for row in self.report["rows"] if row.get("old_vendor") != row.get("selected_vendor")]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["selected_name"] == "Flashforge PLA Basic @FF Adventurer A5" for row in rows))
        self.assertTrue(all(row["old_vendor"] == ["Generic"] and row["selected_vendor"] == ["Flashforge"] for row in rows))

    def test_only_default_fields_and_vendor_versions_change(self):
        changes = self.report["changes"]
        self.assertEqual(len(changes), 15)
        for path, fields in changes.items():
            allowed = {"version"} if path in ("resources/profiles/Custom.json", "resources/profiles/Flashforge.json") else {"default_print_profile", "default_filament_profile", "default_materials"}
            self.assertLessEqual(set(fields), allowed)
        self.assertEqual(changes["resources/profiles/Custom.json"]["version"], "02.04.00.10")
        self.assertEqual(changes["resources/profiles/Flashforge.json"]["version"], "02.04.00.15")

    def test_apply_refuses_independent_profile_edits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = "profile.json"
            (root / path).write_text('{"name":"edited","default_print_profile":"old"}')
            with self.assertRaisesRegex(ValueError, "independent profile edits"):
                migration.apply_plan(root, lambda _: b'{"name":"original","default_print_profile":"old"}', {path: {"default_print_profile": "new"}})


if __name__ == "__main__":
    unittest.main()
