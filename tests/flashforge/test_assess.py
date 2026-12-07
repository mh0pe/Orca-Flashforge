#!/usr/bin/env python3
"""Adversarial checks for the coverage gate, using a real small GCC execution.

The temporary repository, executable and profiles are test inputs to the gate,
not FlashForge coverage. Some tests deliberately alter and rehash synthetic
report metadata to test aggregation rules; those records are never published
as application evidence. No production file is modified.
"""
from __future__ import annotations
import contextlib
import copy
import gzip
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("flashforge_assess",HERE/"assess.py")
assess=importlib.util.module_from_spec(spec)
spec.loader.exec_module(assess)


@unittest.skipUnless(all(shutil.which(command) for command in ("g++","gcov","git")),
                     "The gate fixture requires a real GCC/gcov/Git toolchain")
class EvidenceGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage=tempfile.TemporaryDirectory(prefix="flashforge-assess-fixture-")
        cls.template=Path(cls.storage.name)/"repository"
        (cls.template/"src").mkdir(parents=True)
        (cls.template/"tests").mkdir()
        (cls.template/"src/logic.cpp").write_text(
            '#include <stdexcept>\n'
            'int decision(int value) {\n'
            '    if (value == 1) return 10;\n'
            '    throw std::runtime_error("other value");\n'
            '}\n'
            'int wrapper(int value) {\n'
            '    try { return decision(value); }\n'
            '    catch (const std::runtime_error &) { return 30; }\n'
            '}\n')
        (cls.template/"src/unmeasured.cpp").write_text('int unmeasured(int value) { return value + 1; }\n')
        (cls.template/"tests/probe.cpp").write_text(
            'int wrapper(int);\n'
            'int main(int argc, char **) { return wrapper(argc) == (argc == 1 ? 10 : 30) ? 0 : 1; }\n')
        def run(command,cwd=cls.template):
            subprocess.run(command,cwd=cwd,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        run(["git","init","--quiet"])
        run(["git","add","src","tests"])
        run(["git","-c","user.name=Coverage gate fixture","-c","user.email=fixture@example.invalid",
             "commit","--quiet","-m","Temporary frozen source for gate checks"])
        commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=cls.template,text=True).strip()
        cls.baseline={**assess.BASELINE,"fork_commit":commit}
        build=cls.template/"build/evidence";build.mkdir(parents=True)
        run(["g++","-std=c++17","-O0","--coverage","-fprofile-abs-path","-c",
             str(cls.template/"src/logic.cpp"),"-o",str(build/"logic.o")])
        run(["g++","-std=c++17","-O0","-c",str(cls.template/"tests/probe.cpp"),"-o",str(build/"probe.o")])
        run(["g++","--coverage",str(build/"logic.o"),str(build/"probe.o"),"-o",str(build/"probe")])
        run([str(build/"probe")])
        run(["gcov","--json-format","--branch-probabilities","--branch-counts",str(build/"logic.o")],build)
        cls.original={
            "status":"passed","source_commit":commit,"platform":sys.platform,
            "production_source_sha256":{p:assess.digest(cls.template/p) for p in ("src/logic.cpp","src/unmeasured.cpp")},
            "fixture_sha256":{"tests/probe.cpp":assess.digest(cls.template/"tests/probe.cpp")},
            "binary":str(build/"probe"),"binary_sha256":assess.digest(build/"probe"),
            "artifact_sha256":{p:assess.digest(build/p) for p in ("logic.gcno","logic.gcda","logic.gcov.json.gz","probe")},
            "cases_passed":1,"assertions_passed":1,"mutations":[],"coverage_exclusions":[]}
        (build/"results.json").write_text(json.dumps(cls.original))
        cls.scope={"baseline":cls.baseline,"files":[
            {"path":p,"category":"native","status":"M","implementation_provenance":{"kind":"custom_or_unresolved_candidate"},
             "source_sha256":assess.digest(cls.template/p),"source_lines":len((cls.template/p).read_text().splitlines()),
             "changed_line_ranges":[[1,len((cls.template/p).read_text().splitlines())]],"deletion_only_hunks":[]}
            for p in ("src/logic.cpp","src/unmeasured.cpp")]}

    @classmethod
    def tearDownClass(cls):cls.storage.cleanup()

    def setUp(self):
        storage=tempfile.TemporaryDirectory(prefix="flashforge-assess-check-")
        self.addCleanup(storage.cleanup)
        self.root=Path(storage.name)/"relocated-repository"
        shutil.copytree(self.template,self.root)
        self.build=self.root/"build/evidence"
        self.data=copy.deepcopy(self.original)
        self.scope_path=self.root/"scope.json";self.scope_path.write_text(json.dumps(self.scope))
        patch=mock.patch.multiple(assess,ROOT=self.root,BASELINE=self.baseline)
        patch.start();self.addCleanup(patch.stop)

    def save(self,data=None,folder=None):
        (folder or self.build).joinpath("results.json").write_text(json.dumps(data or self.data))

    def validate(self):
        self.save()
        return assess.validate_run("fixture",self.build)

    def aggregate(self,runs=None,require_complete=False):
        self.save()
        output=self.root/"assessment.json"
        argv=[str(HERE/"assess.py"),"--scope",str(self.scope_path),"--output",str(output)]
        for name,folder in runs or [("fixture",self.build)]:argv.extend(["--run",name+"="+str(folder)])
        if require_complete:argv.append("--require-complete")
        with mock.patch.object(sys,"argv",argv),contextlib.redirect_stdout(io.StringIO()):result=assess.main()
        return result,json.loads(output.read_text())

    def raw(self,folder=None):
        return json.loads(gzip.decompress(((folder or self.build)/"logic.gcov.json.gz").read_bytes()))

    def write_raw(self,raw,data=None,folder=None,name="logic.gcov.json.gz"):
        folder=folder or self.build;data=self.data if data is None else data
        path=folder/name;path.write_bytes(gzip.compress(json.dumps(raw).encode(),mtime=0))
        data["artifact_sha256"][name]=assess.digest(path)

    def exact_fixture(self,suite="login_controls",completed=1):
        """Synthetic log/schema inputs around the real small GCC gate fixture.

        The control artifact and logs are deliberately fabricated parser inputs;
        they are never executed or presented as application coverage evidence.
        """
        shutil.rmtree(self.build/"mutants",ignore_errors=True)
        self.data=copy.deepcopy(self.original)
        del self.data["mutations"]
        self.recorded_root="/content/recorded-suite/evidence"
        self.data.update(suite=suite,verification_complete=True,mutation_checks_skipped=False,
                         cases_passed=2,assertions_passed=3,binary=self.recorded_root+"/probe")
        positive=(self.data["binary"]+"\nCASE first_case\nCASE second_case\n"
                  +f"PASS {suite} cases=2 assertions=3\n")
        self.bind_exact_log("run.log",positive)
        folder=self.build/"mutants/control";folder.mkdir(parents=True)
        source=folder/"logic.cpp"
        source.write_text((self.root/"src/logic.cpp").read_text().replace("return 10;","return 11;"))
        binary=folder/"probe"
        binary.write_bytes((self.build/"probe").read_bytes()+b"\nsynthetic control metadata fixture\n")
        record={"name":"control","status":"rejected_by_exact_assertion","instrumented":False,
                "expected_assertion":"actual == expected","completed_cases_before_rejection":completed,
                "reason":f"FAIL {suite}: 42: actual == expected"}
        for field,path in (("source",source),("binary",binary)):
            relative=str(path.relative_to(self.build))
            record[field]=self.recorded_root+"/"+relative
            record[field+"_sha256"]=assess.digest(path)
            self.data["artifact_sha256"][relative]=assess.digest(path)
        self.data["mutation_controls"]=[record]
        self.bind_exact_log("mutants/control/run.log",record["binary"]+"\n"+
            "".join("CASE "+name+"\n" for name in ["first_case","second_case"][:completed])+record["reason"]+"\n")
        return record

    def bind_exact_log(self,relative,contents):
        path=self.build/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(contents)
        self.data["artifact_sha256"][relative]=assess.digest(path)
        if relative.startswith("mutants/"):
            mutation=self.data["mutation_controls"][0]
            mutation["run_log"]=self.recorded_root+"/"+relative
            mutation["run_log_sha256"]=assess.digest(path)

    def test_real_evidence_accepts_explicit_source_fixture_and_counts(self):
        _,raw,sources,record=self.validate()
        self.assertEqual(len(raw),1)
        self.assertEqual(set(sources),{"src/logic.cpp","src/unmeasured.cpp"})
        self.assertEqual((record["cases"],record["assertions"]),(1,1))
        self.assertEqual(record["current_fixture_changes"],[])
        self.assertEqual(record["executed_binaries"][0]["path"],"probe")

    def test_all_observed_source_and_fixture_map_names_are_bound(self):
        for source_key in ("production_files_sha256","production_source_sha256","source_sha256"):
            for fixture_key in ("fixture_files_sha256","fixture_sha256","test_sha256"):
                with self.subTest(source_key=source_key,fixture_key=fixture_key):
                    self.data=copy.deepcopy(self.original)
                    self.data[source_key]=self.data.pop("production_source_sha256")
                    self.data[fixture_key]=self.data.pop("fixture_sha256")
                    self.assertEqual(self.validate()[3]["current_fixture_changes"],[])

    def test_explicit_incomplete_verification_receives_no_coverage(self):
        for value in (False,None,0,1,"true",{}):
            with self.subTest(value=value):
                self.data=copy.deepcopy(self.original)
                self.data["verification_complete"]=value
                with self.assertRaisesRegex(ValueError,"explicit verification is incomplete or invalid"):
                    self.validate()
        self.data["verification_complete"]=False
        code,report=self.aggregate(require_complete=True)
        self.assertEqual(code,2)
        self.assertEqual(report["runs"],[])
        self.assertEqual(report["native"]["measured_files"],0)

    def test_explicit_skipped_or_invalid_mutation_flags_are_rejected(self):
        for value in (True,None,0,1,"false",[]):
            with self.subTest(value=value):
                self.data=copy.deepcopy(self.original)
                self.data["verification_complete"]=True
                self.data["mutation_checks_skipped"]=value
                with self.assertRaisesRegex(ValueError,"mutation checks were skipped or have an invalid completion flag"):
                    self.validate()

    def test_explicit_completed_verification_preserves_valid_evidence(self):
        self.data["verification_complete"]=True
        self.data["mutation_checks_skipped"]=False
        self.assertEqual(self.validate()[3]["status"],"passed")

    def test_missing_platform_is_rejected_and_receives_no_coverage(self):
        del self.data["platform"]
        with self.assertRaisesRegex(ValueError,"platform is missing"):self.validate()
        code,report=self.aggregate(require_complete=True)
        self.assertEqual(code,2)
        self.assertEqual(report["runs"],[])
        self.assertEqual(report["native"]["measured_files"],0)
        self.assertEqual(set(report["required_platforms_missing"]),set(self.baseline["required_platforms"]))

    def test_unknown_platform_is_rejected(self):
        self.data["platform"]="guess"
        with self.assertRaisesRegex(ValueError,"platform is missing or unsupported"):self.validate()

    def test_conflicting_explicit_source_commit_fields_are_rejected(self):
        self.data["fork_commit"]="0"*40
        with self.assertRaisesRegex(ValueError,"different frozen source pin"):self.validate()

    def test_current_source_tamper_is_rejected(self):
        path=self.root/"src/logic.cpp";path.write_text(path.read_text()+"// modified\n")
        with self.assertRaisesRegex(ValueError,"original source bytes changed"):self.validate()

    def test_updated_hash_cannot_hide_source_divergence_from_git(self):
        path=self.root/"src/logic.cpp";path.write_text(path.read_text()+"// modified\n")
        self.data["production_source_sha256"]["src/logic.cpp"]=assess.digest(path)
        with self.assertRaisesRegex(ValueError,"frozen Git blob"):self.validate()

    def test_raw_notes_profile_and_binary_tampering_are_all_rejected(self):
        for name in ("logic.gcov.json.gz","logic.gcno","logic.gcda","probe"):
            with self.subTest(artifact=name):
                path=self.build/name;original=path.read_bytes();path.write_bytes(original+b"altered")
                try:
                    with self.assertRaisesRegex(ValueError,"artifact changed"):self.validate()
                finally:path.write_bytes(original)

    def test_each_raw_object_requires_its_own_hash_bound_notes_and_profile(self):
        for suffix in (".gcno",".gcda"):
            with self.subTest(suffix=suffix):
                self.data=copy.deepcopy(self.original)
                del self.data["artifact_sha256"]["logic"+suffix]
                other=self.build/("unrelated"+suffix);other.write_bytes(b"not a profile for logic")
                self.data["artifact_sha256"][other.name]=assess.digest(other)
                with self.assertRaisesRegex(ValueError,"lacks unique hash-bound"):self.validate()

    def test_conflicting_artifact_maps_do_not_overwrite_each_other(self):
        self.data["raw_coverage_artifacts_sha256"]={"logic.gcda":"0"*64}
        with self.assertRaisesRegex(ValueError,"Conflicting hash bindings"):self.validate()

    def test_conflicting_source_maps_do_not_overwrite_each_other(self):
        self.data["source_sha256"]={"src/logic.cpp":"0"*64}
        with self.assertRaisesRegex(ValueError,"Conflicting hash bindings"):self.validate()

    def test_remote_source_and_binary_relocate_only_to_bound_local_files(self):
        raw=self.raw();raw["current_working_directory"]="/remote/checkout"
        for source in raw["files"]:
            source["file"]=source["file"].replace(str(self.template),"/remote/checkout")
        raw["data_file"]="/remote/output/logic.o";self.write_raw(raw)
        self.data["binary"]="/remote/output/probe"
        _,report=self.aggregate()
        self.assertEqual(report["invalid_evidence"],[])
        self.assertEqual(report["native"]["measured_files"],1)
        self.assertEqual(report["runs"][0]["executed_binaries"][0]["path"],"probe")

    def test_unbound_remote_source_receives_no_credit(self):
        del self.data["production_source_sha256"]["src/logic.cpp"]
        _,report=self.aggregate()
        self.assertEqual(report["native"]["measured_files"],0)
        self.assertIn("linux",report["required_platforms_missing"])

    def test_windows_recorded_paths_relocate_without_assuming_linux(self):
        self.data["platform"]="win32"
        self.data["production_source_sha256"]={p.replace("/","\\"):h for p,h in self.data["production_source_sha256"].items()}
        self.data["fixture_sha256"]={p.replace("/","\\"):h for p,h in self.data["fixture_sha256"].items()}
        raw=self.raw();raw["current_working_directory"]="C:\\remote\\checkout"
        for source in raw["files"]:
            if source["file"].endswith("/src/logic.cpp"):source["file"]="C:\\remote\\checkout\\src\\logic.cpp"
        raw["data_file"]="C:\\remote\\output\\logic.o";self.write_raw(raw)
        self.data["binary"]="C:\\remote\\output\\probe"
        # This is a synthetic path-normalization input, not Windows execution.
        _,_,sources,record=self.validate()
        self.assertEqual(record["platform"],"windows")
        self.assertIn("src/logic.cpp",sources)
        self.assertEqual(record["current_fixture_changes"],[])

    def test_matching_remote_basename_alone_receives_no_credit(self):
        raw=self.raw()
        for source in raw["files"]:
            if source["file"].endswith("/src/logic.cpp"):source["file"]="/elsewhere/other/logic.cpp"
        self.write_raw(raw)
        _,report=self.aggregate()
        self.assertEqual(report["native"]["measured_files"],0)

    def test_relative_external_gcov_include_labels_are_not_filesystem_access(self):
        raw=self.raw();raw["files"].append({"file":"../dependencies/header.hpp","lines":[],"functions":[]})
        self.write_raw(raw)
        _,report=self.aggregate()
        self.assertEqual(report["invalid_evidence"],[])
        self.assertEqual(report["native"]["measured_files"],1)

    def test_remote_binary_still_requires_its_exact_hash(self):
        self.data["binary"]="/remote/output/probe"
        self.data["binary_sha256"]="f"*64
        with self.assertRaisesRegex(ValueError,"Executed binary changed"):self.validate()

    def test_binary_path_without_hash_is_rejected(self):
        del self.data["binary_sha256"]
        with self.assertRaisesRegex(ValueError,"path has no SHA256"):self.validate()

    def test_binary_hash_without_path_or_artifact_binding_is_rejected(self):
        del self.data["binary"];del self.data["artifact_sha256"]["probe"]
        with self.assertRaisesRegex(ValueError,"no unique artifact path"):self.validate()

    def test_native_binary_maps_validate_every_executable(self):
        second=self.build/"second-probe";shutil.copyfile(self.build/"probe",second)
        del self.data["binary"]
        self.data["binary_sha256"]={"probe":self.original["binary_sha256"],"second-probe":assess.digest(second)}
        self.assertEqual(len(self.validate()[3]["executed_binaries"]),2)
        second.write_bytes(second.read_bytes()+b"modified")
        with self.assertRaisesRegex(ValueError,"Executed binary changed"):self.validate()

    def test_native_binaries_and_link_command_schemas_remain_bound(self):
        for schema in ("native_binaries","link_command"):
            with self.subTest(schema=schema):
                self.data=copy.deepcopy(self.original)
                del self.data["binary"];del self.data["binary_sha256"]
                if schema=="native_binaries":
                    self.data[schema]={"algorithm":{"path":"/remote/probe","sha256":self.original["binary_sha256"]}}
                else:self.data[schema]=["g++","-o","/remote/probe"]
                self.assertEqual(self.validate()[3]["executed_binaries"][0]["path"],"probe")

    def test_bundle_path_escape_is_rejected(self):
        self.data["artifact_sha256"]["../outside"]="0"*64
        with self.assertRaisesRegex(ValueError,"parent traversal"):self.validate()

    def test_remote_binary_parent_traversal_is_rejected(self):
        self.data["binary"]="/remote/../probe"
        with self.assertRaisesRegex(ValueError,"parent traversal"):self.validate()

    def test_artifact_symlink_cannot_escape_the_evidence_bundle(self):
        outside=self.root/"outside.bin";outside.write_bytes(b"outside evidence")
        (self.build/"escaped").symlink_to(outside)
        self.data["artifact_sha256"]["escaped"]=assess.digest(outside)
        with self.assertRaisesRegex(ValueError,"escapes its root"):self.validate()

    def test_fixture_hash_maps_block_current_tree_claims_when_changed(self):
        path=self.root/"tests/probe.cpp";path.write_text(path.read_text()+"// fixture changed\n")
        _,report=self.aggregate()
        self.assertEqual(report["runs"][0]["current_fixture_changes"],["tests/probe.cpp"])
        self.assertIn("Current fixture code differs from a saved passing run",report["blocking_reasons"])

    def test_pathless_fixture_hashes_remain_explicitly_unresolved(self):
        del self.data["fixture_sha256"]
        self.data["test_sha256"]=self.original["fixture_sha256"]["tests/probe.cpp"]
        _,report=self.aggregate()
        self.assertTrue(report["runs"][0]["unresolved_fixture_bindings"])
        self.assertIn("Fixture hashes lack explicit source paths",report["blocking_reasons"])

    def test_missing_raw_compiler_version_is_rejected(self):
        raw=self.raw();del raw["gcc_version"];self.write_raw(raw)
        with self.assertRaisesRegex(ValueError,"no GCC version"):self.validate()

    def test_later_invalid_raw_record_cannot_leave_partial_credit(self):
        raw=self.raw();raw["files"][0]["lines"][0]["count"]=-1
        self.write_raw(raw,name="later-invalid.gcov.json.gz")
        _,report=self.aggregate()
        self.assertEqual(len(report["invalid_evidence"]),1)
        self.assertEqual(report["runs"],[])
        self.assertEqual(report["native"]["measured_files"],0)

    def test_empty_source_record_does_not_measure_a_bound_candidate(self):
        raw=self.raw()
        raw["files"].append({"file":str(self.template/"src/unmeasured.cpp"),"lines":[],"functions":[]})
        self.write_raw(raw)
        _,report=self.aggregate()
        self.assertEqual(report["invalid_evidence"],[])
        self.assertEqual(report["native"]["measured_files"],1)
        self.assertEqual(report["native"]["unmeasured_nonempty_files"],["src/unmeasured.cpp"])
        row=next(row for row in report["native"]["files"] if row["path"]=="src/unmeasured.cpp")
        self.assertEqual(row["status"],"unknown")

    def test_only_empty_source_records_leave_all_candidates_unmeasured(self):
        raw=self.raw()
        for source in raw["files"]:source.update(lines=[],functions=[])
        self.write_raw(raw)
        _,report=self.aggregate()
        self.assertEqual(report["invalid_evidence"],[])
        self.assertEqual(len(report["runs"]),1)
        self.assertEqual(report["native"]["measured_files"],0)
        self.assertEqual(set(report["native"]["unmeasured_nonempty_files"]),{"src/logic.cpp","src/unmeasured.cpp"})
        self.assertFalse(report["eligible_for_rebase"])

    def test_zero_hit_emitted_code_remains_measured_and_uncovered(self):
        raw=self.raw()
        for source in raw["files"]:
            for line in source["lines"]:
                line["count"]=0
                for branch in line.get("branches",[]):branch["count"]=0
            for function in source.get("functions",[]):function["execution_count"]=0
        self.write_raw(raw)
        _,report=self.aggregate()
        self.assertEqual(report["invalid_evidence"],[])
        self.assertEqual(report["native"]["measured_files"],1)
        row=next(row for row in report["native"]["files"] if row["path"]=="src/logic.cpp")
        self.assertGreater(row["emitted_changed_lines"],0)
        self.assertEqual(row["covered_changed_lines"],0)
        self.assertGreater(row["emitted_changed_branches"],0)
        self.assertEqual(row["covered_changed_branches"],0)
        self.assertGreater(row["emitted_functions"],0)
        self.assertEqual(row["executed_functions"],0)

    def test_function_only_source_record_remains_measured(self):
        raw=self.raw()
        for source in raw["files"]:source["lines"]=[]
        self.write_raw(raw)
        _,report=self.aggregate()
        self.assertEqual(report["invalid_evidence"],[])
        self.assertEqual(report["native"]["measured_files"],1)
        row=next(row for row in report["native"]["files"] if row["path"]=="src/logic.cpp")
        self.assertEqual(row["emitted_changed_lines"],0)
        self.assertGreater(row["emitted_functions"],0)

    def second_synthetic_counter_record(self,different_compiler):
        # This altered counter file is solely a gate input. It is not asserted
        # to be a real second execution or accepted as FlashForge evidence.
        folder=self.root/"build/second-evidence";shutil.copytree(self.build,folder)
        data=copy.deepcopy(self.data);raw=self.raw(folder)
        if different_compiler:raw["gcc_version"]+="-distinct-gate-fixture"
        for source in raw["files"]:
            for line in source["lines"]:
                line["count"]=1
                for branch in line.get("branches",[]):branch["count"]=1
            for function in source.get("functions",[]):function["execution_count"]=1
        self.write_raw(raw,data,folder);self.save(data,folder)
        return folder

    def test_different_gcc_versions_cannot_fill_each_others_branch_holes(self):
        _,original=self.aggregate()
        second=self.second_synthetic_counter_record(True)
        _,combined=self.aggregate([("first",self.build),("second",second)])
        before=original["native"]["emitted_changed_branches"]
        after=combined["native"]["emitted_changed_branches"]
        self.assertGreater(before["missing"],0)
        self.assertEqual(after["total"],2*before["total"])
        self.assertEqual(after["missing"],before["missing"])
        self.assertEqual(len({run["compiler_cohorts"][0]["gcc_version"] for run in combined["runs"]}),2)

    def test_same_compiler_counter_records_union_without_double_counting(self):
        _,original=self.aggregate()
        second=self.second_synthetic_counter_record(False)
        _,combined=self.aggregate([("first",self.build),("second",second)])
        self.assertEqual(combined["native"]["emitted_changed_branches"]["total"],original["native"]["emitted_changed_branches"]["total"])
        self.assertEqual(combined["native"]["emitted_changed_branches"]["missing"],0)

    def test_exception_edges_and_unknown_denominator_remain_blockers(self):
        code,report=self.aggregate(require_complete=True)
        self.assertEqual(code,2)
        self.assertFalse(report["eligible_for_rebase"])
        self.assertEqual(report["native"]["unmeasured_nonempty_files"],["src/unmeasured.cpp"])
        self.assertIsNone(report["native"]["whole_scope_line_percent"])
        self.assertIsNone(report["native"]["whole_scope_branch_percent"])
        measured=next(row for row in report["native"]["files"] if row["path"]=="src/logic.cpp")
        self.assertTrue(any(branch["throw"] for branch in measured["uncovered_branch_records"]))
        self.assertFalse(report["native"]["complete_function_body_inventory"])
        self.assertIn("windows",report["required_platforms_missing"])
        self.assertIn("macos",report["required_platforms_missing"])

    def test_network_mutation_boolean_schema_is_checked(self):
        self.data["mutations"]=[{"name":"control","rejected_by_assertion":True}]
        self.assertEqual(self.validate()[3]["mutants_rejected"],1)
        self.data["mutations"][0]["rejected_by_assertion"]=False
        with self.assertRaisesRegex(ValueError,"mutation survived"):self.validate()

    def test_exact_mutation_accepts_relocated_bound_logs_and_scenario_prefixes(self):
        for suite in ("login_controls","toggle_controls","button_controls","choice_controls","progress_controls","ffutils","scroll_controls","ffutils_alloc","static_box","device_filter","another_exact_suite"):
            for completed in (0,1,2):
                with self.subTest(suite=suite,completed=completed):
                    self.exact_fixture(suite,completed)
                    record=self.validate()[3]
                    self.assertEqual((record["cases"],record["assertions"],record["mutants_rejected"]),(2,3,1))

    def test_exact_status_alone_cannot_supply_missing_evidence(self):
        self.exact_fixture()
        self.data["mutation_controls"]=[{"name":"control","status":"rejected_by_exact_assertion","rejected":True}]
        with self.assertRaisesRegex(ValueError,"explicitly uninstrumented"):self.validate()

    def test_exact_schema_cannot_be_downgraded_to_a_legacy_boolean(self):
        for changes in ({"status":"rejected","rejected":True},{"rejected_by_assertion":True}):
            with self.subTest(changes=changes):
                self.exact_fixture()
                self.data["mutation_controls"]=[{"name":"control",**changes}]
                with self.assertRaisesRegex(ValueError,"explicit exact-assertion status"):self.validate()
        self.exact_fixture()
        self.data["mutation_controls"]=[]
        with self.assertRaisesRegex(ValueError,"exact mutation controls are missing"):self.validate()

    def test_exact_prefix_field_preserves_strict_validation_for_other_suites(self):
        mutation=self.exact_fixture("another_exact_suite")
        mutation.update(status="rejected",rejected=True)
        with self.assertRaisesRegex(ValueError,"explicit exact-assertion status"):self.validate()

    def test_gui_controls_cannot_omit_or_downgrade_exact_rejection_records(self):
        for suite in ("toggle_controls","button_controls","choice_controls","progress_controls","ffutils","scroll_controls","ffutils_alloc","static_box","device_filter"):
            for controls in ([], [{"name":"control","rejected":True}],
                             [{"name":"control","status":"rejected","rejected_by_assertion":True}]):
                with self.subTest(suite=suite,controls=controls):
                    self.exact_fixture(suite)
                    self.data["mutation_controls"]=controls
                    with self.assertRaisesRegex(ValueError,"exact mutation controls are missing|explicit exact-assertion status"):
                        self.validate()

    def test_gui_controls_require_their_own_exact_failure_and_scenario_prefix(self):
        for suite in ("toggle_controls","button_controls","choice_controls","progress_controls","ffutils","scroll_controls","ffutils_alloc","static_box","device_filter"):
            for body in ("CASE first_case\nFAIL login_controls: 42: actual == expected\n",
                         f"CASE second_case\nFAIL {suite}: 42: actual == expected\n",
                         f"CASE first_case\nFAIL {suite}: 42: different_expression\n"):
                with self.subTest(suite=suite,body=body):
                    mutation=self.exact_fixture(suite)
                    self.bind_exact_log("mutants/control/run.log",mutation["binary"]+"\n"+body)
                    with self.assertRaisesRegex(ValueError,"exactly the expected assertion failure|completed CASE prefix"):
                        self.validate()

    def test_exact_schema_requires_both_explicit_completion_flags(self):
        for key in ("verification_complete","mutation_checks_skipped"):
            with self.subTest(key=key):
                self.exact_fixture();del self.data[key]
                with self.assertRaisesRegex(ValueError,"explicit completed verification flags"):self.validate()

    def test_exact_controls_require_literal_false_instrumentation(self):
        for value in (None,0,True,"false"):
            with self.subTest(value=value):
                mutation=self.exact_fixture();mutation["instrumented"]=value
                with self.assertRaisesRegex(ValueError,"explicitly uninstrumented"):self.validate()

    def test_exact_controls_reject_invalid_prefix_lengths(self):
        for value in (None,True,-1,3,"1"):
            with self.subTest(value=value):
                mutation=self.exact_fixture();mutation["completed_cases_before_rejection"]=value
                with self.assertRaisesRegex(ValueError,"invalid completed CASE prefix"):self.validate()

    def test_exact_control_requires_each_retained_artifact_and_hash(self):
        for field in ("source","binary","run_log"):
            for missing in ("path","digest","retained"):
                with self.subTest(field=field,missing=missing):
                    mutation=self.exact_fixture()
                    if missing=="path":del mutation[field]
                    elif missing=="digest":del mutation[field+"_sha256"]
                    else:del self.data["artifact_sha256"][mutation[field].removeprefix(self.recorded_root+"/")]
                    with self.assertRaises(ValueError):self.validate()

    def test_exact_control_metadata_hash_cannot_disagree_with_retained_path(self):
        for field in ("source","binary","run_log"):
            with self.subTest(field=field):
                mutation=self.exact_fixture();mutation[field+"_sha256"]="0"*64
                with self.assertRaisesRegex(ValueError,"artifact SHA256 differs"):self.validate()

    def test_exact_control_changed_artifact_without_rehash_is_rejected(self):
        for field in ("source","binary","run_log"):
            with self.subTest(field=field):
                mutation=self.exact_fixture();relative=mutation[field].removeprefix(self.recorded_root+"/")
                path=self.build/relative;path.write_bytes(path.read_bytes()+b"tamper")
                with self.assertRaisesRegex(ValueError,"evidence artifact changed"):self.validate()

    def test_exact_control_cannot_borrow_another_directory_or_build_root(self):
        for field in ("source","binary","run_log"):
            for kind in ("control","root"):
                with self.subTest(field=field,kind=kind):
                    mutation=self.exact_fixture()
                    if kind=="root":mutation[field]=mutation[field].replace("/recorded-suite/","/other-suite/")
                    else:
                        relative=mutation[field].removeprefix(self.recorded_root+"/")
                        alternate=relative.replace("mutants/control/","mutants/other/")
                        path=self.build/alternate;path.parent.mkdir(parents=True,exist_ok=True)
                        shutil.copyfile(self.build/relative,path)
                        self.data["artifact_sha256"][alternate]=assess.digest(path)
                        mutation[field]=self.recorded_root+"/"+alternate
                    with self.assertRaisesRegex(ValueError,"outside the positive build root|different control directory"):
                        self.validate()

    def test_exact_control_must_name_a_frozen_source_and_expected_binary(self):
        for field,newname in (("source","unknown.cpp"),("binary","unrelated-program"),("run_log","other.log")):
            with self.subTest(field=field):
                mutation=self.exact_fixture();old=mutation[field].removeprefix(self.recorded_root+"/")
                relative="mutants/control/"+newname;path=self.build/relative
                shutil.copyfile(self.build/old,path)
                self.data["artifact_sha256"][relative]=assess.digest(path)
                mutation[field]=self.recorded_root+"/"+relative
                with self.assertRaisesRegex(ValueError,"unique frozen target|unexpected mutant"):self.validate()

    def test_rehashed_mutant_log_requires_the_exact_unique_assertion(self):
        for failure in ("", "FAIL login_controls: 42: other_expression", "FAIL wrong_suite: 42: actual == expected",
                        "FAIL login_controls: 0: actual == expected",
                        "FAIL login_controls: 42: actual == expected\nFAIL login_controls: 43: actual == expected"):
            with self.subTest(failure=failure):
                mutation=self.exact_fixture()
                self.bind_exact_log("mutants/control/run.log",mutation["binary"]+"\nCASE first_case\n"+failure+"\n")
                with self.assertRaisesRegex(ValueError,"exactly the expected assertion failure"):self.validate()

    def test_rehashed_mutant_log_cannot_reject_wrong_scenario_or_order(self):
        for sequence in ("CASE second_case\n{failure}","CASE first_case\nCASE second_case\n{failure}",
                         "{failure}\nCASE first_case"):
            with self.subTest(sequence=sequence):
                mutation=self.exact_fixture()
                self.bind_exact_log("mutants/control/run.log",mutation["binary"]+"\n"+
                                    sequence.format(failure=mutation["reason"])+"\n")
                with self.assertRaisesRegex(ValueError,"CASE prefix differs|CASE occurs after failure"):self.validate()

    def test_rejected_control_cannot_contain_a_pass_or_framework_failure(self):
        for extra in ("PASS login_controls cases=2 assertions=3","WX_ASSERT: window not created",
                      "Gtk-CRITICAL: invalid pointer","Segmentation fault (core dumped)","AddressSanitizer: error"):
            with self.subTest(extra=extra):
                self.exact_fixture();path=self.build/"mutants/control/run.log"
                self.bind_exact_log("mutants/control/run.log",path.read_text()+extra+"\n")
                with self.assertRaisesRegex(ValueError,"contains PASS|framework failure"):self.validate()

    def test_exact_control_failure_reason_and_command_must_match_log(self):
        mutation=self.exact_fixture();mutation["reason"]="FAIL login_controls: 43: actual == expected"
        with self.assertRaisesRegex(ValueError,"failure reason differs"):self.validate()
        mutation=self.exact_fixture()
        path=self.build/"mutants/control/run.log"
        self.bind_exact_log("mutants/control/run.log",path.read_text().replace(mutation["binary"],self.data["binary"],1))
        with self.assertRaisesRegex(ValueError,"command does not identify"):self.validate()

    def test_exact_positive_run_requires_bound_executable_and_log(self):
        for missing in ("probe","run.log"):
            with self.subTest(missing=missing):
                self.exact_fixture();del self.data["artifact_sha256"][missing]
                with self.assertRaisesRegex(ValueError,"retained.*binding|retained path binding"):self.validate()

    def test_rehashed_positive_log_must_match_counts_census_and_order(self):
        for body in ("CASE first_case\nCASE second_case\nPASS login_controls cases=2 assertions=4",
                     "CASE first_case\nPASS login_controls cases=2 assertions=3",
                     "CASE first_case\nCASE first_case\nPASS login_controls cases=2 assertions=3",
                     "CASE first_case\nPASS login_controls cases=2 assertions=3\nCASE second_case",
                     "CASE first_case\nCASE second_case\nPASS login_controls cases=2 assertions=3\nPASS login_controls cases=2 assertions=3",
                     "CASE first_case\nCASE second_case\nFAIL login_controls: 1: unexpected\nPASS login_controls cases=2 assertions=3"):
            with self.subTest(body=body):
                self.exact_fixture();self.bind_exact_log("run.log",self.data["binary"]+"\n"+body+"\n")
                with self.assertRaisesRegex(ValueError,"original PASS counts|original CASE|original log contains a failure"):
                    self.validate()

    def test_exact_controls_reject_even_unlisted_mutant_counters(self):
        for suffix in (".gcno",".gcda",".gcov.json.gz",".profraw",".profdata"):
            for listed in (False,True):
                with self.subTest(suffix=suffix,listed=listed):
                    self.exact_fixture();relative="mutants/control/unexpected"+suffix
                    path=self.build/relative;path.write_bytes(b"not a permitted positive profile")
                    if listed:self.data["artifact_sha256"][relative]=assess.digest(path)
                    with self.assertRaisesRegex(ValueError,"[Mm]utant profiles|mutant counters"):self.validate()

    def test_exact_control_duplicates_and_conflicting_schema_records_are_rejected(self):
        mutation=self.exact_fixture();self.data["mutation_controls"].append(copy.deepcopy(mutation))
        with self.assertRaisesRegex(ValueError,"duplicate exact mutation control"):self.validate()
        self.exact_fixture();self.data["mutations"]=[]
        with self.assertRaisesRegex(ValueError,"conflicting mutation schema records"):self.validate()

    def test_legacy_mutation_schemas_remain_accepted_without_exact_metadata(self):
        for control in ({"rejected":True},{"rejected_by_assertion":True},{"status":"rejected"},
                        {"status":"rejected_by_assertion"},{"status":"rejected","rejected":True}):
            with self.subTest(control=control):
                self.data=copy.deepcopy(self.original);self.data["mutations"]=[control]
                self.assertEqual(self.validate()[3]["mutants_rejected"],1)

    def test_rejection_booleans_cannot_override_contradictory_status_or_flags(self):
        for control in ({"status":"survived","rejected":True},{"status":"rejected","rejected":False},
                        {"rejected":True,"rejected_by_assertion":False},{"rejected":1}):
            with self.subTest(control=control):
                self.data=copy.deepcopy(self.original);self.data["mutations"]=[control]
                with self.assertRaisesRegex(ValueError,"contradictory|mutation survived"):self.validate()
        mutation=self.exact_fixture();mutation["rejected"]=True
        self.bind_exact_log("mutants/control/run.log",mutation["binary"]+"\nFAIL login_controls: 42: wrong\n")
        with self.assertRaisesRegex(ValueError,"expected assertion failure"):self.validate()

    def test_core_case_list_is_counted_from_its_passed_execution_reports(self):
        self.data.update(cases=[{"name":"probe","status":"passed","exit_code":0,
                                "report":{"case":"probe","status":"passed","assertions":1}}],
                         registered_cases=["probe"],all_registered_cases_passed=True,assertions=1)
        self.assertEqual(self.validate()[3]["cases"],1)
        original=copy.deepcopy(self.data)
        for kind in ("failed","duplicate","census","assertions"):
            with self.subTest(kind=kind):
                self.data=copy.deepcopy(original)
                if kind=="failed":self.data["cases"][0]["exit_code"]=1
                if kind=="duplicate":self.data["cases"].append(copy.deepcopy(self.data["cases"][0]))
                if kind=="census":self.data["registered_cases"]=["different"]
                if kind=="assertions":self.data["assertions"]=99
                with self.assertRaisesRegex(ValueError,"Case-list"):self.validate()


