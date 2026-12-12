import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import migration_ledger as ledger


class MigrationLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document, cls.groups, cls.summary = ledger.build_ledger()
        cls.rows = {row["path"]: row for row in cls.document["rows"]}
        cls.scope = ledger.read_input("original-scope.json.gz")
        cls.original_map = ledger.read_input("original-tree-map.json.gz")

    def test_every_original_obligation_has_exactly_one_row(self):
        original = {row["path"]: row for row in self.scope["files"]}
        self.assertEqual(len(self.document["rows"]), 7382)
        self.assertEqual(set(original), set(self.rows))
        for path, frozen in original.items():
            with self.subTest(path=path):
                row = self.rows[path]
                self.assertEqual(row["original_status"], frozen["status"])
                self.assertEqual(row["category"], frozen["category"])
                self.assertEqual(row["original_entries"]["base"], frozen["before"])
                self.assertEqual(row["original_entries"]["fork"], frozen["after"])

    def test_deletions_are_preserved_without_replaying_vendor_distribution_removal(self):
        deleted = [row for row in self.rows.values() if row["original_status"] == "D"]
        self.assertEqual(len(deleted), 5869)
        self.assertEqual(sum(row["category"] == "printer_profile" for row in deleted), 5807)
        self.assertTrue(all(not row["deletion_replayed"] for row in deleted))
        self.assertEqual(self.rows["src/OrcaSlicer.cpp"]["feature_groups"], ["host_identity", "provider_dispatch"])
        self.assertIsNotNone(self.rows["src/OrcaSlicer.cpp"]["stable_target_entry"])

    def test_all_native_survivors_are_routed_and_unknown_native_is_rejected(self):
        survivors = [row for row in self.rows.values() if row["category"] == "native" and row["original_status"] != "D"]
        self.assertEqual(len(survivors), 271)
        self.assertTrue(all(row["feature_groups"] for row in survivors))
        with self.assertRaisesRegex(ledger.LedgerError, "unclassified native"):
            ledger.route({"path": "src/new_unreviewed.cpp", "category": "native"}, ledger.native_routes())

    def test_old_target_is_not_relabelled_as_new_stable_target(self):
        self.assertEqual(self.document["original_trees"]["target"]["commit"], ledger.OLD_TARGET)
        self.assertEqual(self.document["stable_target"]["commit"], ledger.UPSTREAM)
        self.assertNotEqual(self.document["original_trees"]["target"]["tree"], self.document["stable_target"]["tree"])
        self.assertEqual(self.document["original_trees"]["fork"]["commit"], ledger.ORIGINAL)
        self.assertFalse(self.document["new_merge_preflight_performed"])

    def test_original_gate_remains_incomplete_at_its_original_thresholds(self):
        snapshot = self.document["original_assessment"]
        self.assertEqual(snapshot["status"], "incomplete")
        self.assertFalse(snapshot["eligible_for_rebase"])
        self.assertEqual(snapshot["required_changed_line_percent"], 100)
        self.assertEqual(snapshot["required_changed_branch_percent"], 100)
        self.assertEqual(set(snapshot["required_platforms"]), {"linux", "windows", "macos"})
        self.assertTrue(snapshot["blocking_reasons"])
        self.assertFalse(self.document["original_gate_changed"])
        self.assertFalse(self.document["original_execution_gate_discharged"])

    def test_mixed_native_files_keep_all_named_behavior_obligations(self):
        self.assertEqual(set(self.rows["src/libslic3r/GCode.cpp"]["feature_groups"]),
                         {"gcode_metadata", "object_exclusion", "cut_placeholders", "preview_volume"})
        self.assertIn("model_import", self.rows["src/slic3r/GUI/Plater.cpp"]["feature_groups"])
        self.assertIn("fleet_jobs", self.rows["src/slic3r/GUI/Plater.cpp"]["feature_groups"])
        self.assertIn("saved_devices", self.rows["src/slic3r/GUI/GUI_App.cpp"]["feature_groups"])
        self.assertIn("cloud_account", self.rows["src/slic3r/GUI/GUI_App.cpp"]["feature_groups"])

    def test_source_and_implementation_presence_do_not_claim_full_parity(self):
        self.assertFalse(self.document["migration_fully_qualified"])
        self.assertTrue(all(not row["original_obligation_discharged"] for row in self.rows.values()))
        self.assertTrue(all(not row["execution_parity_claimed"] for row in self.rows.values()))
        for group in self.groups.values():
            self.assertFalse(group["original_execution_credit"])
            self.assertFalse(group["full_feature_parity_claimed"])
            self.assertTrue(group["remaining_qualification"])

    def test_exact_dependency_exclusions_keep_import_integration(self):
        payloads = [row for row in self.rows.values() if "import_dependencies" in row["feature_groups"]]
        self.assertEqual(len(payloads), 5)
        self.assertTrue(all("model_import" in row["feature_groups"] for row in payloads))
        self.assertEqual(set(row["path"] for row in payloads), set(self.scope["verified_dependency_files"]))

    def test_outside_scope_context_stays_outside_denominator(self):
        context = self.document["preflight_context_outside_original_scope"]
        self.assertEqual(len(context), 82)
        self.assertTrue(set(item["path"] for item in context).isdisjoint(self.rows))
        self.assertTrue(all(not item["in_original_obligation_denominator"] for item in context))
        frozen = {item["path"]: item for item in self.original_map["preflight_context_outside_scope"]}
        for item in context:
            self.assertEqual(item["entries"], frozen[item["path"]]["entries"])

    def test_original_namespace_and_correspondence_hints_are_not_erased(self):
        for original in self.original_map["rows"]:
            row = self.rows[original["path"]]
            self.assertEqual(row["old_namespace_hints"], original["namespace_hints"])
            self.assertEqual(row["old_correspondence_hints"], original["rename_copy_correspondence_hints"])
            self.assertEqual(row["old_preflight_unmerged"], original["same_path_preflight_unmerged"])
            self.assertEqual(row["old_decision_dependencies"], original["additional_decision_dependencies"])

    def test_mode_differences_are_not_identical_payloads(self):
        base = {"kind": "blob", "mode": "100644", "blob": "a" * 40}
        fork = dict(base, mode="100755")
        target = dict(base)
        self.assertEqual(ledger.relationship(base, fork, target), "target_unchanged_from_base")
        self.assertEqual(ledger.relationship(base, fork, fork), "already_identical_to_fork")

    def test_casefold_peers_do_not_replace_exact_path_identity(self):
        for row in self.rows.values():
            self.assertNotIn(row["path"], row["stable_casefold_peers"])
            for peer in row["stable_casefold_peers"]:
                self.assertEqual(peer.casefold(), row["path"].casefold())
                self.assertNotEqual(peer, row["path"])
        self.assertGreater(sum(bool(row["stable_casefold_peers"]) for row in self.rows.values()), 0)

    def test_profile_destinations_distinguish_vendor_from_distribution(self):
        self.assertEqual(self.rows["resources/profiles/Flashforge.json"]["feature_groups"], ["flashforge_profiles"])
        self.assertEqual(self.rows["resources/profiles/BBL.json"]["feature_groups"], ["other_profiles"])
        self.assertIn("119", self.groups["flashforge_profiles"]["remaining_qualification"][0])

    def test_frozen_inputs_reject_changed_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "inputs").mkdir()
            (root / "inputs" / "original-baseline.json").write_text("{}\n", encoding="utf-8")
            with patch.object(ledger, "HERE", root):
                with self.assertRaisesRegex(ledger.LedgerError, "frozen input changed"):
                    ledger.read_input("original-baseline.json")

    def test_regeneration_matches_committed_canonical_outputs(self):
        self.assertEqual(gzip.decompress((ledger.HERE / "path-decisions.json.gz").read_bytes()),
                         ledger.json_bytes(self.document))
        self.assertEqual((ledger.HERE / "feature-contracts.json").read_bytes(), ledger.json_bytes(self.groups))
        self.assertEqual((ledger.HERE / "migration-summary.json").read_bytes(), ledger.json_bytes(self.summary))
        self.assertEqual(gzip.decompress(ledger.compressed(self.document)), ledger.json_bytes(self.document))

    def test_all_source_presence_evidence_has_pinned_tree_identity(self):
        for group in self.groups.values():
            self.assertEqual(set(group["upstream_source_identities"]), set(group["upstream_evidence_paths"]))
            for entry in group["upstream_source_identities"].values():
                self.assertEqual(len(entry["blob"]), 40)
                self.assertIn(entry["mode"], {"100644", "100755", "120000"})
                self.assertEqual(entry["kind"], "blob")


if __name__ == "__main__":
    unittest.main()
