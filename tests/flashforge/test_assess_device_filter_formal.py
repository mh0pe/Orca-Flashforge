#!/usr/bin/env python3
"""Pure Python adverse-evidence tests. All process/proof data are synthetic.

No compiler, native executable, Lean tool, snapshot Python, Git process or
aggregate is executed. The supplied native tuple simulates validate_run's
already-validated input boundary; these checks do not establish native coverage.
"""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import assess


class DeviceFilterFormalGateTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix="synthetic-device-filter-formal-")
        self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)
        self.native=self.root/"build/native";self.native.mkdir(parents=True)
        self.formal=self.root/"build/formal";self.formal.mkdir(parents=True)
        self.path=self.formal/"RESULT.json"
        self.pin="c45cc8216c184574c36873314ae7caea67c7a1ad"
        for name,value in (("ROOT",self.root),("BASELINE",{"fork_commit":self.pin})):
            mock=patch.object(assess,name,value);mock.start();self.addCleanup(mock.stop)
        self.source="src/slic3r/GUI/FlashForge/DeviceFilterPopup.cpp"
        self.put(self.root/self.source,b"// Synthetic immutable source identity. Never compiled.\n")
        self.sources={self.source:assess.digest(self.root/self.source)}
        mock=patch.object(assess,"frozen_source_hash",side_effect=lambda root,commit,path:self.sources[path])
        mock.start();self.addCleanup(mock.stop)
        self.remote="/content/synthetic-device-filter/Orca-Flashforge/build/colab-device_filter"
        self.remote_formal="/content/synthetic-device-filter/formal"
        self.recorded_binary=self.remote+"/test_device_filter"
        self.tools={"lake":"/synthetic-tools/lake","lean":"/synthetic-tools/lean","turbo":"/synthetic-tools/turbo-lean"}
        self.fixture="tests/flashforge/device_filter/test_device_filter.cpp"
        payloads={name:b"// Synthetic proof input. Never compiled or verified.\n" for name in assess.DEVICE_FILTER_PROOF_FILES}
        payloads["tests/flashforge/device_filter/observations.py"]=b'raise AssertionError("A SAVED SNAPSHOT MUST NEVER BE IMPORTED")\n'
        payloads["tests/flashforge/device_filter/contracts/run.py"]=b'raise AssertionError("A SAVED RUNNER MUST NEVER BE EXECUTED")\n'
        payloads["tests/flashforge/device_filter/contracts/lean-toolchain"]=b"leanprover/lean4:v4.35.0\n"
        payloads["tests/flashforge/device_filter/contracts/TOOLCHAIN_PIN.json"]=self.json_bytes({
            "turbo_lean_commit":"cf2b536909b0c2ef1ee006dcea66e55e3e287d3a","lean_toolchain":"leanprover/lean4:v4.35.0"})
        payloads[self.fixture]=b"// Synthetic native fixture identity. Never compiled.\n"
        self.fixture_hashes={}
        for name,data in payloads.items():
            self.put(self.root/name,data);self.put(self.native/"fixture"/name,data)
            self.fixture_hashes[name]=hashlib.sha256(data).hexdigest()
            if name in assess.DEVICE_FILTER_PROOF_FILES:self.put(self.formal/"project"/Path(name).name,data)
        self.put(self.native/"source"/self.source,(self.root/self.source).read_bytes())
        self.put(self.native/"test_device_filter",b"SYNTHETIC NON-EXECUTABLE BINARY IDENTITY\n")
        self.arguments={"row_height":30,"narrow_width":80,"wide_width":140}
        self.rows=[]
        for old in (False,True):
            for nxt in (False,True):
                for hit in (False,True):
                    self.rows.append({"kind":"press","old":old,"next":nxt,"hit":hit,"pressed":nxt,
                                      "emitted":int(old!=nxt and not nxt and hit)})
        for pressed in (False,True):
            for hover in (False,True):
                for selected in (False,True):
                    self.rows.append({"kind":"color","pressed":pressed,"hover":hover,"selected":selected,
                        "background":0xd9eaff if pressed or hover else 0x328dfb if selected else 0xffffff,
                        "foreground":0xffffff if selected and not pressed and not hover else 0x333333})
        for stage,widths in [("empty",[]),("two_rows",[140,80]),("cleared",[]),("readded_one",[80]),("readded_two",[80,140])]:
            self.rows.append({"kind":"layout","stage":stage,"widths":widths,"row_height":30,
                              "width":max(widths,default=0)+2,"height":len(widths)*30+2})
        self.observed={"schema_version":1,"suite":"device_filter","rows":copy.deepcopy(self.rows),
            "oracle_arguments":dict(self.arguments),"values_are_native_observations":True,
            "expected_results_computed_by_reader":False,"formal_verification_complete":False,
            "universal_cpp_refinement_proved":False,"coverage_credit":False}
        lines=[self.recorded_binary,"PROFILE device_filter linux-wxgtk3.2.4-cairo-public-v1 ndebug=1 scale=1"]
        for index,(name,count) in enumerate(zip(assess.DEVICE_FILTER_CASES,assess.DEVICE_FILTER_ASSERTIONS)):
            selected=self.rows[:8] if index==3 else self.rows[8:16] if index==5 else self.rows[16:18] if index==7 else self.rows[18:] if index==8 else []
            lines.extend(self.observation_line(row) for row in selected)
            lines.extend(["CASE "+name,f"CASE_ASSERTIONS {name} {count}"])
        lines.append("PASS device_filter cases=10 assertions=245")
        self.put(self.native/"run.log",("\n".join(lines)+"\n").encode())
        self.put(self.native/"native-observations.json",self.json_bytes(self.observed))
        self.native_command={"command":[self.recorded_binary],"cwd":"/content/synthetic-device-filter/Orca-Flashforge",
            "returncode":0,"timed_out":False,"interrupted":None,"log":self.remote+"/run.log",
            "log_sha256":assess.digest(self.native/"run.log")}
        self.put(self.native/"run.log.command.json",self.json_bytes(self.native_command))
        self.positive={"suite":"device_filter","source_commit":self.pin,"status":"passed","platform":"linux",
            "verification_complete":True,"selected_profile_complete":True,"mutation_checks_skipped":False,
            "cases_passed":10,"assertions_passed":245,"mutants_rejected":20,
            "execution_profile":"linux-wxgtk3.2.4-cairo-public-v1","binary":self.recorded_binary,
            "binary_sha256":assess.digest(self.native/"test_device_filter"),"commands":[self.native_command],
            "source_sha256":dict(self.sources),"original_dependencies_sha256":dict(self.sources),
            "test_sha256":dict(self.fixture_hashes),"native_observations":{"path":self.remote+"/native-observations.json",
                "sha256":assess.digest(self.native/"native-observations.json"),"records":21,"formal_verification_complete":False}}
        self.record={"directory":str(self.native),"status":"passed","platform":"linux","cases":10,"assertions":245,
                     "mutants_rejected":20,"executed_binaries":[{"path":"test_device_filter","recorded_path":self.recorded_binary,
                        "sha256":self.positive["binary_sha256"]}]}
        theorems=[{"decl":"DeviceFilterContracts."+name,"status":"theorem_verified","kernel_engine":"standard",
                    "kernel_requested":"standard","used_sorry":False,"sorry_count":0,"allow_sorry":False}
                   for name in assess.DEVICE_FILTER_THEOREMS]
        self.proof={"suite":"device_filter_contracts","source_commit":self.pin,"status":"passed","kernel_engine":"standard",
            "source_sha256":dict(self.sources),"fixture_files_sha256":{name:self.fixture_hashes[name] for name in assess.DEVICE_FILTER_PROOF_FILES},
            "theorems":theorems,"steps":[],"axiom_audit":{"sorry_absent":True,"allowed_axioms":sorted(assess.ALLOWED_AXIOMS),
                "declarations":{name:[] for name in assess.DEVICE_FILTER_THEOREMS}},
            "native_report":self.remote+"/results.json","native_report_sha256":"0"*64,
            "native_binary_sha256":self.positive["binary_sha256"],"native_test_sha256":self.fixture_hashes[self.fixture],
            "native_observations":{"path":self.remote+"/native-observations.json","sha256":self.positive["native_observations"]["sha256"]},
            "native_comparisons":[{"index":index,"kind":row["kind"],"matches":True} for index,row in enumerate(self.rows)],
            "false_theorem_rejected":True,"deliberate_sorry_rejected":True,"sorry_control_rejected":True,
            "coverage_credit":False,"universal_cpp_refinement_proved":False,"whole_custom_scope_coverage_claimed":False,
            "turbo_lean_commit":"cf2b536909b0c2ef1ee006dcea66e55e3e287d3a","lean_version":"Lean (version 4.35.0, synthetic test record)",
            "turbo_lean_binary_sha256":"1"*64,"lake_binary_sha256":"2"*64,"lean_binary_sha256":"3"*64}
        lake,lean,turbo=(self.tools[name] for name in ("lake","lean","turbo"))
        project=self.remote_formal+"/project"
        self.add_step("lake-build",[lake,"build","DeviceFilterContracts"],"")
        self.add_step("axiom-audit",[lake,"env",lean,"DeviceFilterContracts.lean"],
            "".join("'"+row["decl"]+"' does not depend on any axioms\n" for row in theorems))
        for name,theorem in zip(assess.DEVICE_FILTER_THEOREMS,theorems):
            self.add_step(name,[turbo,"--json","--no-daemon","check","DeviceFilterContracts.lean","--decl",theorem["decl"],
                "--project-dir",project,"--kernel","standard","--timeout","180"],json.dumps(theorem))
        self.add_step("lean-oracle",[lake,"env",lean,"--run","Oracle.lean","30","80","140"],json.dumps(self.rows))
        self.add_step("false-release-control",[lake,"env",lean,project+"/FalseRelease.lean"],
            "error: tactic 'decide' proved DeviceFilterContracts.emitted true false true = 0 is false\n",exit_code=1)
        self.add_step("sorry-control",[turbo,"--json","--no-daemon","check",self.remote_formal+"/sorry-project/SorryControl.lean",
            "--decl","DeviceFilterDeliberateSorry","--project-dir",self.remote_formal+"/sorry-project","--kernel","standard","--timeout","180"],
            "",stderr="Soundness hygiene violation: sorry\n",exit_code=1)
        self.put(self.formal/"project/FalseRelease.lean",b"import DeviceFilterContracts\nexample : DeviceFilterContracts.emitted true false true = 0 := by decide\n")
        self.put(self.formal/"sorry-project/SorryControl.lean",b"import Std\ntheorem DeviceFilterDeliberateSorry : False := by sorry\n")
        self.put(self.formal/"sorry-project/lakefile.toml",b'name = "device-filter-sorry-control"\nversion = "0.1.0"\n[[lean_lib]]\nname = "SorryControl"\n')
        self.put(self.formal/"sorry-project/lean-toolchain",b"leanprover/lean4:v4.35.0\n")
        self.proof["differential"]={"kind":assess.DEVICE_FILTER_FORMAL_KIND,"comparisons":21,"mismatches":0,
            "press_rows":8,"color_rows":8,"layout_rows":5,"lean_stdout_sha256":assess.digest(self.formal/"lean-oracle.stdout"),
            "native_observations_sha256":self.positive["native_observations"]["sha256"],"actual_native_layout_arguments":dict(self.arguments)}
        self.rebind_native();self.rebind_formal()

    @staticmethod
    def put(path,data):path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)

    @staticmethod
    def json_bytes(value):return (json.dumps(value,indent=2)+"\n").encode()

    @staticmethod
    def observation_line(row):
        if row["kind"]=="press":
            return "MODEL_PRESS "+" ".join(f"{key}={int(row[key])}" for key in ("old","next","hit","pressed","emitted"))
        if row["kind"]=="color":
            return "MODEL_COLOR "+" ".join(f"{key}={int(row[key])}" for key in ("pressed","hover","selected","background","foreground"))
        return (f"MODEL_LAYOUT stage={row['stage']} widths={','.join(map(str,row['widths'])) or '-'} "
                f"row_height={row['row_height']} width={row['width']} height={row['height']}")

    def add_step(self,name,command,stdout,stderr="",exit_code=0):
        for stream,text in (("stdout",stdout),("stderr",stderr)):self.put(self.formal/(name+"."+stream),text.encode())
        self.proof["steps"].append({"name":name,"command":command,"exit_code":exit_code,
            "stdout":self.remote_formal+"/"+name+".stdout","stderr":self.remote_formal+"/"+name+".stderr",
            "stdout_sha256":assess.digest(self.formal/(name+".stdout")),"stderr_sha256":assess.digest(self.formal/(name+".stderr"))})

    def step(self,name):return next(item for item in self.proof["steps"] if item["name"]==name)

    def rebind_native(self):
        self.native_command["log_sha256"]=assess.digest(self.native/"run.log")
        self.put(self.native/"run.log.command.json",self.json_bytes(self.native_command))
        self.positive["native_observations"]["sha256"]=assess.digest(self.native/"native-observations.json")
        self.proof["native_observations"]["sha256"]=self.positive["native_observations"]["sha256"]
        self.proof["differential"]["native_observations_sha256"]=self.positive["native_observations"]["sha256"]
        self.positive["artifact_sha256"]={str(path.relative_to(self.native)):assess.digest(path)
            for path in self.native.rglob("*") if path.is_file() and path.name!="results.json"}
        self.put(self.native/"results.json",self.json_bytes(self.positive))
        self.record["report_sha256"]=assess.digest(self.native/"results.json")
        self.proof["native_report_sha256"]=self.record["report_sha256"]

    def rebind_formal(self):
        for step in self.proof["steps"]:
            for stream in ("stdout","stderr"):step[stream+"_sha256"]=assess.digest(self.formal/(step["name"]+"."+stream))
        self.proof["differential"]["lean_stdout_sha256"]=assess.digest(self.formal/"lean-oracle.stdout")
        self.proof["artifact_sha256"]={str(path.relative_to(self.formal)):assess.digest(path)
            for path in self.formal.rglob("*") if path.is_file() and path.name!="RESULT.json"}

    def validate(self,native_runs=None):
        self.put(self.path,self.json_bytes(self.proof))
        runs=[(self.positive,self.sources,self.record)] if native_runs is None else native_runs
        return assess.validate_formal(self.path,runs)

    def test_complete_synthetic_evidence_uses_no_snapshot_execution(self):
        result=self.validate()
        self.assertEqual((result["theorems"],result["native_comparisons"],result["checked_process_outputs"]),(8,21,26))
        self.assertEqual(result["comparison_kind"],assess.DEVICE_FILTER_FORMAL_KIND)
        self.assertEqual(result["actual_native_layout_arguments"],self.arguments)
        self.assertFalse(result["whole_cpp_refinement_proved"])
        self.assertEqual(result["current_fixture_changes"],[])

    def test_native_report_must_be_unique_and_prevalidated(self):
        with self.assertRaisesRegex(ValueError,"not validated"):self.validate([])
        with self.assertRaisesRegex(ValueError,"unique validated"):
            self.validate([(self.positive,self.sources,self.record)]*2)

    def test_native_positive_and_control_completion_are_required(self):
        for key,value in (("status","failed"),("verification_complete",False),("selected_profile_complete",False),
                          ("mutation_checks_skipped",True),("cases_passed",9),("assertions_passed",244),("mutants_rejected",19)):
            with self.subTest(key=key):
                old=self.positive[key];self.positive[key]=value;self.rebind_native()
                with self.assertRaises(ValueError):self.validate()
                self.positive[key]=old;self.rebind_native()

    def test_actual_native_command_must_pass_without_timeout_or_interruption(self):
        for key,value in (("returncode",1),("returncode",True),("timed_out",True),("interrupted","KeyboardInterrupt")):
            with self.subTest(key=key,value=value):
                old=self.native_command[key];self.native_command[key]=value;self.rebind_native()
                with self.assertRaisesRegex(ValueError,"native process"):self.validate()
                self.native_command[key]=old;self.rebind_native()

    def test_native_command_and_log_must_identify_the_exact_binary(self):
        self.put(self.native/"run.log",(self.native/"run.log").read_bytes().replace(self.recorded_binary.encode(),b"env /different/binary",1))
        self.rebind_native()
        with self.assertRaisesRegex(ValueError,"bound executable"):self.validate()

    def test_changed_native_binary_or_report_is_rejected(self):
        binary=self.native/"test_device_filter";old=binary.read_bytes();binary.write_bytes(old+b"changed")
        with self.assertRaisesRegex(ValueError,"changed"):self.validate()
        binary.write_bytes(old)
        self.put(self.native/"results.json",b"{}\n")
        with self.assertRaisesRegex(ValueError,"report changed"):self.validate()

    def test_remote_report_and_observation_paths_cannot_substitute_another_run(self):
        for field in ("native_report","native_observations"):
            with self.subTest(field=field):
                old=copy.deepcopy(self.proof[field])
                if field=="native_report":self.proof[field]="/different/results.json"
                else:self.proof[field]["path"]=self.remote+"/mutants/fake/native-observations.json"
                with self.assertRaisesRegex(ValueError,"path differs|declaration differs"):self.validate()
                self.proof[field]=old

    def test_native_observation_missing_reordered_unknown_and_wrong_case_fail(self):
        path=self.native/"run.log";original=path.read_text();rows=[line for line in original.splitlines() if line.startswith("MODEL_")]
        variants=[original.replace(rows[0]+"\n","",1),original.replace(rows[0],"TEMP",1).replace(rows[1],rows[0],1).replace("TEMP",rows[1],1),
                  original.replace(rows[0],"MODEL_UNKNOWN 1",1),original.replace(rows[0]+"\n","",1)+rows[0]+"\n"]
        for text in variants:
            with self.subTest(text=text[-80:]):
                path.write_text(text);self.rebind_native()
                with self.assertRaises(ValueError):self.validate()
        path.write_text(original);self.rebind_native()

    def test_native_case_order_profile_and_assertion_census_are_exact(self):
        path=self.native/"run.log";original=path.read_text()
        for before,after in (("cairo-public-v1","cairo-public-v2"),("CASE native_construction_and_public_state","CASE unexpected"),
                             ("CASE_ASSERTIONS native_construction_and_public_state 10","CASE_ASSERTIONS native_construction_and_public_state 11")):
            with self.subTest(before=before):
                path.write_text(original.replace(before,after));self.rebind_native()
                with self.assertRaises(ValueError):self.validate()
        path.write_text(original);self.rebind_native()

    def test_typed_native_observation_json_cannot_coerce_or_add_fields(self):
        for change in (lambda row:row.update(old=0),lambda row:row.update(emitted=0.0),lambda row:row.update(extra=True)):
            observed=copy.deepcopy(self.observed);change(observed["rows"][0])
            self.put(self.native/"native-observations.json",self.json_bytes(observed));self.rebind_native()
            with self.assertRaisesRegex(ValueError,"typed observations"):self.validate()

    def test_typed_Lean_rows_cannot_coerce_reorder_omit_or_change_results(self):
        variants=[]
        for key,value in (("old",0),("emitted",False),("emitted",1),("extra",True)):
            rows=copy.deepcopy(self.rows);rows[0][key]=value;variants.append(rows)
        variants.extend([self.rows[1:],[self.rows[1],self.rows[0],*self.rows[2:]]])
        for rows in variants:
            self.put(self.formal/"lean-oracle.stdout",self.json_bytes(rows));self.rebind_formal()
            with self.assertRaisesRegex(ValueError,"typed native and Lean"):self.validate()

    def test_duplicate_and_nonfinite_observation_JSON_are_rejected(self):
        self.put(self.native/"native-observations.json",self.json_bytes(self.observed).replace(b'"schema_version": 1',b'"schema_version": 1, "schema_version": 1',1))
        self.rebind_native()
        with self.assertRaisesRegex(ValueError,"Duplicate JSON"):self.validate()

    def test_duplicate_and_nonfinite_Lean_JSON_are_rejected(self):
        for data in (self.json_bytes(self.rows).replace(b'"old": false',b'"old": false, "old": false',1),
                     self.json_bytes(self.rows).replace(b'"emitted": 0',b'"emitted": NaN',1)):
            self.put(self.formal/"lean-oracle.stdout",data);self.rebind_formal()
            with self.assertRaisesRegex(ValueError,"Duplicate JSON|Nonfinite JSON"):self.validate()

    def test_bounded_native_layout_input_sequence_is_enforced(self):
        path=self.native/"run.log";original=path.read_text()
        for before,after in (("widths=140,80","widths=80,140"),("row_height=30","row_height=257"),
                             ("widths=80,140","widths=80,4097"),("stage=cleared","stage=other")):
            path.write_text(original.replace(before,after));self.rebind_native()
            with self.assertRaises(ValueError):self.validate()
        path.write_text(original);self.rebind_native()

    def test_actual_layout_arguments_and_oracle_argv_must_match(self):
        self.proof["differential"]["actual_native_layout_arguments"]["row_height"]=31
        with self.assertRaisesRegex(ValueError,"actual native inputs"):self.validate()
        self.proof["differential"]["actual_native_layout_arguments"]=dict(self.arguments)
        self.step("lean-oracle")["command"][-1]="141"
        with self.assertRaisesRegex(ValueError,"formal command differs"):self.validate()

    def test_counts_and_comparison_summaries_are_typed_and_exact(self):
        for key,value in (("comparisons",20),("press_rows",True),("color_rows",7),("layout_rows",4),("mismatches",1)):
            old=self.proof["differential"][key];self.proof["differential"][key]=value
            with self.assertRaises(ValueError):self.validate()
            self.proof["differential"][key]=old
        self.proof["native_comparisons"][0]["index"]=False
        with self.assertRaisesRegex(ValueError,"comparison summaries"):self.validate()

    def test_native_and_proof_snapshots_are_required_even_with_current_files(self):
        path=self.native/"fixture"/self.fixture;path.write_bytes(b"changed captured fixture")
        self.rebind_native()
        with self.assertRaisesRegex(ValueError,"source snapshot"):self.validate()

    def test_original_compiler_source_provenance_is_required(self):
        self.positive["original_dependencies_sha256"]={};self.rebind_native()
        with self.assertRaisesRegex(ValueError,"compiler provenance"):self.validate()

    def test_changed_captured_original_source_is_rejected(self):
        (self.native/"source"/self.source).write_bytes(b"changed original snapshot");self.rebind_native()
        with self.assertRaisesRegex(ValueError,"source snapshot"):self.validate()

    def test_project_proof_snapshot_cannot_be_replaced_by_other_same_named_file(self):
        (self.formal/"project/Oracle.lean").unlink();self.rebind_formal()
        self.put(self.formal/"elsewhere/Oracle.lean",b"// Synthetic proof input. Never compiled or verified.\n");self.rebind_formal()
        with self.assertRaisesRegex(ValueError,"project snapshot differs"):self.validate()

    def test_current_proof_changes_remain_visible_with_exact_historic_snapshot(self):
        path="tests/flashforge/device_filter/contracts/Oracle.lean"
        (self.root/path).write_bytes(b"current revision differs\n")
        result=self.validate();self.assertEqual(result["current_fixture_changes"],[path])
        self.assertFalse(result["whole_cpp_refinement_proved"])

    def test_formal_process_census_and_order_are_exact(self):
        self.proof["steps"][0],self.proof["steps"][1]=self.proof["steps"][1],self.proof["steps"][0]
        with self.assertRaisesRegex(ValueError,"process order"):self.validate()

    def test_recorded_stream_paths_must_identify_the_actual_formal_job(self):
        self.step("lean-oracle")["stdout"]="/different/lean-oracle.stdout"
        with self.assertRaisesRegex(ValueError,"stream path differs"):self.validate()

    def test_all_positive_formal_processes_must_pass(self):
        for name in ("lake-build","axiom-audit","lean-oracle",assess.DEVICE_FILTER_THEOREMS[0]):
            self.step(name)["exit_code"]=1
            with self.assertRaises(ValueError):self.validate()
            self.step(name)["exit_code"]=0

    def test_timed_out_or_interrupted_formal_process_cannot_pass(self):
        for key,value in (("timed_out",True),("interrupted","KeyboardInterrupt")):
            self.step("lean-oracle")[key]=value
            with self.assertRaisesRegex(ValueError,"incomplete formal process"):self.validate()
            del self.step("lean-oracle")[key]

    def test_standard_kernel_exact_declaration_and_no_admission_gates_remain(self):
        theorem=self.proof["theorems"][0]
        for key,value in (("kernel_engine","unchecked"),("kernel_requested","unchecked"),("used_sorry",True),("sorry_count",1)):
            old=theorem[key];theorem[key]=value
            with self.assertRaises(ValueError):self.validate()
            theorem[key]=old
        theorem["allow_sorry"]=True
        self.put(self.formal/(assess.DEVICE_FILTER_THEOREMS[0]+".stdout"),self.json_bytes(theorem));self.rebind_formal()
        with self.assertRaisesRegex(ValueError,"permissive theorem"):self.validate()

    def test_axiom_audit_cannot_admit_or_hide_assumptions(self):
        self.proof["axiom_audit"]["allowed_axioms"].append("sorryAx")
        with self.assertRaisesRegex(ValueError,"unapproved axiom"):self.validate()
        self.proof["axiom_audit"]["allowed_axioms"].remove("sorryAx")
        path=self.formal/"axiom-audit.stdout"
        path.write_text(path.read_text().replace("does not depend on any axioms","depends on axioms: [hidden.assumption]",1));self.rebind_formal()
        with self.assertRaisesRegex(ValueError,"Saved axiom audit differs"):self.validate()

    def test_changed_formal_stream_or_unbound_artifact_is_rejected(self):
        path=self.formal/"lean-oracle.stdout";path.write_bytes(path.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"process output changed"):self.validate()
        self.rebind_formal();del self.proof["artifact_sha256"]["lean-oracle.stdout"]
        with self.assertRaisesRegex(ValueError,"stream lacks"):self.validate()

    def test_both_exact_negative_controls_are_mandatory(self):
        for key in ("false_theorem_rejected","deliberate_sorry_rejected","sorry_control_rejected"):
            self.proof[key]=False
            with self.assertRaisesRegex(ValueError,"both exact negative"):self.validate()
            self.proof[key]=True

    def test_crash_or_success_is_not_semantic_negative_rejection(self):
        for name in ("false-release-control","sorry-control"):
            for value in (0,-6):
                self.step(name)["exit_code"]=value
                with self.assertRaisesRegex(ValueError,"process outcome"):self.validate()
            self.step(name)["exit_code"]=1

    def test_false_control_source_and_semantic_diagnostic_are_exact(self):
        path=self.formal/"project/FalseRelease.lean";old=path.read_bytes();path.write_bytes(old.replace(b"= 0",b"= 1"));self.rebind_formal()
        with self.assertRaisesRegex(ValueError,"negative-control source"):self.validate()
        path.write_bytes(old)
        self.put(self.formal/"false-release-control.stdout",b"Missing input file: FalseRelease.lean\n");self.rebind_formal()
        with self.assertRaisesRegex(ValueError,"semantic diagnostic"):self.validate()

    def test_sorry_control_cannot_be_an_unrelated_build_failure(self):
        self.put(self.formal/"sorry-control.stderr",b"Cannot open SorryControl.lean\n");self.rebind_formal()
        with self.assertRaisesRegex(ValueError,"admitted-proof rejection"):self.validate()

    def test_formal_command_flags_and_tool_paths_cannot_change(self):
        command=self.step(assess.DEVICE_FILTER_THEOREMS[0])["command"]
        command[command.index("--no-daemon")]="--allow-sorry"
        with self.assertRaisesRegex(ValueError,"formal command differs"):self.validate()

    def test_toolchain_version_and_hashes_are_bound(self):
        self.proof["turbo_lean_commit"]="0"*40
        with self.assertRaisesRegex(ValueError,"toolchain pin"):self.validate()
        self.proof["turbo_lean_commit"]="cf2b536909b0c2ef1ee006dcea66e55e3e287d3a"
        self.proof["lean_binary_sha256"]="missing"
        with self.assertRaisesRegex(ValueError,"SHA256"):self.validate()

    def test_full_coverage_or_refinement_claims_are_rejected(self):
        for key in ("coverage_credit","universal_cpp_refinement_proved","whole_custom_scope_coverage_claimed"):
            self.proof[key]=True
            with self.assertRaises(ValueError):self.validate()
            self.proof[key]=False


if __name__=="__main__":unittest.main(verbosity=2)