@unittest.skipUnless(all(shutil.which(command) for command in ("g++","gcov","git")),
                     "The native binding fixture requires GCC/gcov/Git")
class FormalReportGateTests(unittest.TestCase):
    """Synthetic proof records exercise rejection logic, not theorem proving."""
    @classmethod
    def setUpClass(cls):EvidenceGateTests.setUpClass.__func__(cls)
    @classmethod
    def tearDownClass(cls):EvidenceGateTests.tearDownClass.__func__(cls)

    def setUp(self):
        EvidenceGateTests.setUp(self)
        self.native=assess.validate_run("native",self.build)
        self.formal=self.root/"build/formal";self.formal.mkdir()
        self.formal_path=self.formal/"RESULT.json"
        theorem={"decl":"Fixture.truth","status":"theorem_verified","kernel_engine":"standard",
                 "kernel_requested":"standard","used_sorry":False,"sorry_count":0}
        self.proof={"status":"passed","fork_commit":self.baseline["fork_commit"],"kernel_engine":"standard",
                    "source_sha256":copy.deepcopy(self.data["production_source_sha256"]),
                    "theorems":[theorem],"steps":[],"admitted_proof_rejected":True,"false_theorem_rejected":True,
                    "axiom_audit":{"allowed_axioms":sorted(assess.ALLOWED_AXIOMS),"declarations":{"truth":[]},"sorry_absent":True},
                    "native_report_sha256":assess.digest(self.build/"results.json"),
                    "native_binary_sha256":self.data["binary_sha256"],
                    "native_test_sha256":self.data["fixture_sha256"]["tests/probe.cpp"]}
        self.add_step("theorem-truth",["turbo-lean","--decl","Fixture.truth","--kernel","standard"],json.dumps(theorem))
        self.add_step("axiom-audit",["lean","Contract.lean"],"'Fixture.truth' does not depend on any axioms\n")
        self.add_step("native-oracle",[self.data["binary"]],"1 10\n2 30\n")
        self.add_step("lean-oracle",["fixture-lean-oracle"],"1 10\n2 30\n")
        self.add_step("sorry-control",["turbo-lean","--decl","Fixture.unproved","--kernel","standard"],
                      "",stderr="soundness hygiene violation: sorry\n",exit_code=1)
        self.add_step("false-truth-control",["lean","FalseControl.lean"],"decide found the proposition false\n",exit_code=1)
        (self.formal/"inputs.txt").write_text("1\n2\n")
        self.proof["differential"]={"comparisons":2,"mismatches":0,"corpus_sha256":assess.digest(self.formal/"inputs.txt"),
            "native_stdout_sha256":assess.digest(self.formal/"native-oracle.stdout"),
            "lean_stdout_sha256":assess.digest(self.formal/"lean-oracle.stdout")}
        (self.formal/"Contract.lean").write_text("namespace Fixture\ntheorem truth : True := by trivial\nend Fixture\n")
        self.proof["proof_source_sha256"]={"Contract.lean":assess.digest(self.formal/"Contract.lean")}

    def add_step(self,name,command,stdout,stderr="",exit_code=0):
        (self.formal/(name+".stdout")).write_text(stdout)
        (self.formal/(name+".stderr")).write_text(stderr)
        self.proof["steps"].append({"name":name,"command":command,"exit_code":exit_code,
             "stdout_sha256":assess.digest(self.formal/(name+".stdout")),"stderr_sha256":assess.digest(self.formal/(name+".stderr"))})

    def rewrite_step(self,name,stream,text):
        path=self.formal/(name+"."+stream);path.write_text(text)
        step=next(step for step in self.proof["steps"] if step["name"]==name)
        step[stream+"_sha256"]=assess.digest(path)

    def validate(self,native_runs=None):
        self.formal_path.write_text(json.dumps(self.proof))
        data,_,sources,record=self.native
        return assess.validate_formal(self.formal_path,[(data,sources,record)] if native_runs is None else native_runs)

    def test_complete_record_binds_saved_outputs_and_native_positive_run(self):
        record=self.validate()
        self.assertEqual((record["theorems"],record["native_comparisons"]),(1,2))
        self.assertEqual(record["checked_process_outputs"],12)
        self.assertFalse(record["whole_cpp_refinement_proved"])

    def test_empty_theorem_list_and_unverified_status_are_rejected(self):
        original=copy.deepcopy(self.proof)
        for value in ([],[{**original["theorems"][0],"status":"cache_hit"}]):
            with self.subTest(value=value):
                self.proof=copy.deepcopy(original);self.proof["theorems"]=value
                with self.assertRaisesRegex(ValueError,"theorem|Theorem"):self.validate()

    def test_each_theorem_must_use_the_standard_kernel(self):
        self.proof["theorems"][0]["kernel_engine"]="unchecked"
        with self.assertRaisesRegex(ValueError,"nonstandard kernel"):self.validate()

    def test_explicit_admissions_are_rejected_at_top_level_and_per_theorem(self):
        original=copy.deepcopy(self.proof)
        for nested in (False,True):
            for key,value in (("used_sorry",True),("sorry_count",1)):
                with self.subTest(nested=nested,key=key):
                    self.proof=copy.deepcopy(original)
                    (self.proof["theorems"][0] if nested else self.proof)[key]=value
                    with self.assertRaisesRegex(ValueError,"sorry"):self.validate()

    def test_omitted_or_positive_mismatch_counts_are_rejected(self):
        del self.proof["differential"]["mismatches"]
        with self.assertRaisesRegex(ValueError,"mismatch count is absent"):self.validate()
        self.proof["differential"]["mismatches"]=1
        with self.assertRaisesRegex(ValueError,"Native/model mismatch"):self.validate()

    def test_summary_cannot_expand_allowed_axioms_or_hide_an_extra_dependency(self):
        original=copy.deepcopy(self.proof)
        self.proof["axiom_audit"]["allowed_axioms"].append("sorryAx")
        with self.assertRaisesRegex(ValueError,"unapproved axiom"):self.validate()
        self.proof=copy.deepcopy(original)
        self.proof["axiom_audit"]["declarations"]["truth"]=["hidden.assumption"]
        with self.assertRaisesRegex(ValueError,"unapproved axiom"):self.validate()

    def test_missing_declaration_audit_is_rejected(self):
        self.proof["axiom_audit"]["declarations"]={}
        with self.assertRaisesRegex(ValueError,"axiom sets are missing"):self.validate()

    def test_saved_theorem_output_must_equal_the_summary(self):
        self.proof["theorems"][0]["extra_claim"]="not in actual saved process output"
        with self.assertRaisesRegex(ValueError,"Saved theorem output differs"):self.validate()

    def test_failed_positive_process_is_not_hidden_by_a_passing_summary(self):
        self.add_step("lake-build",["lake","build"],"failed to build",exit_code=1)
        with self.assertRaisesRegex(ValueError,"Formal process unexpectedly failed"):self.validate()

    def test_rehashed_audit_output_must_equal_recorded_axiom_sets(self):
        self.rewrite_step("axiom-audit","stdout","'Fixture.truth' depends on axioms: [sorryAx]\n")
        with self.assertRaisesRegex(ValueError,"Saved axiom audit differs"):self.validate()

    def test_every_saved_stdout_and_stderr_hash_is_checked(self):
        for name in ("theorem-truth.stdout","theorem-truth.stderr","axiom-audit.stdout","native-oracle.stdout","lean-oracle.stdout"):
            with self.subTest(name=name):
                path=self.formal/name;original=path.read_bytes();path.write_bytes(original+b"altered")
                try:
                    with self.assertRaisesRegex(ValueError,"Formal process output changed"):self.validate()
                finally:path.write_bytes(original)

    def test_corpus_tamper_and_rehashed_wrong_inputs_are_rejected(self):
        path=self.formal/"inputs.txt";path.write_text("9\n8\n")
        with self.assertRaisesRegex(ValueError,"corpus is missing, ambiguous or changed"):self.validate()
        self.proof["differential"]["corpus_sha256"]=assess.digest(path)
        with self.assertRaisesRegex(ValueError,"does not identify the saved corpus"):self.validate()

    def test_rehashed_different_native_and_lean_outputs_are_rejected(self):
        self.rewrite_step("lean-oracle","stdout","1 999\n2 30\n")
        self.proof["differential"]["lean_stdout_sha256"]=assess.digest(self.formal/"lean-oracle.stdout")
        with self.assertRaisesRegex(ValueError,"native and Lean outputs differ"):self.validate()

    def test_comparison_count_is_recomputed_from_actual_rows(self):
        self.proof["differential"]["comparisons"]=99
        with self.assertRaisesRegex(ValueError,"row count differs"):self.validate()

    def test_native_positive_report_and_binary_are_required_when_bound(self):
        with self.assertRaisesRegex(ValueError,"native positive report is not validated"):self.validate([])
        self.proof["native_binary_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"binary differs"):self.validate()

    def test_changed_positive_report_hash_is_rejected(self):
        self.proof["native_report_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"native positive report is not validated"):self.validate()

    def test_bound_native_fixture_and_command_are_checked(self):
        original=copy.deepcopy(self.proof)
        self.proof["native_test_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"native fixture differs"):self.validate()
        self.proof=original
        next(step for step in self.proof["steps"] if step["name"]=="native-oracle")["command"][0]="/elsewhere/unbound-binary"
        with self.assertRaisesRegex(ValueError,"does not identify the bound executable"):self.validate()

    def test_proof_source_snapshot_tamper_is_rejected(self):
        (self.formal/"Contract.lean").write_text("axiom unproved : False\n")
        with self.assertRaisesRegex(ValueError,"Proof source snapshot changed"):self.validate()

    def test_admitted_control_requires_a_failed_saved_process(self):
        control=next(step for step in self.proof["steps"] if step["name"]=="sorry-control")
        control["exit_code"]=0
        with self.assertRaisesRegex(ValueError,"admitted-proof rejection is missing"):self.validate()

    def test_missing_control_files_are_not_mistaken_for_proof_rejections(self):
        original=copy.deepcopy(self.proof)
        self.rewrite_step("sorry-control","stderr","Cannot open SorryControl.lean\n")
        with self.assertRaisesRegex(ValueError,"did not reject an admission"):self.validate()
        self.proof=original
        self.rewrite_step("sorry-control","stderr","soundness hygiene violation: sorry\n")
        self.rewrite_step("false-truth-control","stdout","Cannot open FalseControl.lean\n")
        with self.assertRaisesRegex(ValueError,"false-theorem rejection is missing"):self.validate()

    def test_changed_proof_fixture_requires_an_intact_at_run_snapshot(self):
        path=self.root/"tests/Contract.lean";path.write_text((self.formal/"Contract.lean").read_text())
        self.proof["fixture_sha256"]={"tests/Contract.lean":assess.digest(path)}
        path.write_text("// changed proof fixture\n")
        with self.assertRaisesRegex(ValueError,"lacks its at-run source snapshot"):self.validate()
        snapshots=self.formal/"source-snapshot";snapshots.mkdir()
        shutil.copyfile(self.formal/"Contract.lean",snapshots/"Contract.lean")
        self.assertEqual(self.validate()["current_fixture_changes"],["tests/Contract.lean"])

    def test_self_contained_native_oracle_schema_binds_its_own_binary(self):
        for key in ("native_report_sha256","native_binary_sha256","native_test_sha256"):del self.proof[key]
        binary=self.formal/"probe";shutil.copyfile(self.build/"probe",binary)
        self.proof["binary"]=str(binary);self.proof["binary_sha256"]=assess.digest(binary)
        next(step for step in self.proof["steps"] if step["name"]=="native-oracle")["command"][0]=str(binary)
        self.assertEqual(self.validate([])["native_comparisons"],2)
        binary.write_bytes(binary.read_bytes()+b"altered")
        with self.assertRaisesRegex(ValueError,"Executed binary changed"):self.validate([])


@unittest.skipUnless(all(shutil.which(command) for command in ("g++","gcov","git")),
                     "The native binding fixture requires GCC/gcov/Git")
class NativeFileCorpusGateTests(unittest.TestCase):
    """Synthetic file-corpus metadata tests the adapter, not core execution."""
    @classmethod
    def setUpClass(cls):EvidenceGateTests.setUpClass.__func__(cls)
    @classmethod
    def tearDownClass(cls):EvidenceGateTests.tearDownClass.__func__(cls)
    add_step=FormalReportGateTests.add_step
    rewrite_step=FormalReportGateTests.rewrite_step
    validate=FormalReportGateTests.validate

    def setUp(self):
        FormalReportGateTests.setUp(self)
        self.proof["steps"]=[step for step in self.proof["steps"] if step["name"]!="native-oracle"]
        (self.formal/"native-oracle.stdout").unlink()
        (self.formal/"native-oracle.stderr").unlink()
        self.model=[];files=[]
        for index,path in enumerate(sorted(assess.CORE_CACHE_OUTPUTS)):
            contents="cache output "+str(index)+"\n"
            self.model.append({"path":path,"contents":contents,"comparison":"bytes"})
        bindings=[{"id":str(index),"modify":False,"result":{"dev_pid":"42","dev_name":"雪"}} for index in range(432)]
        self.model.append({"path":assess.CORE_BINDING_OUTPUT,"contents":json.dumps(bindings,ensure_ascii=False,separators=(",",":")),"comparison":"json"})
        for row in self.model:
            artifact="data/"+row["path"];output=self.build/artifact;output.parent.mkdir(parents=True,exist_ok=True)
            if row["comparison"]=="bytes":output.write_bytes(row["contents"].encode())
            else:output.write_text(json.dumps(bindings,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
            actual=assess.digest(output);self.data["artifact_sha256"][artifact]=actual
            entry={"path":row["path"],"native_artifact":artifact,"actual_sha256":actual,
                   "expected_sha256":assess.hashlib.sha256(row["contents"].encode()).hexdigest(),
                   "comparison":row["comparison"],"matches":True}
            if row["comparison"]=="json":
                canonical=json.dumps(bindings,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
                entry.update(binding_rows=432,canonical_sha256=assess.hashlib.sha256(canonical).hexdigest())
            files.append(entry)
        self.proof["native_comparisons"]=files
        self.proof["differential"]={"kind":"native-file-corpus-v1","comparisons":440,
            "cache_file_comparisons":8,"binding_row_comparisons":432,"mismatches":0,"native_files":files}
        self.rebind_model()
        self.data["all_registered_cases_passed"]=True
        self.rebind_positive()

    def rebind_model(self):
        self.rewrite_step("lean-oracle","stdout",json.dumps(self.model,ensure_ascii=False))
        self.proof["differential"]["lean_stdout_sha256"]=assess.digest(self.formal/"lean-oracle.stdout")

    def rebind_positive(self):
        (self.build/"results.json").write_text(json.dumps(self.data))
        self.native=assess.validate_run("native",self.build)
        self.proof["native_report_sha256"]=assess.digest(self.build/"results.json")

    def binding_record(self):
        return next(item for item in self.proof["differential"]["native_files"] if item["comparison"]=="json")

    def test_native_files_validate_without_an_invented_native_stdout(self):
        self.assertFalse((self.formal/"native-oracle.stdout").exists())
        result=self.validate()
        self.assertEqual((result["native_comparisons"],result["cache_file_comparisons"],result["binding_row_comparisons"]),(440,8,432))
        self.assertEqual(len(result["validated_native_files"]),9)
        self.assertNotIn("native_output_sha256",result)
        self.assertFalse(result["whole_cpp_refinement_proved"])
        binding=self.binding_record()
        self.assertNotEqual(binding["actual_sha256"],binding["expected_sha256"])

    def test_native_files_are_rechecked_against_the_positive_run_hash(self):
        for path in ("cache_plain_and_newlines/plain.gcode",assess.CORE_BINDING_OUTPUT):
            with self.subTest(path=path):
                output=self.build/"data"/path;original=output.read_bytes();output.write_bytes(original+b"changed")
                try:
                    with self.assertRaisesRegex(ValueError,"artifact changed after its positive execution"):self.validate()
                finally:output.write_bytes(original)

    def test_native_file_without_a_positive_artifact_binding_is_rejected(self):
        del self.data["artifact_sha256"]["data/"+assess.CORE_BINDING_OUTPUT]
        self.rebind_positive()
        with self.assertRaisesRegex(ValueError,"lacks a positive-run artifact hash"):self.validate()

    def test_different_native_artifact_path_cannot_be_substituted(self):
        self.binding_record()["native_artifact"]="../bindings.json"
        with self.assertRaisesRegex(ValueError,"exact positive-run artifact"):self.validate()

    def test_cached_model_file_hashes_are_checked(self):
        self.proof["differential"]["native_files"][0]["expected_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"Model file contents differ"):self.validate()

    def test_file_oracle_digest_must_match_its_saved_process_output(self):
        self.proof["differential"]["lean_stdout_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"Lean file-corpus output digest differs"):self.validate()

    def test_json_false_is_not_equal_to_numeric_zero(self):
        record=self.binding_record();output=self.build/record["native_artifact"]
        values=json.loads(output.read_bytes());values[0]["modify"]=0
        output.write_text(json.dumps(values))
        record["actual_sha256"]=self.data["artifact_sha256"][record["native_artifact"]]=assess.digest(output)
        self.rebind_positive()
        with self.assertRaisesRegex(ValueError,"binding JSON values differ"):self.validate()

    def test_json_array_order_is_part_of_the_value_comparison(self):
        record=self.binding_record();output=self.build/record["native_artifact"]
        values=json.loads(output.read_bytes());values.reverse();output.write_text(json.dumps(values))
        record["actual_sha256"]=self.data["artifact_sha256"][record["native_artifact"]]=assess.digest(output)
        self.rebind_positive()
        with self.assertRaisesRegex(ValueError,"binding JSON values differ"):self.validate()

    def test_tampered_canonical_digest_is_rejected(self):
        self.binding_record()["canonical_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"Canonical binding-value digest differs"):self.validate()

    def test_exact_file_census_is_checked_on_model_and_report_sides(self):
        original=copy.deepcopy(self.model)
        self.model[-1]=copy.deepcopy(self.model[0]);self.rebind_model()
        with self.assertRaisesRegex(ValueError,"missing, duplicate or unexpected paths"):self.validate()
        self.model=original;self.rebind_model()
        records=self.proof["differential"]["native_files"]
        records[-1]=copy.deepcopy(records[0])
        with self.assertRaisesRegex(ValueError,"missing, duplicate or unexpected paths"):self.validate()

    def test_comparison_mode_cannot_turn_json_into_a_byte_claim(self):
        self.binding_record()["comparison"]="bytes"
        with self.assertRaisesRegex(ValueError,"comparison mode differs"):self.validate()

    def test_false_match_flag_cannot_be_ignored(self):
        self.binding_record()["matches"]=False
        with self.assertRaisesRegex(ValueError,"not reported successful"):self.validate()

    def test_file_and_binding_counts_are_recomputed(self):
        self.proof["differential"]["binding_row_comparisons"]=431
        with self.assertRaisesRegex(ValueError,"counts differ from the actual saved corpus"):self.validate()

    def test_partial_positive_suite_cannot_supply_the_file_corpus(self):
        self.data["all_registered_cases_passed"]=False;self.rebind_positive()
        with self.assertRaisesRegex(ValueError,"complete registered positive suite"):self.validate()

    def test_duplicate_json_keys_are_rejected_instead_of_discarded(self):
        record=self.binding_record();output=self.build/record["native_artifact"]
        original=output.read_text();original=original.replace('"modify": false','"modify": true, "modify": false',1)
        output.write_text(original)
        record["actual_sha256"]=self.data["artifact_sha256"][record["native_artifact"]]=assess.digest(output)
        self.rebind_positive()
        with self.assertRaisesRegex(ValueError,"Duplicate JSON object key"):self.validate()

    def test_unknown_differential_kind_is_rejected(self):
        self.proof["differential"]["kind"]="unvalidated-file-format"
        with self.assertRaisesRegex(ValueError,"Unsupported formal differential kind"):self.validate()


if __name__=="__main__":unittest.main(verbosity=2)
