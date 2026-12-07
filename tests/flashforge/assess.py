#!/usr/bin/env python3
"""Verify fresh evidence and report coverage without granting credit to absent code."""
from __future__ import annotations
import argparse
import functools
import gzip
import hashlib
import json
from pathlib import Path
import posixpath
import re
import shlex
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASELINE=json.loads((HERE/"baseline.json").read_text())

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def require(value,message):
    if not value:raise ValueError(message)
def safe_path(base,name):
    require(isinstance(name,str) and bool(name),"Evidence path must be a nonempty string")
    name=name.replace("\\","/")
    require(".." not in name.split("/"),"Evidence path contains parent traversal: "+name)
    require(re.match(r"^[A-Za-z]:",name) is None,"Evidence artifact path contains a drive: "+name)
    path=(base/name).resolve()
    require(path.is_relative_to(base.resolve()),"Evidence path escapes its root: "+str(name))
    return path
def in_ranges(line,ranges):return any(a<=line<=b for a,b in ranges)

def hash_value(value,label):
    require(isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) is not None,"Invalid SHA256 binding: "+label)
    return value

def merge_hashes(result,values,label):
    require(isinstance(values,dict),label+" must be a path-to-SHA256 map")
    for path,expected in values.items():
        require(isinstance(path,str) and bool(path),label+" contains an invalid path")
        hash_value(expected,label+":"+path)
        require(path not in result or result[path]==expected,"Conflicting hash bindings: "+path)
        result[path]=expected

def hash_maps(data,keys):
    result={}
    for key in keys:
        if key in data:merge_hashes(result,data[key],key)
    return result

