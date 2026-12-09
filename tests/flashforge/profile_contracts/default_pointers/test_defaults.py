"""Reject unsafe equivalence shortcuts and verify the complete current corpus."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location("default_census", Path(__file__).with_name("audit_defaults.py"))
census = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(census)


class EquivalenceGuardTests(unittest.TestCase):
    def test_identity_fields_do_not_hide_print_settings(self):
        actual = census.settings({"name": "other", "print_settings_id": "other",
            "is_custom_defined": "0", "compatible_printers": ["new machine"],
            "layer_height": "0.3", "filament_type": ["PLA"],
            "filament_start_gcode": ["G92 E0"]})
        self.assertEqual(actual, {"layer_height": "0.3", "filament_type": ["PLA"],
                                  "filament_start_gcode": ["G92 E0"]})

    def test_missing_value_is_distinct_from_explicit_null(self):
        result = census.differences({}, {"option": None})
        self.assertEqual(len(result), 1)
        self.assertFalse(result[0]["before_present"])
        self.assertTrue(result[0]["after_present"])

    def test_json_boolean_does_not_equal_numeric_one(self):
        self.assertEqual(len(census.differences({"option": True}, {"option": 1})), 1)
        self.assertEqual(len(census.differences({"option": "1"}, {"option": 1})), 1)

    def test_explicit_nozzle_variant_requires_complete_name(self):
        doc = {"compatible_printers": ["Model 0.4 HF nozzle"]}
        self.assertEqual(census.compatible(doc, "Model 0.4 nozzle"), "incompatible-list")
        self.assertEqual(census.compatible(doc, "Model 0.4 HF nozzle"), "explicit-member")

    def test_empty_list_with_expression_is_not_unrestricted(self):
        self.assertEqual(census.compatible({"compatible_printers": [],
            "compatible_printers_condition": "false"}, "Model"), "expression-not-evaluated")
        self.assertEqual(census.compatible({"compatible_printers": []}, "Model"), "unrestricted-list")

    def test_equal_settings_and_shared_id_do_not_choose_product(self):
        choices = [{"name": name, "same_filament_id": True} for name in ["PLA Basic", "HS PLA"]]
        self.assertEqual(census.classify("filament", choices), "ambiguous-equal-settings-products")
        self.assertEqual(census.classify("filament", choices[:1]), "material-identity-requires-evidence")

    def test_equal_process_settings_still_require_matching_class_and_height(self):
        self.assertEqual(census.classify("process", [{"same_class_and_layer_height": False}]),
                         "process-class-or-layer-height-differs")

    def test_equal_process_settings_do_not_cross_original_nozzle_variant(self):
        self.assertEqual(census.classify("process", [{"same_class_and_layer_height": True,
            "same_nozzle_variant_as_old_default": False}]), "process-nozzle-variant-differs")


class BundledDefaultWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = census.build_report(census.ROOT)

    def test_complete_54_reference_census_has_no_safe_pointer_replacement(self):
        counts = self.report["counts"]
        self.assertEqual((counts["process_references"], counts["filament_references"]), (22, 32))
        self.assertEqual(counts["classifications"], {
            "no-equal-settings-candidate": 47, "ambiguous-equal-settings-products": 7})
        self.assertEqual(counts["unique_settings_preserving_process_candidates"], 0)
        self.assertEqual(self.report["dormant_profiles"], 40)
        self.assertEqual(self.report["custom_scope_paths"], 747)

    def test_every_unequal_candidate_has_explicit_print_option_difference(self):
        unequal = 0
        for row in self.report["rows"]:
            self.assertEqual(row["candidate_eligibility"].get("expression-not-evaluated", 0), 0)
            for candidate in row["candidates"]:
                if not candidate["different_settings_count"]:
                    continue
                unequal += 1
                self.assertTrue(candidate["concrete_configdef_witnesses"],
                                (row["machine_name"], candidate["name"]))
                for witness in candidate["concrete_configdef_witnesses"]:
                    self.assertTrue(witness["before_present"] and witness["after_present"])
                    self.assertNotEqual(witness["before"], witness["after"])
        self.assertEqual(unequal, 1638)

    def test_ambiguous_product_names_are_independent_explicit_oracles(self):
        base = {"Flashforge " + name for name in ["HS PLA", "PLA Basic", "PLA Color Change",
            "PLA Galaxy", "PLA Luminous", "PLA Metal", "PLA Pro", "PLA Sparkle"]}
        expected = {f"Flashforge Adventurer {model} {diameter} Nozzle": base
                    for model in ["5M", "5M Pro"] for diameter in ["0.4", "0.6", "0.8"]}
        expected["Flashforge Guider 3 Ultra 0.4 Nozzle"] = {
            name + " @G3U" for name in base | {"Flashforge PLA Matte", "Flashforge PLA Silk"}}
        actual = {}
        for row in self.report["rows"]:
            if row["classification"] != "ambiguous-equal-settings-products":
                continue
            selected = [c for c in row["candidates"] if not c["different_settings_count"]]
            actual[row["machine_name"]] = {c["name"] for c in selected}
            self.assertTrue(all(c["same_filament_id"] and c["descends_from_old_default"] for c in selected))
        self.assertEqual(actual, expected)

    def test_same_standard_label_can_still_change_overlap_and_top_wall(self):
        row = next(r for r in self.report["rows"]
                   if r["kind"] == "process" and r["machine_name"] == "Flashforge Adventurer A5 0.25 nozzle")
        candidate = next(c for c in row["candidates"] if c["same_class_and_layer_height"])
        diffs = {d["key"]: (d["before"], d["after"]) for d in candidate["all_setting_differences"]}
        self.assertEqual(diffs["infill_wall_overlap"], ("50%", "15%"))
        self.assertEqual(diffs["only_one_wall_top"], ("0", "1"))
        self.assertEqual(candidate["different_settings_count"], 3)


if __name__ == "__main__":
    unittest.main()
