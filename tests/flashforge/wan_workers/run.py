#!/usr/bin/env python3
"""Run unchanged asynchronous WAN workers with real wx, Boost, files, and crypto."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
SOURCE=ROOT/"src/slic3r/GUI/FlashForge"
TARGETS=["WanDevMaintainThd.cpp","WanDevSendGcodeThd.cpp"]
spec=importlib.util.spec_from_file_location("multicom_helpers",HERE.parent/"multicom/run.py")
helpers=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute(command, log, *, env, cwd=ROOT, **kwargs):
    return helpers.execute(command, log, env=env, cwd=cwd, **kwargs)


def coverage(path,source):
    with gzip.open(path,"rt") as stream: data=json.load(stream)
    files=[item for item in data["files"] if Path(item["file"]).resolve()==source]
    if len(files)!=1: raise RuntimeError("Expected exact original source coverage: "+str(source))
    file=files[0]
    lines={}
    for line in file["lines"]:lines[line["line_number"]]=lines.get(line["line_number"],0)+line["count"]
    branches=[branch for line in file["lines"] for branch in line.get("branches",[])]
    return {"lines":len(lines),"covered_lines":sum(count>0 for count in lines.values()),
            "uncovered_lines":sorted(number for number,count in lines.items() if not count),
            "branches":len(branches),"covered_branches":sum(branch["count"]>0 for branch in branches),
            "uncovered_throw_branches":sum(not branch["count"] and branch.get("throw",False) for branch in branches),
            "uncovered_nonthrow_branches":sum(not branch["count"] and not branch.get("throw",False) for branch in branches),
            "functions":len(file["functions"]),
            "covered_functions":sum(fn["execution_count"]>0 for fn in file["functions"]),
            "function_records":file["functions"],
            "uncovered_branch_records":[dict(branch,line=line["line_number"],function=line.get("function_name"))
                for line in file["lines"] for branch in line.get("branches",[]) if not branch["count"]],
            "branch_exclusions":[]}


def mutation_controls(build,cxx,flags,libraries,support,env):
    directory=build/"mutants"
    directory.mkdir(exist_ok=True)
    original_objects={}
    for name in TARGETS:
        obj=directory/(Path(name).stem+"-original.o")
        execute([cxx,*flags,"-c",str(SOURCE/name),"-o",str(obj)],
                        directory/(Path(name).stem+"-original.log"),env=env)
        original_objects[name]=obj
    variants=[
        ("wrong_app_header",TARGETS[0],"m_appId = appId;","m_appId = platId;","maintenance-priority","state.headers=="),
        ("progress_includes_exact_threshold",TARGETS[1],"progress - inst->m_progress > 0.025",
         "progress - inst->m_progress >= 0.025","send-progress","events.progress=="),
        ("batch_skips_device",TARGETS[1],"i += 30","i += 31","send-batches","events.errors.size()==65"),
        ("wrong_leveling_flag",TARGETS[1],"m_sendGcodeData.levelingBeforePrint = m_comSendGcodeData.levelingBeforePrint;",
         "m_sendGcodeData.levelingBeforePrint = m_comSendGcodeData.flowCalibration;","send-progress","state.uploadFlags=="),
    ]
    results=[]
    for name,target,before,after,selection,assertion in variants:
        out=directory/name;out.mkdir(exist_ok=True)
        original=(SOURCE/target).read_text()
        if original.count(before)!=1:raise RuntimeError("Mutation anchor is not unique: "+name)
        altered=out/target;altered.write_text(original.replace(before,after,1))
        obj=out/(Path(target).stem+".o")
        execute([cxx,*flags,"-c",str(altered),"-o",str(obj)],out/"compile.log",env=env)
        objects=[obj if key==target else value for key,value in original_objects.items()]
        binary=out/"test_wan_workers"
        execute([cxx,*flags,*map(str,objects),*map(str,support),*libraries,
                         "-Wl,--wrap=MD5_Init","-Wl,--wrap=pthread_cond_timedwait","-o",str(binary)],out/"link.log",env=env)
        output=execute([str(binary),str(out/"fixtures"),selection],out/"run.log",env=env,timeout=15,expected_code=1)
        failures=[line for line in output.splitlines() if line.startswith("FAIL wan_workers:")]
        if len(failures)!=1 or assertion not in failures[0] or not re.match(r"FAIL wan_workers: \d+: ",failures[0]):
            raise RuntimeError("Mutant did not fail the intended semantic assertion: "+name)
        if "failed with error" in output:raise RuntimeError("Framework diagnostic during mutation control")
        results.append({"name":name,"status":"rejected_by_assertion","reason":failures[0],
                        "instrumented":False,"source_sha256":digest(altered),"run_log_sha256":digest(out/"run.log")})
    if list(directory.rglob("*.gcda")) or list(directory.rglob("*.gcno")):
        raise RuntimeError("Mutation controls must not produce compiler coverage")
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix",type=Path)
    parser.add_argument("--build-dir",type=Path,default=ROOT/"build/flashforge-wan-workers")
    parser.add_argument("--cxx",default="g++")
    parser.add_argument("--gcov",default="gcov")
    args=parser.parse_args()
    build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    prefix=args.deps_prefix.resolve() if args.deps_prefix else None
    env=os.environ.copy()
    summary={"schema_version":1,"status":"failed","platform":sys.platform,
             "eligible_for_rebase":False,"whole_source_complete":False,"coverage_exclusions":[],
             "scope":"Two complete original WAN worker translation units with genuine object and dependency lifetimes.",
             "scope_notes":[
                 "Only complete original WanDevMaintainThd.cpp and WanDevSendGcodeThd.cpp are instrumented. No source rewriting, dead-section removal, fake framework types or production branch exclusions are used.",
                 "Original MultiComUtils, WanDevTokenMgr, MultiComEvent, WaitEvent and ComThreadPool units are linked uninstrumented.",
                 "Actual FlashNetworkIntfc, MultiComMgr and ComWanConn class objects use explicit uninstrumented local collaborators. All network responses, ownership and typed request arguments are controlled and checked without contacting a service.",
                 "Boost workers, synchronization, wx pending-event dispatch, filesystem operations and OpenSSL hashing run with genuine dependencies.",
                 "The pthread timed-wait observer forwards unchanged arguments and deadlines. One idle timeout lasts the real five seconds; retry cases use real one- and three-second delays.",
                 "An OpenSSL MD5_Init link wrapper forwards normal calls and supplies one documented failure result for the original error branch.",
                 "Explicit-instantiation member access invokes original private hash/error helpers and exited-state update helpers, and observes atomic exit and wait readiness. Class definitions, layout and access specifiers remain unchanged.",
                 "Callback barriers establish happens-before ordering for abort flag writes. Concurrent unsynchronized abort and progress-callback access are not claimed race-free.",
                 "Headers and SDK error outputs are initialized according to fixture contracts. Untouched SDK error outputs and mismatched parallel device arrays are not claimed safe.",
                 "Successful token refresh executes the original token manager and helper. Real refresh failure is omitted because the original manager copies uninitialized scalar fields from its failure output.",
                 "Both success and malformed-result log paths use real Boost.Log. The forced includes supply the real application precompiled-header dependencies.",
                 "All mutation controls are uninstrumented and must fail the intended semantic assertion; original compiler profile hashes must remain unchanged.",
             ],
             "source_findings":[
                 {"status":"characterized_original_behavior","path":"src/slic3r/GUI/FlashForge/WanDevMaintainThd.cpp","finding":"stop clears pending flags, but an in-flight update still publishes its result. exit suppresses that update result and releases device lists."},
                 {"status":"characterized_original_behavior","path":"src/slic3r/GUI/FlashForge/WanDevSendGcodeThd.cpp","finding":"abort relies on a subsequent upload callback. If the SDK returns success without another callback, cloud jobs still start."},
                 {"status":"source_inspection","path":"src/slic3r/GUI/FlashForge/WanDevSendGcodeThd.cpp","finding":"m_callbackRet is a plain int shared by abort and the worker callback. Fixture barriers avoid its unsynchronized race rather than proving general thread safety."},
                 {"status":"source_inspection","path":"src/slic3r/GUI/FlashForge/WanDevSendGcodeThd.cpp","finding":"Upload output is uninitialized before the SDK call and is always passed to its cleanup guard. An SDK failure that leaves it untouched is unsafe; fixture failures explicitly write null."},
                 {"status":"source_inspection","path":"src/slic3r/GUI/FlashForge/WanDevSendGcodeThd.cpp","finding":"startSendGcode indexes serial-number and topic arrays by device count without checking matching lengths."},
                 {"status":"source_inspection","path":"src/slic3r/GUI/FlashForge/WanDevMaintainThd.cpp","finding":"Request app/platform scalars require setReqHeaders before scheduling work; they are not initialized by the constructor."},
                 {"status":"source_inspection","path":"src/slic3r/GUI/FlashForge/WanDevTokenMgr.cpp","finding":"Real refresh errors leave scalar temporary token fields uninitialized before event construction, so that path is not credited as defined behavior."},
             ]}
    try:
        baseline=json.loads((HERE.parent/"baseline.json").read_text())
        summary["source_commit"]=baseline["fork_commit"]
        summary["checkout_commit"]=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        subprocess.run(["git","diff","--quiet",baseline["fork_commit"],"--","src"],cwd=ROOT,check=True)
        if subprocess.check_output(["git","ls-files","--others","--exclude-standard","--","src"],cwd=ROOT):
            raise RuntimeError("Untracked production sources prevent frozen-source verification")
        summary["production_source_modified"]=False
        summary["compiler"]=subprocess.check_output([args.cxx,"--version"],text=True).splitlines()[0]
        sources=[SOURCE/name for name in TARGETS]
        supporting=[SOURCE/name for name in ["MultiComUtils.cpp","MultiComEvent.cpp","WaitEvent.cpp","ComThreadPool.cpp","WanDevTokenMgr.cpp"]]
        summary["source_sha256"]={str(path.relative_to(ROOT)):digest(path) for path in sources+supporting}
        for path in sources:
            original=subprocess.check_output(["git","show",baseline["fork_commit"]+":"+str(path.relative_to(ROOT))],cwd=ROOT)
            if original!=path.read_bytes():raise RuntimeError("Original source mismatch: "+str(path))
        summary["test_sha256"]={str(path.relative_to(ROOT)):digest(path) for path in [Path(__file__),HERE/"test_wan_workers.cpp",HERE.parent/"multicom/run.py"]}
        for pattern in ["*.gcda","*.gcno","*.gcov.json.gz"]:
            for path in build.glob(pattern):path.unlink()
        helpers.initialization(build)
        includes,libraries=helpers.wx_flags(prefix)
        flags=["-std=c++17","-O0","-g","-pthread",f"-I{SOURCE}",f"-I{ROOT/'src'}",f"-I{build}",*includes,
               "-include","wx/string.h","-include","boost/filesystem.hpp","-include","boost/log/trivial.hpp","-DBOOST_LOG_DYN_LINK"]
        if prefix:
            library=prefix/"usr/lib/x86_64-linux-gnu"
            flags += [f"-I{prefix/'usr/include'}"]
            libraries += [f"-L{library}",f"-Wl,-rpath,{library}"]
            env["LD_LIBRARY_PATH"]=str(library)+os.pathsep+env.get("LD_LIBRARY_PATH","")
        libraries += ["-lboost_thread","-lboost_chrono","-lboost_filesystem","-lboost_log","-lcrypto"]
        instrument=["--coverage","-fprofile-abs-path","-fprofile-update=atomic"]
        objects=[];summary["compilation_units"]=[]
        for source in sources+supporting+[HERE/"test_wan_workers.cpp"]:
            target=build/(source.stem+".o")
            command=[args.cxx,*flags,*(instrument if source in sources else []),"-c",str(source),"-o",str(target)]
            execute(command,build/("build-"+source.stem+".log"),env=env)
            objects.append(target)
            summary["compilation_units"].append({"source":str(source),"instrumented":source in sources,"command":command})
        binary=build/"test_wan_workers"
        command=[args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-Wl,--wrap=MD5_Init","-Wl,--wrap=pthread_cond_timedwait","-o",str(binary)]
        summary["link_command"]=command
        execute(command,build/"link.log",env=env)
        output=execute([str(binary),str(build/"fixtures")],build/"run.log",env=env,timeout=55)
        if "failed with error" in output:raise RuntimeError("Framework lifecycle diagnostic in run output")
        match=re.search(r"PASS wan_workers cases=(\d+) assertions=(\d+)",output)
        if not match:raise RuntimeError("Missing completed worker test result")
        summary["cases_passed"],summary["assertions_passed"]=map(int,match.groups())
        summary["coverage"]={}
        for source in sources:
            obj=build/(source.stem+".o")
            execute([args.gcov,"--json-format","--branch-probabilities","--branch-counts",str(obj)],
                build/(source.stem+"-gcov.log"),cwd=build,env=env)
            summary["coverage"][str(source.relative_to(ROOT))]=coverage(build/(source.stem+".gcov.json.gz"),source)
        summary["artifact_sha256"]={str(path.relative_to(build)):digest(path) for path in build.glob("*")
            if path.is_file() and (path.suffix in {".gcda",".gcno"} or path.name in {"run.log",binary.name} or path.name.endswith(".gcov.json.gz"))}
        summary["mutation_controls"]=mutation_controls(build,args.cxx,flags,libraries,objects[2:],env)
        for relative,expected in summary["artifact_sha256"].items():
            if digest(build/relative)!=expected:raise RuntimeError("Mutation controls changed original artifacts: "+relative)
        for relative,expected in summary["source_sha256"].items():
            if digest(ROOT/relative)!=expected:raise RuntimeError("Tests changed original source: "+relative)
        summary["status"]="passed"
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:
        summary["error"]=str(error)
    (build/"results.json").write_text(json.dumps(summary,indent=2)+"\n")
    printable={key:summary.get(key) for key in ["status","cases_passed","assertions_passed","error"]}
    printable["coverage"]={name:{key:value for key,value in item.items() if key not in {"function_records","uncovered_branch_records"}}
        for name,item in summary.get("coverage",{}).items()}
    print(json.dumps(printable,indent=2))
    return 0 if summary["status"]=="passed" else 1


if __name__=="__main__":raise SystemExit(main())