@functools.lru_cache(maxsize=None)
def frozen_source_hash(root,commit,path):
    original=subprocess.run(["git","show",commit+":"+path],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    require(original.returncode==0,"Source is absent from the frozen commit: "+path)
    return hashlib.sha256(original.stdout).hexdigest()

def source_bindings(data,name):
    sources=repository_hashes(hash_maps(data,("production_files_sha256","production_source_sha256","source_sha256")))
    require(bool(sources),name+": no compiled source binding")
    for path,expected in sources.items():
        current=safe_path(ROOT,path)
        require(str(current.relative_to(ROOT))==path,name+": noncanonical source binding: "+path)
        require(digest(current)==expected,name+": original source bytes changed: "+path)
        require(frozen_source_hash(str(ROOT),BASELINE["fork_commit"],path)==expected,name+": source differs from the frozen Git blob: "+path)
    return sources

def source_pin(data,label):
    pins=[data[key] for key in ("source_commit","fork_commit") if key in data]
    require(bool(pins) and all(pin==BASELINE["fork_commit"] for pin in pins),label+": different frozen source pin")

def portable_path(value,allow_parent=False):
    require(isinstance(value,str) and bool(value),"Missing recorded path")
    value=value.replace("\\","/")
    require(allow_parent or ".." not in value.split("/"),"Recorded path contains parent traversal: "+value)
    return posixpath.normpath(value)

def repository_hashes(values):
    normalized={}
    for path,expected in values.items():
        path=portable_path(path)
        require(not path.startswith("/") and re.match(r"^[A-Za-z]:",path) is None,"Source bindings must use repository-relative paths")
        merge_hashes(normalized,{path:expected},"repository sources")
    return normalized

def is_mutant_path(path):
    return any(part.lower() in ("mutant","mutants") for part in portable_path(path,allow_parent=True).split("/"))

def source_path(record,working,sources):
    """Map raw paths only onto already verified original source identities.

    A remote checkout prefix has no authority. The complete repository-relative
    suffix must match exactly one frozen source binding, and callers must first
    verify the raw artifact hash. A matching basename alone grants no credit.
    """
    path=portable_path(record,allow_parent=True)
    if not path.startswith("/") and not re.match(r"^[A-Za-z]:/",path):
        path=posixpath.normpath(portable_path(working,allow_parent=True)+"/"+path)
    if is_mutant_path(path):return None
    matches=[source for source in sources if path==source or path.endswith("/"+source)]
    require(len(matches)<=1,"Ambiguous relocated source identity: "+str(record))
    return matches[0] if matches else None

def artifacts(data):
    result=hash_maps(data,("raw_coverage_artifacts_sha256","artifact_sha256"))
    for key in ("coverage","changed_coverage","full_header_coverage","header_emission_coverage"):
        value=data.get(key,{})
        if isinstance(value,dict):merge_hashes(result,value.get("raw_artifacts",{}),key+".raw_artifacts")
    return result

def fixture_bindings(data):
    fixtures=repository_hashes(hash_maps(data,("fixture_files_sha256","fixture_sha256")))
    legacy=data.get("test_sha256",{})
    if isinstance(legacy,dict):
        merge_hashes(fixtures,repository_hashes({p:h for p,h in legacy.items() if "/" in p.replace("\\","/")}),"test_sha256")
        unresolved=[p for p,h in legacy.items() if "/" not in p.replace("\\","/") and not any(Path(k).name==p and v==h for k,v in fixtures.items())]
        for p,h in legacy.items():hash_value(h,"test_sha256:"+p)
    else:
        hash_value(legacy,"test_sha256")
        unresolved=[] if legacy in fixtures.values() else ["test_sha256 (no recorded path)"]
    for key in ("runner_sha256","native_support_sha256"):
        if key in data:
            hash_value(data[key],key)
            if data[key] not in fixtures.values():unresolved.append(key+" (no recorded path)")
    changes=[]
    for path,expected in fixtures.items():
        require(not Path(path).is_absolute(),"Fixture binding must use a repository-relative path: "+path)
        current=safe_path(ROOT,path)
        if not current.is_file() or digest(current)!=expected:changes.append(path)
    require(bool(fixtures) or bool(unresolved),"No fixture source hashes are recorded")
    return changes,unresolved

def executable_path(folder,record,expected,identities):
    """Resolve an executed binary within this bundle, including relocated runs."""
    hash_value(expected,"executed binary")
    value=portable_path(record);basename=posixpath.basename(value)
    candidates=[]
    for candidate in (folder/Path(value),ROOT/Path(value)):
        candidate=candidate.resolve()
        if candidate.is_relative_to(folder) and candidate.is_file():candidates.append(candidate)
    if not candidates:
        # A remote absolute path is not opened. Its basename and recorded binary
        # hash identify the relocated artifact, which must stay in the bundle.
        candidates=[safe_path(folder,p) for p,h in identities.items() if h==expected and posixpath.basename(portable_path(p))==basename]
        direct=safe_path(folder,basename)
        if direct.is_file():candidates.append(direct)
    candidates=list(dict.fromkeys(candidates))
    require(len(candidates)==1,"Executed binary cannot be uniquely located in evidence: "+record)
    binary=candidates[0]
    require(digest(binary)==expected,"Executed binary changed: "+record)
    relative=str(binary.relative_to(folder))
    require(relative not in identities or identities[relative]==expected,"Conflicting executed binary binding: "+record)
    return {"path":relative,"sha256":expected,"recorded_path":record}

def binary_bindings(data,folder,identities,native):
    declarations=[];hashes=data.get("binary_sha256")
    if isinstance(hashes,dict):
        for path,expected in hashes.items():declarations.append((path,expected))
    elif hashes is not None:
        hash_value(hashes,"binary_sha256")
        if data.get("binary"):declarations.append((data["binary"],hashes))
        else:
            matches=[path for path,expected in identities.items() if expected==hashes]
            require(len(matches)==1,"Executed binary hash has no unique artifact path")
            declarations.append((matches[0],hashes))
    elif data.get("binary"):
        raise ValueError("Executed binary path has no SHA256 binding")
    for record in data.get("native_binaries",{}).values():declarations.append((record["path"],record["sha256"]))
    if not declarations and isinstance(data.get("link_command"),list):
        command=data["link_command"]
        require(command.count("-o")==1 and command.index("-o")+1<len(command),"Cannot identify executed link output")
        path=command[command.index("-o")+1];basename=posixpath.basename(portable_path(path))
        matches=[expected for artifact,expected in identities.items() if posixpath.basename(portable_path(artifact))==basename]
        require(len(matches)==1,"Link output lacks a unique artifact hash")
        declarations.append((path,matches[0]))
    require(not native or bool(declarations),"Native execution lacks a hash-bound binary")
    return [executable_path(folder,path,expected,identities) for path,expected in declarations]

def count(value,label):
    require(type(value) is int and value>=0,"Invalid or negative coverage count: "+label)

def read_raw(artifact,folder,identities):
    decoded=json.loads(gzip.decompress(artifact.read_bytes()))
    require(isinstance(decoded.get("gcc_version"),str) and bool(decoded["gcc_version"].strip()),"Raw profile has no GCC version")
    require(isinstance(decoded.get("format_version"),str) and bool(decoded["format_version"].strip()),"Raw profile has no gcov format version")
    data_file=portable_path(decoded["data_file"],allow_parent=True)
    require(not is_mutant_path(data_file),"Mutant profiles cannot enter positive evidence")
    stem=posixpath.splitext(posixpath.basename(data_file))[0]
    for suffix,label in ((".gcno","compiler notes"),(".gcda","runtime profile")):
        candidates=[path for path in identities if posixpath.basename(portable_path(path))==stem+suffix]
        require(len(candidates)==1,"Raw object lacks unique hash-bound "+label+": "+data_file)
    require(isinstance(decoded.get("files"),list),"Raw gcov file records are missing")
    for source in decoded["files"]:
        portable_path(source["file"],allow_parent=True)
        for line in source["lines"]:
            count(line["count"],"line");count(line["line_number"],"line number")
            for branch in line.get("branches",[]):count(branch["count"],"branch")
        for function in source.get("functions",[]):count(function["execution_count"],"function")
    return decoded

def case_count(data):
    value=data.get("cases",data.get("cases_passed",data.get("cases_run")))
    if not isinstance(value,list):return value
    require(bool(value) and data.get("all_registered_cases_passed") is True,"Case-list evidence did not pass its complete registered suite")
    names=[];assertions=0
    for case in value:
        require(isinstance(case,dict) and case.get("status")=="passed" and type(case.get("exit_code")) is int and case["exit_code"]==0,"Case-list evidence contains a failed execution")
        report=case.get("report");name=case.get("name")
        require(isinstance(name,str) and bool(name) and name not in names,"Case-list evidence has a missing or repeated name")
        require(isinstance(report,dict) and report.get("case")==name and report.get("status")=="passed","Case-list execution report does not identify its passed case")
        require(type(report.get("assertions")) is int and report["assertions"]>0,"Case-list evidence contains no positive assertion count")
        names.append(name);assertions+=report["assertions"]
    registered=data.get("registered_cases")
    require(isinstance(registered,list) and len(registered)==len(names) and set(registered)==set(names),"Case-list evidence differs from its registered case census")
    require(data.get("assertions")==assertions,"Case-list assertion total differs from its executed reports")
    return len(value)

EXACT_MUTATION_STATUS="rejected_by_exact_assertion"
STRICT_EXACT_MUTATION_SUITES=frozenset({"login_controls","toggle_controls","button_controls","choice_controls","progress_controls","ffutils","scroll_controls","ffutils_alloc","static_box","device_filter"})
MUTATION_FAILURE_STATUSES={"rejected","rejected_by_assertion",EXACT_MUTATION_STATUS}
FRAMEWORK_FAILURE=re.compile(r"WX_ASSERT:|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|failed with error|"
    r"Segmentation fault|core dumped|(?:^|\n)Aborted\b|terminate called|TIMEOUT after|"
    r"AddressSanitizer|UndefinedBehaviorSanitizer")

def exact_artifact(folder,record,expected,identities,recorded_root,label):
    """Resolve a complete retained path beneath the positive run's build root.

    A matching basename or digest from another control cannot replace the
    declared source, executable or execution log.
    """
    value=portable_path(record);hash_value(expected,label)
    prefix=recorded_root+"/" if recorded_root else ""
    require(not prefix or value.startswith(prefix),label+": recorded artifact is outside the positive build root")
    relative=value[len(prefix):]
    path=safe_path(folder,relative)
    require(str(path.relative_to(folder))==relative,label+": artifact path is not canonical")
    require(relative in identities,label+": artifact lacks its complete retained path binding")
    require(identities[relative]==expected,label+": artifact SHA256 differs from its retained path binding")
    require(path.is_file() and digest(path)==expected,label+": retained artifact changed or is missing")
    return relative,path

def exact_log(path,recorded_binary,label):
    lines=path.read_text().splitlines()
    require(bool(lines),label+": empty run log")
    command=shlex.split(lines[0])
    require(len(command)==1 and portable_path(command[0])==portable_path(recorded_binary),
            label+": run log command does not identify its bound executable")
    require(FRAMEWORK_FAILURE.search("\n".join(lines)) is None,label+": framework failure is not assertion evidence")
    return lines

def exact_mutation_context(data,folder,identities,binaries):
    label="Exact mutation positive run"
    require(data.get("verification_complete") is True and data.get("mutation_checks_skipped") is False,
            label+": explicit completed verification flags are required")
    suite=data.get("suite")
    require(isinstance(suite,str) and re.fullmatch(r"[A-Za-z0-9_]+",suite) is not None,label+": missing or invalid suite name")
    cases=case_count(data);assertions=data.get("assertions",data.get("assertions_passed"))
    require(type(cases) is int and cases>0 and type(assertions) is int and assertions>0,
            label+": positive case and assertion counts are required")
    require(len(binaries)==1,label+": a unique positive executable is required")
    binary=binaries[0];record=portable_path(binary["recorded_path"]);relative=portable_path(binary["path"])
    require(record==relative or record.endswith("/"+relative),label+": positive executable path cannot identify its build root")
    recorded_root=record[:-len(relative)-1] if record!=relative else ""
    exact_artifact(folder,record,binary["sha256"],identities,recorded_root,label+" binary")
    require("run.log" in identities,label+": original run.log lacks a retained artifact binding")
    log_record=recorded_root+"/run.log" if recorded_root else "run.log"
    _,log=exact_artifact(folder,log_record,identities["run.log"],identities,recorded_root,label+" log")
    lines=exact_log(log,record,label)
    require(not any(re.match(r"^FAIL(?:\s|$)",line) for line in lines),label+": original log contains a failure")
    passes=[(index,line) for index,line in enumerate(lines) if re.match(r"^PASS(?:\s|$)",line)]
    expected=f"PASS {suite} cases={cases} assertions={assertions}"
    require(len(passes)==1 and passes[0][1]==expected,label+": original PASS counts differ from the report")
    completed=[(index,line[5:]) for index,line in enumerate(lines) if line.startswith("CASE ")]
    names=[name for _,name in completed]
    require(len(names)==cases and len(set(names))==cases and all(name.strip() for name in names),
            label+": original CASE census differs from its positive count")
    require(all(index<passes[0][0] for index,_ in completed),label+": original CASE occurs after PASS")
    for path in folder.rglob("*"):
        relative=str(path.relative_to(folder))
        if is_mutant_path(relative):
            require(not relative.endswith((".gcno",".gcda",".gcov.json.gz",".profraw",".profdata"))
                    and path.name!=".coverage" and not path.name.startswith(".coverage."),
                    "Exact mutation evidence must not contain mutant counters: "+relative)
    return suite,names,recorded_root,posixpath.basename(binary["path"])

def validate_exact_mutation(mutation,context,folder,identities,sources):
    suite,cases,recorded_root,binary_name=context
    name=mutation.get("name")
    require(isinstance(name,str) and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*",name) is not None,
            "Exact mutation has an invalid name")
    label="Exact mutation "+name
    require(mutation.get("status")==EXACT_MUTATION_STATUS,label+": explicit exact-assertion status is required")
    require(mutation.get("instrumented") is False,label+": control must be explicitly uninstrumented")
    assertion=mutation.get("expected_assertion")
    require(isinstance(assertion,str) and bool(assertion.strip()) and "\n" not in assertion and "\r" not in assertion,
            label+": expected assertion must be one nonempty line")
    prefix=mutation.get("completed_cases_before_rejection")
    require(type(prefix) is int and 0<=prefix<=len(cases),label+": invalid completed CASE prefix length")
    paths={}
    for field in ("source","binary","run_log"):
        relative,path=exact_artifact(folder,mutation.get(field),mutation.get(field+"_sha256"),
                                     identities,recorded_root,label+" "+field)
        require(posixpath.dirname(relative)=="mutants/"+name,label+": artifact belongs to a different control directory")
        paths[field]=(relative,path)
    source_name=posixpath.basename(paths["source"][0])
    require(sum(posixpath.basename(source)==source_name for source in sources)==1,
            label+": mutation source does not identify a unique frozen target")
    require(posixpath.basename(paths["binary"][0])==binary_name,label+": unexpected mutant executable path")
    require(posixpath.basename(paths["run_log"][0])=="run.log",label+": unexpected mutant run log path")
    require(len({path for _,path in paths.values()})==3,label+": source, binary and log must be distinct artifacts")
    lines=exact_log(paths["run_log"][1],mutation["binary"],label)
    require(not any(re.match(r"^PASS(?:\s|$)",line) for line in lines),label+": rejected control contains PASS")
    failures=[(index,line) for index,line in enumerate(lines) if re.match(r"^FAIL(?:\s|$)",line)]
    pattern=r"FAIL "+re.escape(suite)+r": [1-9][0-9]*: "+re.escape(assertion)
    require(len(failures)==1 and re.fullmatch(pattern,failures[0][1]) is not None,
            label+": run log does not contain exactly the expected assertion failure")
    require(mutation.get("reason")==failures[0][1],label+": failure reason differs from its run log")
    completed=[(index,line[5:]) for index,line in enumerate(lines) if line.startswith("CASE ")]
    require([name for _,name in completed]==cases[:prefix],label+": completed CASE prefix differs from the original run")
    require(all(index<failures[0][0] for index,_ in completed),label+": completed CASE occurs after failure")

def validate_mutations(data,folder,identities,binaries,sources,label):
    if "mutations" in data and "mutation_controls" in data:
        require(data["mutations"]==data["mutation_controls"],label+": conflicting mutation schema records")
    mutations=data.get("mutations",data.get("mutation_controls",[]))
    require(isinstance(mutations,list) and all(isinstance(item,dict) for item in mutations),label+": invalid mutation records")
    strict=data.get("suite") in STRICT_EXACT_MUTATION_SUITES
    exact=[strict or item.get("status")==EXACT_MUTATION_STATUS or "completed_cases_before_rejection" in item for item in mutations]
    require(not strict or bool(mutations),label+": exact mutation controls are missing")
    context=exact_mutation_context(data,folder,identities,binaries) if any(exact) else None
    names=[]
    for mutation,check_exact in zip(mutations,exact):
        status=mutation.get("status")
        if "status" in mutation:
            require(isinstance(status,str) and status in MUTATION_FAILURE_STATUSES,label+": contradictory or unsuccessful mutation status")
        flags=[mutation[key] for key in ("rejected","rejected_by_assertion") if key in mutation]
        require(all(flag is True for flag in flags),label+": a mutation survived or has contradictory rejection flags")
        if check_exact:
            validate_exact_mutation(mutation,context,folder,identities,sources)
            require(mutation["name"] not in names,label+": duplicate exact mutation control")
            names.append(mutation["name"])
        else:
            require(status in MUTATION_FAILURE_STATUSES or bool(flags),label+": a mutation survived or did not fail an assertion")
    return len(mutations)

def validate_run(name,folder):
    folder=folder.resolve()
    report=folder/"results.json"
    if not report.is_file():report=folder/"RESULT.json"
    data=json.loads(report.read_text())
    require(data.get("status")=="passed",name+": execution has not passed")
    if "verification_complete" in data:
        require(data["verification_complete"] is True,name+": explicit verification is incomplete or invalid")
    if "mutation_checks_skipped" in data:
        require(data["mutation_checks_skipped"] is False,name+": mutation checks were skipped or have an invalid completion flag")
    source_pin(data,name)
    require(not data.get("production_source_modified",False),name+": production source was modified")
    require(not data.get("branch_exclusions",[]) and not data.get("source_exclusions",[]) and not data.get("coverage_exclusions",[]),name+": unexplained coverage exclusions")
    platform={"linux":"linux","win32":"windows","windows":"windows","darwin":"macos","macos":"macos"}.get(data.get("platform"))
    require(platform is not None,name+": native platform is missing or unsupported")
    sources=source_bindings(data,name)
    identities=artifacts(data)
    require(bool(identities),name+": no hash-bound raw artifacts")
    for path,expected in identities.items():
        require(digest(safe_path(folder,path))==expected,name+": evidence artifact changed: "+path)
    raw=[]
    for path in identities:
        item=Path(path)
        if item.name.endswith(".gcov.json.gz"):
            require(not any(part in ("mutant","mutants") for part in item.parts),"Mutant profiles cannot enter positive evidence")
            raw.append(safe_path(folder,path))
    require(bool(raw) or "coverage.json" in identities,name+": no raw coverage report")
    compiler_cohorts=set()
    for artifact in raw:
        decoded=read_raw(artifact,folder,identities)
        compiler_cohorts.add((platform,decoded["gcc_version"],decoded["format_version"]))
    if not raw:require(".coverage" in identities,name+": script runtime profile is missing")
    binaries=binary_bindings(data,folder,identities,bool(raw))
    fixture_changes,unresolved_fixtures=fixture_bindings(data)
    # Retain historic-at-run evidence but make changed test sources explicit.
    # A complete current-tree gate will not pass with this discrepancy.
    rejected=validate_mutations(data,folder,identities,binaries,sources,name)
    return data,raw,sources,{"name":name,"directory":str(folder.relative_to(ROOT)) if folder.is_relative_to(ROOT) else str(folder),
        "report_sha256":digest(report),"raw_artifact_count":len(identities),"raw_gcov_files":len(raw),
        "cases":case_count(data),
        "assertions":data.get("assertions",data.get("assertions_passed")),
        "mutants_rejected":rejected,"current_fixture_changes":fixture_changes,"unresolved_fixture_bindings":unresolved_fixtures,
        "platform":platform,"compiler_cohorts":[{"platform":p,"gcc_version":g,"gcov_format":f} for p,g,f in sorted(compiler_cohorts)],
        "executed_binaries":binaries,"status":"passed"}

ALLOWED_AXIOMS={"propext","Classical.choice","Quot.sound"}

def no_admission(record,label):
    if "used_sorry" in record:require(record["used_sorry"] is False,label+": used_sorry was reported")
    if "sorry_count" in record:require(type(record["sorry_count"]) is int and record["sorry_count"]==0,label+": sorry_count is not zero")

def formal_steps(data,folder):
    steps=data.get("steps")
    require(isinstance(steps,list) and bool(steps),"Formal process records are missing")
    verified={}
    for step in steps:
        name=step["name"]
        require(isinstance(name,str) and re.fullmatch(r"[A-Za-z0-9_.-]+",name) is not None,"Invalid formal step name")
        require(name not in verified,"Duplicate formal process record: "+name)
        require(type(step.get("exit_code")) is int,"Formal process exit code is missing: "+name)
        negative=name in ("admitted-proof-control","sorry-control") or (name.startswith("false-") and name.endswith("-control"))
        require(negative or step["exit_code"]==0,"Formal process unexpectedly failed: "+name)
        command=step.get("command")
        require(isinstance(command,list) and bool(command) and all(isinstance(arg,str) for arg in command),"Formal process command is missing: "+name)
        streams={}
        for stream in ("stdout","stderr"):
            expected=hash_value(step[stream+"_sha256"],name+"."+stream)
            path=safe_path(folder,name+"."+stream)
            require(digest(path)==expected,"Formal process output changed: "+name+"."+stream)
            streams[stream]=path.read_bytes()
        verified[name]={**step,**streams}
    return verified

def command_option(command,option):
    require(command.count(option)==1 and command.index(option)+1<len(command),"Missing or repeated formal option: "+option)
    return command[command.index(option)+1]

CORE_CACHE_OUTPUTS={"cache_plain_and_newlines/plain.gcode","cache_reordering/ordered.gcode",
    *{"cache_marker_boundaries/markers-"+str(index) for index in range(4)},
    "cache_marker_boundaries/end-markers","cache_format_error/format-error.gcode"}
CORE_BINDING_OUTPUT="binding_oracle_corpus/bindings.json"

def unique_json(payload):
    def object_pairs(pairs):
        result={}
        for key,value in pairs:
            require(key not in result,"Duplicate JSON object key in comparison corpus: "+key)
            result[key]=value
        return result
    def constant(value):raise ValueError("Nonfinite JSON value in comparison corpus: "+value)
    return json.loads(payload,object_pairs_hook=object_pairs,parse_constant=constant)

def canonical_json(value):
    # This is a typed JSON-value comparison, never a claim about source bytes.
    # Canonical JSON also prevents Python's False == 0 coercion from passing.
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

DEVICE_FILTER_FORMAL_KIND="original-native-device-filter-public-observations-v1"
DEVICE_FILTER_THEOREMS=("identical_press_has_no_event","outside_has_no_event","pressing_has_no_release_event",
    "inside_release_emits_once","pressed_color_has_priority","hover_color_has_priority",
    "empty_layout_retains_border","layout_height_counts_rows")
DEVICE_FILTER_CASES=("native_construction_and_public_state","native_font_metrics_and_original_elision",
    "clone_preserves_custom_payload_and_characterizes_base_reset","all_press_hit_transitions_and_invalid_flag_characterization",
    "status_storage_and_queued_display_payload","native_color_precedence_and_rectangular_corner_flags",
    "native_hide_resets_transients_and_retains_selection","linux_popup_empty_and_maximum_width_layout",
    "clear_readd_direct_dismiss_and_native_outside_dismiss","native_owner_and_queued_event_cleanup")
DEVICE_FILTER_ASSERTIONS=(10,10,9,48,14,112,13,8,17,4)
DEVICE_FILTER_PROOF_FILES=tuple("tests/flashforge/device_filter/"+name for name in
    ("contracts/DeviceFilterContracts.lean","contracts/Oracle.lean","contracts/lakefile.toml",
     "contracts/lean-toolchain","contracts/TOOLCHAIN_PIN.json","contracts/run.py","observations.py"))

def device_filter_observation_rows(lines):
    """Read the declared native protocol directly, without importing a snapshot."""
    rows=[];positions=[]
    for position,line in enumerate(lines):
        if not line.startswith("MODEL_"):continue
        if match:=re.fullmatch(r"MODEL_PRESS old=([01]) next=([01]) hit=([01]) pressed=([01]) emitted=([0-9]+)",line):
            old,nxt,hit,pressed,emitted=map(int,match.groups())
            row={"kind":"press","old":bool(old),"next":bool(nxt),"hit":bool(hit),"pressed":bool(pressed),"emitted":emitted}
        elif match:=re.fullmatch(r"MODEL_COLOR pressed=([01]) hover=([01]) selected=([01]) background=([0-9]+) foreground=([0-9]+)",line):
            pressed,hover,selected,background,foreground=map(int,match.groups())
            require(background<=0xffffff and foreground<=0xffffff,"DeviceFilter native RGB observation is out of range")
            row={"kind":"color","pressed":bool(pressed),"hover":bool(hover),"selected":bool(selected),
                 "background":background,"foreground":foreground}
        elif match:=re.fullmatch(r"MODEL_LAYOUT stage=([a-z_]+) widths=(-|[1-9][0-9]*(?:,[1-9][0-9]*)*) row_height=([1-9][0-9]*) width=([1-9][0-9]*) height=([1-9][0-9]*)",line):
            stage,widths,height,width,result_height=match.groups()
            values=[] if widths=="-" else list(map(int,widths.split(",")))
            require(len(values)<=2 and all(value<=4096 for value in values) and int(height)<=256,
                    "DeviceFilter native layout inputs exceed the bounded domain")
            row={"kind":"layout","stage":stage,"widths":values,"row_height":int(height),"width":int(width),"height":int(result_height)}
        else:raise ValueError("Malformed or unknown DeviceFilter native observation")
        rows.append(row);positions.append(position)
    require(len(rows)==21 and [row["kind"] for row in rows]==["press"]*8+["color"]*8+["layout"]*5,
            "DeviceFilter requires exactly 21 ordered native observations")
    domain=[(a,b,c) for a in (False,True) for b in (False,True) for c in (False,True)]
    require([(row["old"],row["next"],row["hit"]) for row in rows[:8]]==domain,"DeviceFilter press-input census or order differs")
    require([(row["pressed"],row["hover"],row["selected"]) for row in rows[8:16]]==domain,"DeviceFilter color-input census or order differs")
    layouts=rows[16:]
    require([row["stage"] for row in layouts]==["empty","two_rows","cleared","readded_one","readded_two"],
            "DeviceFilter layout stage order differs")
    require(len(layouts[1]["widths"])==2,"DeviceFilter layout has no actual wide/narrow pair")
    wide,narrow=layouts[1]["widths"];height=layouts[1]["row_height"]
    require(wide>narrow and [row["widths"] for row in layouts]==[[],[wide,narrow],[],[narrow],[narrow,wide]]
            and all(row["row_height"]==height for row in layouts),"DeviceFilter native layout inputs differ across stages")
    observed={"schema_version":1,"suite":"device_filter","rows":rows,
        "oracle_arguments":{"row_height":height,"narrow_width":narrow,"wide_width":wide},
        "values_are_native_observations":True,"expected_results_computed_by_reader":False,
        "formal_verification_complete":False,"universal_cpp_refinement_proved":False,"coverage_credit":False}
    return observed,positions

def device_filter_native_comparison(data,differential,steps,positive,native_report,folder):
    """Bind this finite model to the complete validated original native run."""
    label="DeviceFilter formal correspondence"
    require(native_report is not None and positive is not None,label+": a validated native positive report is required")
    require(data.get("suite")=="device_filter_contracts" and positive.get("suite")=="device_filter",label+": wrong suite")
    require(positive.get("status")=="passed" and native_report.get("status")=="passed"
            and positive.get("verification_complete") is True and positive.get("selected_profile_complete") is True
            and positive.get("mutation_checks_skipped") is False,label+": native verification is incomplete")
    for key,expected in (("cases_passed",10),("assertions_passed",245),("mutants_rejected",20)):
        require(type(positive.get(key)) is int and positive[key]==expected,label+": native census differs: "+key)
    require(native_report.get("cases")==10 and native_report.get("assertions")==245
            and native_report.get("mutants_rejected")==20,label+": validated native census differs")
    require(positive.get("execution_profile")=="linux-wxgtk3.2.4-cairo-public-v1" and native_report.get("platform")=="linux",
            label+": native execution profile differs")
    require(data.get("universal_cpp_refinement_proved") is False and data.get("whole_custom_scope_coverage_claimed") is False,
            label+": finite observations cannot claim whole C++ refinement or coverage")
    require(data.get("coverage_credit") is False,label+": the formal runner cannot grant its own coverage credit")
    require(canonical_json(unique_json((folder/"RESULT.json").read_bytes()))==canonical_json(data),label+": formal report bytes differ")
    identities=artifacts(positive);native_folder=(ROOT/native_report["directory"]).resolve()
    report_path=native_folder/"results.json"
    require(digest(report_path)==native_report["report_sha256"]==data["native_report_sha256"],label+": native report changed")
    require(canonical_json(unique_json(report_path.read_bytes()))==canonical_json(positive),label+": native report differs from its validated data")
    binaries=native_report.get("executed_binaries",[])
    require(len(binaries)==1 and binaries[0]["path"]=="test_device_filter",label+": a unique original native binary is required")
    binary=binaries[0];record=portable_path(binary["recorded_path"])
    require(record=="test_device_filter" or record.endswith("/test_device_filter"),label+": native binary path differs")
    recorded_root=record[:-len("/test_device_filter")] if record!="test_device_filter" else ""
    prefix=recorded_root+"/" if recorded_root else ""
    require(positive.get("binary")==record and positive.get("binary_sha256")==binary["sha256"]==data["native_binary_sha256"],
            label+": native binary declaration differs")
    exact_artifact(native_folder,record,binary["sha256"],identities,recorded_root,label+" binary")
    require(portable_path(data.get("native_report"))==prefix+"results.json",label+": recorded native report path differs")
    _,log=exact_artifact(native_folder,prefix+"run.log",identities.get("run.log"),identities,recorded_root,label+" log")
    lines=exact_log(log,record,label)
    require(not any(line.startswith(("FAIL ","HARNESS_ERROR ")) for line in lines),label+": native transcript contains a failure")
    require([line for line in lines if line.startswith("PROFILE ")]==[
        "PROFILE device_filter linux-wxgtk3.2.4-cairo-public-v1 ndebug=1 scale=1"],label+": native profile marker differs")
    require([line for line in lines if line.startswith("PASS ")]==["PASS device_filter cases=10 assertions=245"],label+": native PASS differs")
    cases=[(index,line[5:]) for index,line in enumerate(lines) if line.startswith("CASE ")]
    require([name for _,name in cases]==list(DEVICE_FILTER_CASES),label+": native case order differs")
    require([line for line in lines if line.startswith("CASE_ASSERTIONS ")]==[
        f"CASE_ASSERTIONS {name} {count}" for name,count in zip(DEVICE_FILTER_CASES,DEVICE_FILTER_ASSERTIONS)],
        label+": native per-case assertion counts differ")
    require(all(index<lines.index("PASS device_filter cases=10 assertions=245") for index,_ in cases),label+": native CASE follows PASS")
    commands=[item for item in positive.get("commands",[]) if item.get("command")==[record]]
    require(len(commands)==1,label+": original native command receipt is missing or ambiguous")
    command=commands[0]
    require(type(command.get("returncode")) is int and command["returncode"]==0 and command.get("timed_out") is False
            and command.get("interrupted") is None,label+": original native process did not complete successfully")
    require(command.get("log")==prefix+"run.log" and command.get("log_sha256")==identities["run.log"],label+": native command/log binding differs")
    _,command_path=exact_artifact(native_folder,prefix+"run.log.command.json",identities.get("run.log.command.json"),
                                  identities,recorded_root,label+" command receipt")
    require(canonical_json(unique_json(command_path.read_bytes()))==canonical_json(command),label+": native command receipt changed")

    observed,positions=device_filter_observation_rows(lines)
    for position,case_index in zip(positions,[3]*8+[5]*8+[7]*2+[8]*3):
        require(cases[case_index-1][0]<position<cases[case_index][0],label+": native observation is outside its actual case")
    observation_hash=hash_value(differential.get("native_observations_sha256"),label+" observations")
    for declared in (positive.get("native_observations",{}),data.get("native_observations",{})):
        require(isinstance(declared,dict) and declared.get("sha256")==observation_hash and declared.get("path")==prefix+"native-observations.json",
                label+": native observation declaration differs")
    require(type(positive["native_observations"].get("records")) is int and positive["native_observations"]["records"]==21
            and positive["native_observations"].get("formal_verification_complete") is False,label+": native observation metadata differs")
    _,observation_path=exact_artifact(native_folder,prefix+"native-observations.json",observation_hash,identities,recorded_root,label+" observations")
    require(canonical_json(unique_json(observation_path.read_bytes()))==canonical_json(observed),
            label+": saved typed observations differ from the native transcript")
    for key,expected in (("comparisons",21),("mismatches",0),("press_rows",8),("color_rows",8),("layout_rows",5)):
        require(type(differential.get(key)) is int and differential[key]==expected,label+": comparison count differs: "+key)
    require(canonical_json(differential.get("actual_native_layout_arguments"))==canonical_json(observed["oracle_arguments"]),
            label+": model arguments are not the actual native inputs")
    oracle=steps.get("lean-oracle")
    require(oracle is not None and oracle["exit_code"]==0,label+": executable Lean oracle did not pass")
    model_hash=hash_value(differential.get("lean_stdout_sha256"),label+" Lean output")
    require(hashlib.sha256(oracle["stdout"]).hexdigest()==model_hash,label+": Lean output hash differs")
    require(canonical_json(unique_json(oracle["stdout"]))==canonical_json(observed["rows"]),
            label+": exact ordered typed native and Lean rows differ")
    expected_comparisons=[{"index":index,"kind":row["kind"],"matches":True} for index,row in enumerate(observed["rows"])]
    require(canonical_json(data.get("native_comparisons"))==canonical_json(expected_comparisons),label+": comparison summaries differ")

    proof_hashes=repository_hashes(hash_maps(data,("fixture_files_sha256",)))
    require(set(proof_hashes)==set(DEVICE_FILTER_PROOF_FILES),label+": complete original proof/input snapshot set differs")
    native_fixtures=repository_hashes(hash_maps(positive,("fixture_files_sha256","fixture_sha256","test_sha256")))
    fixture="tests/flashforge/device_filter/test_device_filter.cpp"
    require(native_fixtures.get(fixture)==data.get("native_test_sha256"),label+": native test source identity differs")
    formal_artifacts=artifacts(data)
    require(bool(formal_artifacts),label+": formal retained artifacts are missing")
    for name,expected in formal_artifacts.items():
        require(digest(safe_path(folder,name))==expected,label+": formal artifact changed: "+name)
    for name,expected in {fixture:data["native_test_sha256"],**proof_hashes}.items():
        require(native_fixtures.get(name)==expected,label+": model/native fixture binding differs: "+name)
        relative="fixture/"+name
        exact_artifact(native_folder,prefix+relative,expected,identities,recorded_root,label+" native source snapshot")
        if name in proof_hashes:
            relative="project/"+posixpath.basename(name)
            require(formal_artifacts.get(relative)==expected and digest(safe_path(folder,relative))==expected,
                    label+": formal project snapshot differs: "+name)
    for name,expected in repository_hashes(data["source_sha256"]).items():
        require(positive.get("original_dependencies_sha256",{}).get(name)==expected,label+": source lacks original compiler provenance")
        exact_artifact(native_folder,prefix+"source/"+name,expected,identities,recorded_root,label+" original source snapshot")

    step_names=["lake-build","axiom-audit",*DEVICE_FILTER_THEOREMS,"lean-oracle","false-release-control","sorry-control"]
    require(list(steps)==step_names,label+": exact formal process order or census differs")
    declarations=["DeviceFilterContracts."+name for name in DEVICE_FILTER_THEOREMS]
    require([item.get("decl") for item in data["theorems"]]==declarations,label+": exact theorem declaration order differs")
    require(data.get("allow_sorry",False) is False and all(item.get("allow_sorry",False) is False for item in data["theorems"]),
            label+": permissive theorem admission")
    first=steps[DEVICE_FILTER_THEOREMS[0]]["command"]
    project=portable_path(command_option(first,"--project-dir"));build_root=posixpath.dirname(project)
    require(project.startswith("/") and posixpath.basename(project)=="project",label+": recorded proof project differs")
    for original in data["steps"]:
        for stream in ("stdout","stderr"):
            require(portable_path(original.get(stream))==build_root+"/"+original["name"]+"."+stream,
                    label+": recorded formal stream path differs")
    turbo=first[0];lake=steps["lake-build"]["command"][0]
    audit_command=steps["axiom-audit"]["command"]
    require(len(audit_command)==4,label+": axiom audit command differs")
    lean=audit_command[2]
    for tool in (turbo,lake,lean):require(portable_path(tool)==tool and tool.startswith("/"),label+": tool path is not canonical absolute")
    expected_commands={"lake-build":[lake,"build","DeviceFilterContracts"],
        "axiom-audit":[lake,"env",lean,"DeviceFilterContracts.lean"],
        "lean-oracle":[lake,"env",lean,"--run","Oracle.lean",*[str(observed["oracle_arguments"][name]) for name in ("row_height","narrow_width","wide_width")]],
        "false-release-control":[lake,"env",lean,project+"/FalseRelease.lean"],
        "sorry-control":[turbo,"--json","--no-daemon","check",build_root+"/sorry-project/SorryControl.lean",
                         "--decl","DeviceFilterDeliberateSorry","--project-dir",build_root+"/sorry-project","--kernel","standard","--timeout","180"]}
    for name,declaration in zip(DEVICE_FILTER_THEOREMS,declarations):
        expected_commands[name]=[turbo,"--json","--no-daemon","check","DeviceFilterContracts.lean","--decl",declaration,
                                 "--project-dir",project,"--kernel","standard","--timeout","180"]
    for name,step in steps.items():
        require(step["command"]==expected_commands[name],label+": actual formal command differs: "+name)
        require(step.get("timed_out",False) is False and step.get("interrupted") is None,label+": incomplete formal process: "+name)
        negative=name in ("false-release-control","sorry-control")
        require(step["exit_code"]>0 if negative else step["exit_code"]==0,label+": incorrect formal process outcome: "+name)
        for stream in ("stdout","stderr"):
            artifact=name+"."+stream
            require(formal_artifacts.get(artifact)==step[stream+"_sha256"],label+": formal stream lacks its artifact binding")
        if name in DEVICE_FILTER_THEOREMS:
            require(canonical_json(unique_json(step["stdout"]))==canonical_json(data["theorems"][DEVICE_FILTER_THEOREMS.index(name)]),
                    label+": theorem output has ambiguous or changed JSON fields")
    require(data.get("false_theorem_rejected") is True and data.get("deliberate_sorry_rejected") is True
            and data.get("sorry_control_rejected") is True,label+": both exact negative controls must reject")
    false_source=b"import DeviceFilterContracts\nexample : DeviceFilterContracts.emitted true false true = 0 := by decide\n"
    sorry_source=b"import Std\ntheorem DeviceFilterDeliberateSorry : False := by sorry\n"
    sorry_project=b'name = "device-filter-sorry-control"\nversion = "0.1.0"\n[[lean_lib]]\nname = "SorryControl"\n'
    for name,expected in (("project/FalseRelease.lean",false_source),("sorry-project/SorryControl.lean",sorry_source),
                          ("sorry-project/lakefile.toml",sorry_project)):
        require(formal_artifacts.get(name)==hashlib.sha256(expected).hexdigest() and safe_path(folder,name).read_bytes()==expected,
                label+": exact negative-control source differs")
    false_diagnostic=(steps["false-release-control"]["stdout"]+steps["false-release-control"]["stderr"]).lower()
    require(b"emitted" in false_diagnostic and b"false" in false_diagnostic and b"decide" in false_diagnostic,
            label+": the false release claim lacks its semantic diagnostic")
    pin=unique_json((folder/"project/TOOLCHAIN_PIN.json").read_bytes())
    require(pin.get("turbo_lean_commit")==data.get("turbo_lean_commit")=="cf2b536909b0c2ef1ee006dcea66e55e3e287d3a"
            and pin.get("lean_toolchain")=="leanprover/lean4:v4.35.0",label+": toolchain pin differs")
    require((folder/"project/lean-toolchain").read_text().strip()==pin["lean_toolchain"]
            and (folder/"sorry-project/lean-toolchain").read_bytes()==(folder/"project/lean-toolchain").read_bytes(),
            label+": original and negative-control toolchains differ")
    require(isinstance(data.get("lean_version"),str) and "version 4.35.0," in data["lean_version"],label+": actual Lean version differs")
    for name in ("turbo_lean_binary_sha256","lean_binary_sha256","lake_binary_sha256"):hash_value(data.get(name),label+" "+name)
    return {"comparison_kind":DEVICE_FILTER_FORMAL_KIND,"lean_output_sha256":model_hash,
        "native_observations_sha256":observation_hash,"native_run_log_sha256":identities["run.log"],
        "press_rows":8,"color_rows":8,"layout_rows":5,"actual_native_layout_arguments":observed["oracle_arguments"],
        "validated_proof_project_snapshots":len(proof_hashes),"validated_native_source_snapshots":len(data["source_sha256"])}

def native_file_corpus(data,differential,steps,positive,native_report):
    require(native_report is not None,"Native file corpus requires an accepted native positive report")
    require(positive.get("all_registered_cases_passed") is True,"Native file corpus requires the complete registered positive suite")
    step=steps.get("lean-oracle")
    require(step is not None and step["exit_code"]==0,"Lean file-corpus oracle did not pass")
    model_hash=hash_value(differential["lean_stdout_sha256"],"Lean file-corpus output")
    require(hashlib.sha256(step["stdout"]).hexdigest()==model_hash,"Lean file-corpus output digest differs")
    rows=unique_json(step["stdout"])
    expected_paths=CORE_CACHE_OUTPUTS|{CORE_BINDING_OUTPUT}
    require(isinstance(rows,list) and len(rows)==9 and all(isinstance(row,dict) for row in rows),"Lean file corpus must contain nine entries")
    require({row.get("path") for row in rows}==expected_paths,"Lean file corpus has missing, duplicate or unexpected paths")
    files=differential.get("native_files")
    require(isinstance(files,list) and len(files)==9 and all(isinstance(item,dict) for item in files),"Native file corpus records are missing")
    require({item.get("path") for item in files}==expected_paths,"Native file corpus has missing, duplicate or unexpected paths")
    if "native_comparisons" in data:require(data["native_comparisons"]==files,"Conflicting native file comparison summaries")
    records={item["path"]:item for item in files}
    identities=artifacts(positive);positive_folder=(ROOT/native_report["directory"]).resolve()
    cache_count=0;binding_count=0;verified_files=[]
    for row in rows:
        path=row["path"];record=records[path];artifact="data/"+path
        require(record.get("native_artifact")==artifact,"Native comparison does not identify its exact positive-run artifact: "+path)
        require(artifact in identities,"Native comparison file lacks a positive-run artifact hash: "+path)
        expected_actual=hash_value(record["actual_sha256"],"native file: "+path)
        require(expected_actual==identities[artifact],"Native comparison hash differs from its positive execution: "+path)
        output=safe_path(positive_folder,artifact)
        require(digest(output)==expected_actual,"Native comparison artifact changed after its positive execution: "+path)
        require(isinstance(row.get("contents"),str),"Lean file-corpus contents are not a string")
        expected=row["contents"].encode()
        require(hashlib.sha256(expected).hexdigest()==hash_value(record["expected_sha256"],"model file: "+path),"Model file contents differ from the comparison record: "+path)
        comparison="json" if path==CORE_BINDING_OUTPUT else "bytes"
        require(row.get("comparison")==comparison and record.get("comparison")==comparison,"Native file comparison mode differs: "+path)
        require(record.get("matches") is True,"Native file comparison was not reported successful: "+path)
        if comparison=="bytes":
            require(output.read_bytes()==expected,"Native cache bytes differ from the saved Lean expectation: "+path)
            cache_count+=1
        else:
            actual_values=unique_json(output.read_bytes());expected_values=unique_json(expected)
            require(isinstance(actual_values,list) and isinstance(expected_values,list) and len(actual_values)==432 and len(expected_values)==432,"Binding JSON corpus must contain 432 rows on both sides")
            actual_canonical=canonical_json(actual_values);expected_canonical=canonical_json(expected_values)
            require(actual_canonical==expected_canonical,"Native binding JSON values differ from the saved Lean expectation")
            require(record.get("binding_rows")==432,"Binding comparison row metadata differs")
            require(hashlib.sha256(actual_canonical).hexdigest()==hash_value(record["canonical_sha256"],"canonical binding values"),"Canonical binding-value digest differs")
            binding_count=len(actual_values)
        verified_files.append({"path":path,"native_artifact":artifact,"actual_sha256":expected_actual,
                               "expected_sha256":record["expected_sha256"],"comparison":comparison})
    require(differential.get("cache_file_comparisons")==cache_count==8 and
            differential.get("binding_row_comparisons")==binding_count==432 and
            differential["comparisons"]==cache_count+binding_count==440,"Native file comparison counts differ from the actual saved corpus")
    return {"comparison_kind":"native-file-corpus-v1","lean_output_sha256":model_hash,
            "cache_file_comparisons":cache_count,"binding_row_comparisons":binding_count,
            "validated_native_files":verified_files}

def validate_formal(path,native_runs):
    """Verify saved process outputs and finite comparison identity, not refinement."""
    path=path.resolve();folder=path.parent;data=json.loads(path.read_text())
    device_filter_kind=isinstance(data.get("differential"),dict) and data["differential"].get("kind")==DEVICE_FILTER_FORMAL_KIND
    require(data.get("status")=="passed","Formal run not passed")
    source_pin(data,"formal")
    require(data.get("kernel_engine")=="standard","Formal kernel differs")
    no_admission(data,"Formal report")
    sources=source_bindings(data,"formal")
    steps=formal_steps(data,folder)
    theorems=data.get("theorems")
    require(isinstance(theorems,list) and bool(theorems),"No verified theorem records")
    declarations={}
    for theorem in theorems:
        declaration=theorem.get("decl")
        require(isinstance(declaration,str) and bool(declaration) and declaration not in declarations,"Missing or duplicate theorem declaration")
        require(theorem.get("status")=="theorem_verified","Theorem lacks fresh verification: "+declaration)
        require(theorem.get("kernel_engine")=="standard","Theorem used a nonstandard kernel: "+declaration)
        if "kernel_requested" in theorem:require(theorem["kernel_requested"]=="standard","Theorem requested a nonstandard kernel")
        no_admission(theorem,declaration)
        matching=[step for step in steps.values() if "--decl" in step["command"] and command_option(step["command"],"--decl")==declaration]
        require(len(matching)==1,"Theorem lacks a unique process record: "+declaration)
        step=matching[0]
        require(step["exit_code"]==0 and command_option(step["command"],"--kernel")=="standard","Theorem process did not pass with the standard kernel")
        require(json.loads(step["stdout"])==theorem,"Saved theorem output differs from its summary: "+declaration)
        declarations[declaration]=theorem
    audit=data.get("axiom_audit",{})
    require(isinstance(audit,dict) and audit.get("sorry_absent") is True,"No independent no-admission audit")
    allowed=audit.get("allowed_axioms")
    require(isinstance(allowed,list) and all(isinstance(x,str) for x in allowed) and set(allowed)<=ALLOWED_AXIOMS,"Formal audit allows an unapproved axiom")
    recorded=audit.get("declarations")
    require(isinstance(recorded,dict) and bool(recorded),"Formal declaration axiom sets are missing")
    reported_axioms={}
    for name,axioms in recorded.items():
        matches=[decl for decl in declarations if decl==name or decl.endswith("."+name)]
        require(len(matches)==1 and matches[0] not in reported_axioms,"Ambiguous or extra axiom-audit declaration: "+name)
        require(isinstance(axioms,list) and all(isinstance(x,str) for x in axioms) and set(axioms)<=set(allowed),"Declaration depends on an unapproved axiom: "+name)
        reported_axioms[matches[0]]=set(axioms)
    require(set(reported_axioms)==set(declarations),"A verified declaration lacks its axiom audit")
    audit_step=steps.get("axiom-audit")
    require(audit_step is not None and audit_step["exit_code"]==0,"Independent axiom-audit process did not pass")
    text=audit_step["stdout"].decode("utf-8");actual_axioms={}
    for match in re.finditer(r"'([^']+)' (?:depends on axioms: \[([^\]]*)\]|does not depend on any axioms)",text):
        declaration=match[1]
        require(declaration not in actual_axioms,"Duplicate saved axiom-audit declaration")
        actual_axioms[declaration]={item.strip() for item in (match[2] or "").split(",") if item.strip()}
    require(actual_axioms==reported_axioms,"Saved axiom audit differs from its summary or declaration set")
    require(all(axioms<=ALLOWED_AXIOMS for axioms in actual_axioms.values()),"Saved audit contains an unapproved axiom")

    proof_hashes=data.get("proof_source_sha256",{})
    require(isinstance(proof_hashes,dict),"Proof source snapshot hashes must be a map")
    for name,expected in proof_hashes.items():
        hash_value(expected,"proof source: "+name)
        require(digest(safe_path(folder,name))==expected,"Proof source snapshot changed: "+name)
    fixture_changes=[]
    if any(key in data for key in ("fixture_files_sha256","fixture_sha256")):
        fixture_changes,unresolved=fixture_bindings(data)
        require(not unresolved,"Formal fixture hashes lack source paths")
        # Current source changes remain visible even when an at-run snapshot exists.
        for name,expected in hash_maps(data,("fixture_files_sha256","fixture_sha256")).items():
            snapshot=safe_path(folder,("project/" if device_filter_kind else "source-snapshot/")+posixpath.basename(portable_path(name)))
            if snapshot.is_file():require(digest(snapshot)==expected,"Formal fixture snapshot changed: "+name)
            elif portable_path(name) in fixture_changes:raise ValueError("Changed formal fixture lacks its at-run source snapshot: "+name)
    else:require(bool(proof_hashes),"Formal proof source identity is absent")

    differential=data.get("differential")
    require(isinstance(differential,dict) and "mismatches" in differential,"Native/model mismatch count is absent")
    require(type(differential["mismatches"]) is int and differential["mismatches"]==0,"Native/model mismatch")
    comparisons=differential.get("comparisons")
    require(type(comparisons) is int and comparisons>0,"No explicit positive native comparison count")
    kind=differential.get("kind","stdout-lines-v1")
    require(kind in ("stdout-lines-v1","native-file-corpus-v1",DEVICE_FILTER_FORMAL_KIND),"Unsupported formal differential kind")

    native_report=None;positive=None
    if "native_report_sha256" in data:
        expected=hash_value(data["native_report_sha256"],"accompanying native report")
        matches=[item for item in native_runs if item[2]["report_sha256"]==expected]
        require(bool(matches),"Accompanying native positive report is not validated")
        if device_filter_kind:require(len(matches)==1,"DeviceFilter comparison needs a unique validated native report")
        positive,positive_sources,native_report=matches[0]
        require(all(positive_sources.get(p)==h for p,h in sources.items()),"Formal and native source identities differ")
        expected_binary=hash_value(data["native_binary_sha256"],"comparison native binary")
        binaries=[binary for binary in native_report["executed_binaries"] if binary["sha256"]==expected_binary]
        require(len(binaries)==1,"Formal comparison binary differs from the validated native execution")
        if "native_test_sha256" in data:
            hashes=hash_maps(positive,("fixture_files_sha256","fixture_sha256","test_sha256") if device_filter_kind else ("fixture_files_sha256","fixture_sha256"))
            require(data["native_test_sha256"] in hashes.values(),"Formal native fixture differs from the validated execution")
    else:
        require(kind!="native-file-corpus-v1","Native file corpus requires an accepted native positive report")
        require(kind!=DEVICE_FILTER_FORMAL_KIND,"Native observations require an accepted native positive report")
        identities=artifacts(data)
        for name,expected in identities.items():require(digest(safe_path(folder,name))==expected,"Formal native artifact changed: "+name)
        binaries=binary_bindings(data,folder,identities,True)
    if kind==DEVICE_FILTER_FORMAL_KIND:
        comparison_details=device_filter_native_comparison(data,differential,steps,positive,native_report,folder)
    elif kind=="native-file-corpus-v1":
        comparison_details=native_file_corpus(data,differential,steps,positive,native_report)
    else:
        outputs=[]
        for engine in ("native","lean"):
            step=steps.get(engine+"-oracle")
            require(step is not None and step["exit_code"]==0,engine+" oracle process did not pass")
            expected=hash_value(differential[engine+"_stdout_sha256"],engine+" differential output")
            require(hashlib.sha256(step["stdout"]).hexdigest()==expected,engine+" differential output digest differs")
            outputs.append(step["stdout"])
        require(outputs[0]==outputs[1],"Saved native and Lean outputs differ")
        corpus_hash=hash_value(differential["corpus_sha256"],"differential corpus")
        corpora=[folder/name for name in ("inputs.txt","corpus.txt") if (folder/name).is_file() and digest(folder/name)==corpus_hash]
        require(len(corpora)==1,"Comparison corpus is missing, ambiguous or changed")
        inputs=[line.split() for line in corpora[0].read_text().splitlines()]
        rows=[line.split() for line in outputs[0].decode("utf-8").splitlines()]
        require(len(inputs)==comparisons and len(rows)==comparisons,"Comparison row count differs from the saved corpus/output")
        require(all(before and len(after)==len(before)+1 and after[:-1]==before for before,after in zip(inputs,rows)),"Native output does not identify the saved corpus in order")

        native_command=portable_path(steps["native-oracle"]["command"][0])
        require(any(native_command==portable_path(binary["recorded_path"]) for binary in binaries),"Native oracle command does not identify the bound executable")
        comparison_details={"corpus_sha256":corpus_hash,"native_output_sha256":differential["native_stdout_sha256"]}

    require(data.get("admitted_proof_rejected",data.get("sorry_control_rejected")) is True,"No rejected admitted-proof control")
    controls=[step for name,step in steps.items() if name in ("admitted-proof-control","sorry-control")]
    require(len(controls)==1 and controls[0]["exit_code"]!=0,"Saved admitted-proof rejection is missing or did not reject an admission")
    rejection=(controls[0]["stdout"]+controls[0]["stderr"]).lower()
    require(b"sorry" in rejection and b"soundness hygiene violation" in rejection,"Saved admitted-proof rejection is missing or did not reject an admission")
    if data.get("false_theorem_rejected"):
        false=[step for name,step in steps.items() if name.startswith("false-") and name.endswith("-control")]
        require(bool(false) and all(step["exit_code"]!=0 and b"false" in (step["stdout"]+step["stderr"]).lower() and b"decide" in (step["stdout"]+step["stderr"]).lower() for step in false),"Saved false-theorem rejection is missing")
    return {"path":str(path),"report_sha256":digest(path),"theorems":len(theorems),"native_comparisons":comparisons,"kernel":"standard",
            "checked_process_outputs":2*len(steps),**comparison_details,
            "native_report_sha256":None if native_report is None else native_report["report_sha256"],
            "current_fixture_changes":fixture_changes,"whole_cpp_refinement_proved":False}

def gate_reasons(report):
    reasons=[]
    if report["invalid_evidence"]:reasons.append("Evidence identity or execution validation failed")
    if report["native"]["unmeasured_nonempty_files"]:reasons.append("Original native source remains without execution evidence")
    if not report["native"]["complete_function_body_inventory"]:reasons.append("An independent complete native function-body denominator is not established")
    if report["native"]["emitted_changed_lines"]["missing"]:reasons.append("Measured changed native lines remain uncovered")
    if report["native"]["emitted_changed_branches"]["missing"]:reasons.append("Measured changed native branch outcomes remain uncovered")
    if report["scripts"]["unmeasured_files"]:reasons.append("Original script or web behavior remains without execution evidence")
    if report["scripts"]["missing_lines"] or report["scripts"]["missing_branches"]:reasons.append("Measured script statements or branches remain uncovered")
    if report["build_or_ci_obligations"]:reasons.append("Build and packaging changes retain unverified integration obligations")
    if report["deletion_obligations"]:reasons.append("Deleted-source behavior retains integration obligations")
    if report["required_platforms_missing"]:reasons.append("Required native platform executions are missing")
    if not report["formal"]["validated_native_comparisons"]:reasons.append("No validated TurboLean/native comparison is attached")
    if any(run["current_fixture_changes"] for run in report["runs"]):reasons.append("Current fixture code differs from a saved passing run")
    if any(run.get("unresolved_fixture_bindings") for run in report["runs"]):reasons.append("Fixture hashes lack explicit source paths")
    if any(item.get("current_fixture_changes") for item in report["formal"]["validated_native_comparisons"]):reasons.append("Current proof fixture code differs from a saved comparison")
    return reasons

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope",type=Path,default=HERE/"scope.json")
    parser.add_argument("--run",action="append",default=[],metavar="NAME=BUILD_DIRECTORY")
    parser.add_argument("--formal",type=Path,action="append",default=[])
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--require-complete",action="store_true")
    args=parser.parse_args();scope=json.loads(args.scope.read_text())
    require(scope["baseline"]==BASELINE,"Contribution scope pins differ")
    files={row["path"]:row for row in scope["files"]}
    candidates={p:r for p,r in files.items() if r["category"]=="native" and r["status"]!="D" and r.get("implementation_provenance",{}).get("kind") in ("custom_or_unresolved_candidate","empty_translation_unit")}
    for path,row in candidates.items():require(digest(ROOT/path)==row["source_sha256"],"Contribution source changed: "+path)
    native={};script={};runs=[];validated_runs=[];invalid=[];platforms=set();seen_raw=set()
    for argument in args.run:
        require("=" in argument,"--run needs NAME=BUILD_DIRECTORY")
        name,folder=argument.split("=",1);folder=Path(folder).resolve()
        try:
            data,raw,sources,record=validate_run(name,folder)
            # Commit a run's coverage only after every artifact and record passes.
            # A bad later file must not leave earlier counters in the aggregate.
            native_delta={};script_delta={};pending_raw=set()
            for artifact in raw:
                identity=(record["platform"],digest(artifact))
                if identity in seen_raw:continue
                pending_raw.add(identity);decoded=json.loads(gzip.decompress(artifact.read_bytes()))
                cohort=(record["platform"],decoded["gcc_version"],decoded["format_version"])
                for source in decoded["files"]:
                    path=source_path(source["file"],decoded.get("current_working_directory","."),sources)
                    if path not in candidates:continue
                    # Included header bodies must also have a source identity, not just a filename in gcov.
                    if path not in sources:continue
                    # A filename with no emitted records provides no execution denominator.
                    if not source["lines"] and not source.get("functions",[]):continue
                    entry=native_delta.setdefault(path,{"lines":{},"branches":{},"emitted_functions":set(),"executed_functions":set(),"runs":set()})
                    entry["runs"].add(name);ranges=candidates[path]["changed_line_ranges"]
                    for line in source["lines"]:
                        number=line["line_number"]
                        if not in_ranges(number,ranges):continue
                        require(line["count"]>=0,"Negative coverage count")
                        entry["lines"][number]=entry["lines"].get(number,False) or line["count"]>0
                        for ordinal,branch in enumerate(line.get("branches",[])):
                            key=(line.get("function_name",""),number,branch.get("source_block_id"),branch.get("destination_block_id"),ordinal,bool(branch.get("throw")),bool(branch.get("fallthrough")),cohort)
                            require(branch["count"]>=0,"Negative branch count")
                            entry["branches"][key]=entry["branches"].get(key,False) or branch["count"]>0
                    for function in source.get("functions",[]):
                        if any(function["start_line"]<=b and function["end_line"]>=a for a,b in ranges):
                            entry["emitted_functions"].add((cohort,function["name"]))
                            if function["execution_count"]>0:entry["executed_functions"].add((cohort,function["name"]))
            if "coverage.json" in artifacts(data) and not raw:
                coverage=json.loads((folder/"coverage.json").read_text())
                for source_file,item in coverage.get("files",{}).items():
                    require(not item.get("excluded_lines"),"Script coverage excluded source statements")
                    path=source_path(source_file,".",sources)
                    if path not in files or path not in sources:continue
                    row=files[path];ranges=row.get("changed_line_ranges",[])
                    entry=script_delta.setdefault(path,{"lines":{},"branches":{},"runs":set()});entry["runs"].add(name)
                    for covered,key in ((True,"executed_lines"),(False,"missing_lines")):
                        for line in item.get(key,[]):
                            if in_ranges(line,ranges):entry["lines"][line]=entry["lines"].get(line,False) or covered
                    for covered,key in ((True,"executed_branches"),(False,"missing_branches")):
                        for arc in item.get(key,[]):
                            if in_ranges(arc[0],ranges):entry["branches"][tuple(arc)]=entry["branches"].get(tuple(arc),False) or covered
            for aggregate,delta in ((native,native_delta),(script,script_delta)):
                for path,entry in delta.items():
                    if path not in aggregate:aggregate[path]=entry;continue
                    target=aggregate[path]
                    for key,values in entry.items():
                        if isinstance(values,set):target[key].update(values)
                        else:
                            for location,covered in values.items():target[key][location]=target[key].get(location,False) or covered
            runs.append(record);validated_runs.append((data,sources,record));seen_raw.update(pending_raw)
            if native_delta:platforms.add(record["platform"])
        except (OSError,EOFError,ValueError,KeyError,TypeError) as error:invalid.append({"name":name,"error":str(error)})
    native_rows=[]
    for path,row in candidates.items():
        entry=native.get(path);empty=row.get("source_lines")==0
        output={"path":path,"source_sha256":row["source_sha256"],"status":"measured_emitted_code" if entry else "empty_source" if empty else "unknown",
                "complete_function_body_inventory":False,"deletion_only_hunks":row["deletion_only_hunks"]}
        if entry:
            output.update({"emitted_changed_lines":len(entry["lines"]),"covered_changed_lines":sum(entry["lines"].values()),
                "uncovered_changed_lines":sorted(n for n,c in entry["lines"].items() if not c),
                "emitted_changed_branches":len(entry["branches"]),"covered_changed_branches":sum(entry["branches"].values()),
                "uncovered_branch_records":[{"function":k[0],"line":k[1],"source_block":k[2],"destination_block":k[3],"ordinal":k[4],"throw":k[5],"fallthrough":k[6],"platform":k[7][0],"gcc_version":k[7][1],"gcov_format":k[7][2]} for k,c in entry["branches"].items() if not c],
                "emitted_functions":len(entry["emitted_functions"]),"executed_functions":len(entry["executed_functions"]),"runs":sorted(entry["runs"])})
        native_rows.append(output)
    measured=[r for r in native_rows if r["status"]=="measured_emitted_code"]
    lines=sum(r["emitted_changed_lines"] for r in measured);covered_lines=sum(r["covered_changed_lines"] for r in measured)
    branches=sum(r["emitted_changed_branches"] for r in measured);covered_branches=sum(r["covered_changed_branches"] for r in measured)
    script_rows=[{"path":p,"lines":len(e["lines"]),"covered_lines":sum(e["lines"].values()),"missing_lines":[n for n,c in e["lines"].items() if not c],
                  "branches":len(e["branches"]),"covered_branches":sum(e["branches"].values()),"missing_branches":[list(k) for k,c in e["branches"].items() if not c],"runs":sorted(e["runs"])} for p,e in script.items()]
    formal=[]
    for path in args.formal:
        try:
            formal.append(validate_formal(path,validated_runs))
        except (OSError,ValueError,KeyError,TypeError) as error:invalid.append({"name":"formal:"+str(path),"error":str(error)})
    report={"schema_version":1,"status":"incomplete","eligible_for_rebase":False,"baseline":BASELINE,"scope_sha256":digest(args.scope),"assessor_sha256":digest(Path(__file__)),
        "runs":runs,"invalid_evidence":invalid,
        "native":{"candidate_files":len(candidates),"measured_files":len(measured),"unmeasured_nonempty_files":[r["path"] for r in native_rows if r["status"]=="unknown"],
                  "complete_function_body_inventory":False,"whole_scope_line_percent":None,"whole_scope_branch_percent":None,
                  "emitted_changed_lines":{"covered":covered_lines,"total":lines,"missing":lines-covered_lines},
                  "emitted_changed_branches":{"covered":covered_branches,"total":branches,"missing":branches-covered_branches},"files":native_rows},
        "scripts":{"measured_files":len(script_rows),"unmeasured_files":[p for p,r in files.items() if r["category"]=="script_or_web" and r["status"]!="D" and p not in script],
                   "missing_lines":sum(len(r["missing_lines"]) for r in script_rows),"missing_branches":sum(len(r["missing_branches"]) for r in script_rows),"files":script_rows},
        "build_or_ci_obligations":[p for p,r in files.items() if r["category"]=="build_or_ci"],
        "deletion_obligations":[p for p,r in files.items() if r["status"]=="D" or r.get("deletion_only_hunks")],
        "required_platforms_missing":sorted(set(BASELINE["required_platforms"])-platforms),
        "formal":{"validated_native_comparisons":formal,"whole_cpp_refinement_proved":False},
        "measurement_notes":["Only hash-bound raw reports from passed runs enter execution totals. Original source hashes must match both the current tree and the pinned Git blobs.","Changed-line and branch unions cover emitted code only. An absent file or uninstantiated body is unknown, never 100 percent.","Branches and emitted functions are kept in separate recorded-platform/GCC-version/gcov-format cohorts; raw block IDs are not merged across those cohorts.","Raw exception branches are retained, and sanitizer failures and mutants do not receive positive coverage credit.","A relocated source must match an exact validated repository-relative source path; a relocated executable must remain inside its evidence bundle and match its recorded SHA256.","Exact imported implementation is separately recorded with integration obligations.","Full native function-body inventory and platform evidence remain explicit prerequisites."]}
    report["blocking_reasons"]=gate_reasons(report)
    report["eligible_for_rebase"]=not report["blocking_reasons"]
    report["status"]="complete" if report["eligible_for_rebase"] else "incomplete"
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"status":report["status"],"eligible_for_rebase":report["eligible_for_rebase"],"passed_runs":len(runs),"invalid_evidence":invalid,
        "measured_native_files":len(measured),"native_candidate_files":len(candidates),"emitted_changed_lines":report["native"]["emitted_changed_lines"],"emitted_changed_branches":report["native"]["emitted_changed_branches"],"blocking_reasons":report["blocking_reasons"]},indent=2))
    return 2 if args.require_complete and report["blocking_reasons"] else 0
if __name__=="__main__":raise SystemExit(main())
