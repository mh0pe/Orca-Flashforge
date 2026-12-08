"""Partition, provenance and namespace guards for immutable-tree analysis."""
import copy
import gzip
import importlib.util
import json
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location("tree_migration", Path(__file__).with_name("map_trees.py"))
mapper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mapper)


def entry(letter, mode="100644", kind="blob"):
    return {"mode": mode, "kind": kind, "blob": letter * 40}


class ClassificationContracts(unittest.TestCase):
    def test_exhaustive_valid_identity_triplets_have_one_expected_relation(self):
        a, b, c = entry("a"), entry("b"), entry("c")
        expected = [
            (None, a, None, "target_unchanged_from_base"),
            (None, a, a, "already_identical_to_fork"),
            (None, a, b, "new_path_collision"),
            (a, None, None, "both_absent"),
            (a, None, a, "target_unchanged_from_base"),
            (a, None, b, "fork_deleted_target_modified"),
            (a, b, None, "fork_modified_target_deleted"),
            (a, b, a, "target_unchanged_from_base"),
            (a, b, b, "already_identical_to_fork"),
            (a, b, c, "divergent_modification")]
        for base, fork, target, name in expected:
            with self.subTest(base=base, fork=fork, target=target):
                self.assertEqual(mapper.relation(base, fork, target), name)
        self.assertEqual({case[-1] for case in expected}, set(mapper.RELATIONS))

    def test_unchanged_base_fork_entries_are_not_custom_obligations(self):
        for current in (None, entry("a")):
            with self.assertRaisesRegex(ValueError, "not an original contribution"):
                mapper.relation(current, current, entry("b"))

    def test_same_object_with_executable_mode_difference_is_not_equal(self):
        self.assertEqual(mapper.relation(None, entry("a", "100755"), entry("a")), "new_path_collision")
        self.assertEqual(mapper.relation(entry("a"), None, entry("a", "100755")), "fork_deleted_target_modified")

    def test_symlink_and_gitlink_entries_remain_distinct(self):
        self.assertEqual(mapper.relation(None, entry("a", "120000"), entry("a")), "new_path_collision")
        self.assertEqual(mapper.relation(entry("a"), entry("b", "160000", "commit"), entry("c")),
                         "divergent_modification")
        parsed = mapper.parse_tree(b"160000 commit " + b"b" * 40 + b"\tdeps/module\0")
        self.assertEqual(parsed["deps/module"], entry("b", "160000", "commit"))

    def test_nul_parser_preserves_tabs_newlines_and_nonascii_paths(self):
        name = "folder/with\ttab\nand-\u03bb.txt"
        raw = b"100644 blob " + b"a" * 40 + b"\t" + name.encode() + b"\0"
        self.assertEqual(mapper.parse_tree(raw), {name: entry("a")})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            mapper.parse_tree(raw + raw)

    def test_duplicate_object_correspondences_do_not_prove_renames(self):
        trees = {"base": {"old": entry("a"), "other": entry("a")},
                 "fork": {}, "target": {"new": entry("a"), "copied": entry("a")}}
        objects, _, _ = mapper.indexes(trees)
        hint = mapper.correspondence_hints("old", trees, objects)[0]
        self.assertEqual(hint["other_paths"], ["copied", "new"])
        self.assertTrue(hint["duplicate_identity_ambiguity"])
        self.assertFalse(hint["rename_or_copy_proven"])

    def test_single_exact_correspondence_still_does_not_prove_lineage(self):
        trees = {"base": {"old": entry("a")}, "fork": {}, "target": {"new": entry("a")}}
        objects, _, _ = mapper.indexes(trees)
        hint = mapper.correspondence_hints("old", trees, objects)[0]
        self.assertFalse(hint["duplicate_identity_ambiguity"])
        self.assertFalse(hint["rename_or_copy_proven"])

    def test_directory_replacement_and_file_ancestor_are_explicit(self):
        target = {"folder/file": entry("a"), "parent": entry("b")}
        _, dirs, names = mapper.indexes({"target": target})
        folder = mapper.namespace_hints("folder", target, dirs["target"], names["target"])
        self.assertEqual(folder["target_descendant_leaves"], ["folder/file"])
        child = mapper.namespace_hints("parent/child", target, dirs["target"], names["target"])
        self.assertEqual(child["target_file_ancestors"], [{"path": "parent", "entry": entry("b")}])

    def test_casefold_peer_does_not_replace_exact_path_classification(self):
        target = {"Printer.STL": entry("b")}
        _, dirs, names = mapper.indexes({"target": target})
        hints = mapper.namespace_hints("printer.stl", target, dirs["target"], names["target"])
        self.assertEqual(hints["target_casefold_peers"][0]["path"], "Printer.STL")
        self.assertEqual(mapper.relation(None, entry("a"), target.get("printer.stl")), "target_unchanged_from_base")


class PinnedCorpusContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = mapper.ROOT
        cls.report = mapper.build_report(cls.repo, cls.repo / "tests/flashforge/scope.json",
                                          mapper.HERE / "preflight-input.json.gz")

    def test_scope_matches_independent_git_no_rename_delta(self):
        raw = mapper.git(self.repo, "diff-tree", "--no-commit-id", "--name-status", "-r", "-z",
                         "--no-renames", mapper.PINS["base"], mapper.PINS["fork"])
        fields = raw.rstrip(b"\0").split(b"\0")
        expected = {fields[index + 1].decode("utf-8", "surrogateescape"): fields[index].decode("ascii")
                    for index in range(0, len(fields), 2)}
        actual = {row["path"]: row["original_status"] for row in self.report["rows"]}
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), 7382)

    def test_all_deletions_and_survivors_have_exact_partitions(self):
        counts = self.report["counts"]
        self.assertEqual((counts["deletions"], counts["surviving_original_paths"]), (5869, 1513))
        self.assertEqual(counts["by_original_status"]["D"], {
            "both_absent": 1098, "target_unchanged_from_base": 274, "fork_deleted_target_modified": 4497})
        self.assertEqual(counts["target_relationships"], {
            "target_unchanged_from_base": 970, "already_identical_to_fork": 1, "both_absent": 1098,
            "new_path_collision": 503, "divergent_modification": 252,
            "fork_modified_target_deleted": 61, "fork_deleted_target_modified": 4497})
        self.assertEqual(sum(counts["target_relationships"].values()), 7382)
        self.assertEqual(counts["surviving_by_category"]["printer_profile"], 747)
        self.assertTrue(all(not row["resolution_selected"] for row in self.report["rows"]))

    def test_preflight_scope_join_preserves_outside_rename_context(self):
        self.assertEqual(self.report["counts"]["preflight_paths_in_original_scope"], 5252)
        self.assertEqual(len(self.report["preflight_context_outside_scope"]), 82)
        self.assertEqual(self.report["preflight"]["unmerged_path_count"], 5334)
        self.assertEqual(self.report["counts"]["same_path_preflight_unmerged_by_relationship"]
                         ["target_unchanged_from_base"], 22)
        self.assertFalse(self.report["preflight"]["command_executed_by_this_mapper"])

    def test_tampered_scope_and_preflight_pins_are_rejected(self):
        scope = json.loads((self.repo / "tests/flashforge/scope.json").read_text())
        trees = {role: mapper.parse_tree(mapper.git(self.repo, "ls-tree", "-r", "-z", commit))
                 for role, commit in mapper.PINS.items()}
        bad = copy.deepcopy(scope)
        bad["files"][0]["before"]["mode"] = "100755"
        with self.assertRaisesRegex(ValueError, "scope identity"):
            mapper.validate_scope(bad, trees)
        bad = copy.deepcopy(scope)
        bad["files"].pop()
        with self.assertRaisesRegex(ValueError, "complete base-to-fork"):
            mapper.validate_scope(bad, trees)
        preflight = json.loads(gzip.decompress((mapper.HERE / "preflight-input.json.gz").read_bytes()))
        preflight["upstream"] = mapper.PINS["fork"]
        with self.assertRaisesRegex(ValueError, "pinned target"):
            mapper.validate_preflight(preflight)

    def test_no_refs_index_coverage_or_resolutions_change(self):
        invariants = self.report["invariants"]
        self.assertTrue(invariants["head_refs_and_index_unchanged"])
        self.assertTrue(invariants["scope_and_preflight_bytes_unchanged"])
        self.assertEqual(invariants["execution_coverage_added"], 0)
        self.assertEqual(invariants["renames_or_copies_proven"], 0)
        self.assertEqual(invariants["resolutions_selected"], 0)
        self.assertFalse(invariants["rebase_performed"])
        self.assertEqual(self.report["counts"]["target_casefold_peer_obligations"], 33)
        self.assertEqual(self.report["counts"]["mode_or_kind_change_obligations"], 7)


if __name__ == "__main__":
    unittest.main()
