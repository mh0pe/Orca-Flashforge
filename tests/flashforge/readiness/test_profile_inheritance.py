"""Regression cases for actual preset inheritance in the shipped CI checker."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "orca_extra_profile_check", ROOT / "scripts/orca_extra_profile_check.py")
checker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checker)


class ProfileInheritanceTests(unittest.TestCase):
    def run_profiles(self, *profiles):
        with tempfile.TemporaryDirectory() as d:
            for i, profile in enumerate(profiles):
                value = profile if isinstance(profile, str) else json.dumps(profile)
                Path(d, f"{i}.json").write_text(value, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                return checker.check_filament_compatible_printers(d)

    def base(self, **changes):
        return {"name": "generic", "instantiation": "false",
                "compatible_printers": ["Printer A"], **changes}

    def child(self, **changes):
        return {"name": "PLA", "instantiation": "true",
                "inherits": "generic", **changes}

    def test_sparse_child_inherits_compatibility(self):
        self.assertEqual(self.run_profiles(self.base(), self.child()), 0)

    def test_multilevel_chain_and_filename_order(self):
        child = self.child(inherits="middle")
        middle = {"name": "middle", "inherits": "generic"}
        self.assertEqual(self.run_profiles(child, middle, self.base()), 0)

    def test_explicit_empty_child_does_not_fall_back(self):
        self.assertEqual(self.run_profiles(self.base(), self.child(compatible_printers=[])), 1)

    def test_valid_child_override(self):
        self.assertEqual(self.run_profiles(self.base(), self.child(compatible_printers=["Printer B"])), 0)

    def test_unknown_parent_even_with_child_value(self):
        self.assertEqual(self.run_profiles(self.child(compatible_printers=["Printer B"])), 1)

    def test_self_cycle(self):
        self.assertEqual(self.run_profiles(self.child(inherits="PLA")), 1)

    def test_indirect_cycle_even_with_value(self):
        self.assertEqual(self.run_profiles(self.base(inherits="PLA"), self.child()), 1)

    def test_duplicate_profile_name(self):
        self.assertEqual(self.run_profiles(self.base(), self.base(), self.child()), 1)

    def test_duplicate_json_member(self):
        bad = '{"name":"PLA","name":"other"}'
        self.assertEqual(self.run_profiles(bad), 1)

    def test_invalid_json(self):
        self.assertEqual(self.run_profiles('{'), 1)

    def test_invalid_name_and_document(self):
        self.assertEqual(self.run_profiles([], {"name": 1}, {"name": ""}), 3)

    def test_explicit_empty_parent_is_rejected_like_native_loader(self):
        self.assertEqual(self.run_profiles(self.child(inherits="", compatible_printers=["Printer A"])), 1)

    def test_invalid_parent_type(self):
        self.assertEqual(self.run_profiles(self.child(inherits=["generic"])), 1)

    def test_invalid_compatibility_values(self):
        for value in [None, "Printer A", [""], ["   "], [1]]:
            with self.subTest(value=value):
                self.assertEqual(self.run_profiles(self.base(), self.child(compatible_printers=value)), 1)

    def test_missing_compatibility(self):
        base = self.base()
        del base["compatible_printers"]
        self.assertEqual(self.run_profiles(base, self.child()), 1)

    def test_noninstantiable_template_requires_no_compatibility(self):
        self.assertEqual(self.run_profiles({"name": "template", "instantiation": "false"}), 0)

    def test_utf8_names_and_valid_string_flag(self):
        base = self.base(name="通用")
        child = self.child(name="材料", inherits="通用", instantiation="true")
        self.assertEqual(self.run_profiles(child, base), 0)

    def test_nonstring_instantiation_is_rejected(self):
        for flag in [True, False, None, 0, 1, 1.0, [], {}, ["true"]]:
            with self.subTest(flag=flag):
                self.assertEqual(self.run_profiles(self.base(), self.child(instantiation=flag)), 1)

    def test_nonexact_string_instantiation_is_rejected(self):
        for flag in ["TRUE", "True", "FALSE", "False", "fAlSe", " true", "false ", "", "1"]:
            with self.subTest(flag=flag):
                self.assertEqual(self.run_profiles(self.base(), self.child(instantiation=flag)), 1)

    def test_invalid_template_flag_cannot_skip_validation(self):
        for flag in [False, "FALSE", 0, None]:
            with self.subTest(flag=flag):
                self.assertEqual(self.run_profiles(self.base(instantiation=flag)), 1)

    def test_invalid_global_library_flag_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            local = root / "Vendor" / "filament"
            library = root / "OrcaFilamentLibrary" / "filament"
            local.mkdir(parents=True)
            library.mkdir(parents=True)
            (local / "local.json").write_text(json.dumps(self.base()), encoding="utf-8")
            for flag in [True, False, "TRUE", "FALSE"]:
                with self.subTest(flag=flag):
                    (library / "global.json").write_text(json.dumps(self.base(instantiation=flag)), encoding="utf-8")
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(checker.check_filament_compatible_printers(local), 1)

    def test_global_library_fallback(self):
        local = {"PLA": (None, self.child(inherits="system"))}
        base = {"system": (None, self.base(name="system"))}
        self.assertEqual(checker.inherited_profile_value(
            local, "PLA", "compatible_printers", base), ["Printer A"])

    def test_global_library_chain_does_not_reenter_vendor_scope(self):
        local = {
            "PLA": (None, self.child(inherits="system")),
            "generic": (None, self.base(compatible_printers=["vendor-only"]))}
        base = {
            "system": (None, {"name": "system", "inherits": "generic"}),
            "generic": (None, self.base(compatible_printers=["global"]))}
        self.assertEqual(checker.inherited_profile_value(
            local, "PLA", "compatible_printers", base), ["global"])

    def test_local_parent_precedes_global_parent(self):
        local = {"PLA": (None, self.child()), "generic": (None, self.base())}
        base = {"generic": (None, self.base(compatible_printers=["global"]))}
        self.assertEqual(checker.inherited_profile_value(
            local, "PLA", "compatible_printers", base), ["Printer A"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
