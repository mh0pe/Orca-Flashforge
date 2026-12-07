#!/usr/bin/env python3
"""Reconstructed original token-manager tests with fresh compiler coverage."""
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
spec=importlib.util.spec_from_file_location("token_helpers",HERE.parent/"multicom/run.py")
helpers=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def coverage(report,filename="WanDevTokenMgr.cpp"):
    with gzip.open(report,"rt") as stream:data=json.load(stream)
    files=[file for file in data["files"] if Path(file["file"]).resolve()==SOURCE/filename]
    if len(files)!=1:raise RuntimeError("Expected exact original coverage entry: "+filename)
    target=files[0];lines={}
    for line in target["lines"]:lines[line["line_number"]]=lines.get(line["line_number"],0)+line["count"]
    branches=[branch for line in target["lines"] for branch in line.get("branches",[])]
    return {"lines":len(lines),"covered_lines":sum(count>0 for count in lines.values()),
        "uncovered_lines":sorted(number for number,count in lines.items() if not count),
        "branches":len(branches),"covered_branches":sum(branch["count"]>0 for branch in branches),
        "uncovered_throw_branches":sum(not branch["count"] and branch.get("throw",False) for branch in branches),
        "functions":len(target["functions"]),
        "covered_functions":sum(function["execution_count"]>0 for function in target["functions"]),
        "function_records":target["functions"],
        "uncovered_branch_records":[dict(branch,line=line["line_number"],function=line.get("function_name"))
            for line in target["lines"] for branch in line.get("branches",[]) if not branch["count"]],
        "branch_exclusions":[]}

def mutations(build,cxx,flags,libraries,support,env):
    original=(SOURCE/"WanDevTokenMgr.cpp").read_text()
    variants={
        "refresh_skips_exact_boundary":("m_tokenData.expiresIn - elapsedSecond > 300","m_tokenData.expiresIn - elapsedSecond >= 300"),
        "success_does_not_replace_cached_token":("        m_tokenData = tmpTokenData;","        (void)tmpTokenData;"),
        "success_does_not_reacquire_scoped_token":("        scopedToken = getScopedToken();","        (void)scopedToken;"),
        "refresh_error_changed_to_success":(
            "    QueueEvent(new ComRefreshTokenEvent(COM_REFRESH_TOKEN_EVENT, tmpTokenData, ret));\n    return ret;",
            "    QueueEvent(new ComRefreshTokenEvent(COM_REFRESH_TOKEN_EVENT, tmpTokenData, ret));\n    return COM_OK;"),
    }
    results=[]
    for name,(before,after) in variants.items():
        if original.count(before)!=1:raise RuntimeError("Mutation anchor is not unique: "+name)
        out=build/"mutants"/name;out.mkdir(parents=True,exist_ok=True)
        source=out/"WanDevTokenMgr.cpp";source.write_text(original.replace(before,after,1))
        obj=out/"WanDevTokenMgr.o";binary=out/"test_token_manager"
        helpers.execute([cxx,*flags,"-c",str(source),"-o",str(obj)],out/"compile.log",cwd=ROOT,env=env)
        helpers.execute([cxx,*flags,str(obj),*map(str,support),*libraries,"-Wl,--wrap=time",
            "-Wl,--wrap=pthread_cond_timedwait","-o",str(binary)],out/"link.log",cwd=ROOT,env=env)
        output=helpers.execute([str(binary)],out/"run.log",cwd=ROOT,env=env,timeout=40,expected_code=1)
        failures=[line for line in output.splitlines() if line.startswith("FAIL token_manager:")]
        if len(failures)!=1 or not re.match(r"FAIL token_manager: \d+: ",failures[0]):
            raise RuntimeError("Mutant must fail an assertion: "+name)
        if "failed with error" in output:raise RuntimeError("Framework diagnostic in mutant "+name)
        results.append({"name":name,"status":"rejected_by_assertion","reason":failures[0],
            "instrumented":False,"source_sha256":digest(source),"run_log_sha256":digest(out/"run.log")})
    if list((build/"mutants").rglob("*.gcda")) or list((build/"mutants").rglob("*.gcno")):
        raise RuntimeError("Mutation compiler profiles must not exist")
    return results

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix",type=Path)
    parser.add_argument("--build-dir",type=Path,default=ROOT/"build/flashforge-token-manager")
    parser.add_argument("--coverage",choices=["gcov","none"],default="gcov")
    parser.add_argument("--cxx",default=os.environ.get("CXX","g++"))
    parser.add_argument("--gcov",default="gcov")
    args=parser.parse_args()
    build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    prefix=args.deps_prefix.resolve() if args.deps_prefix else None
    env=os.environ.copy()
    summary={"schema_version":1,"status":"failed","platform":sys.platform,"coverage_mode":args.coverage,
        "recovered_after_workspace_reset":True,"eligible_for_rebase":False,"complete_source_inventory":False,
        "coverage_exclusions":[],"production_source_modified":False,
        "scope_notes":[
            "The previous full fixture was unavailable after workspace reset. This suite was reconstructed from retained source fragments and behavior descriptions and is independently rerun.",
            "The complete original WanDevTokenMgr.cpp is compiled unchanged with no dead-section removal. Original WaitEvent.cpp and MultiComEvent.cpp are uninstrumented support.",
            "Real Boost worker threads, shared locks and wx pending-event dispatch are used. MultiComUtils::refreshToken is an explicit uninstrumented link-time collaborator.",
            "The refresh collaborator initializes all output fields, including on failure. This is a defined fixture contract and does not establish safety of the real helper's untouched failure output.",
            "Controlled libc time samples establish threshold cases. pthread timed waits are forwarded unchanged, including one real three-second ETIMEDOUT.",
            "A replaceable C++ operator new injects scoped-copy, thread-construction, cache-assignment, event-construction and token-reacquisition allocation failures.",
            "The derived fixture forwards wx QueueEvent to the real framework while pausing allocation injection inside wx. No wx allocation-failure safety is claimed.",
            "No token copy runs concurrently with replacement. General data-race freedom is not established.",
            "Mutants are separate uninstrumented whole-source copies, and original profiles are checked for contamination afterward.",
        ],
        "source_findings":[
            "ScopedWanDevToken copies the token string before acquiring the shared lock.",
            "Real MultiComUtils refresh failure leaves temporary token scalars uninitialized before event copying.",
            "The worker reads lifetime metadata without its token mutex, so concurrent explicit refresh is not established safe.",
        ]}
    try:
        baseline=json.loads((HERE.parent/"baseline.json").read_text())
        summary["source_commit"]=baseline["fork_commit"]
        summary["checkout_commit"]=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        subprocess.run(["git","diff","--quiet",baseline["fork_commit"],"--","src"],cwd=ROOT,check=True)
        if subprocess.check_output(["git","ls-files","--others","--exclude-standard","--","src"],cwd=ROOT):
            raise RuntimeError("Untracked source prevents a frozen-source claim")
        tracked=[SOURCE/name for name in ["WanDevTokenMgr.cpp","WanDevTokenMgr.hpp","MultiComDef.hpp",
            "WaitEvent.cpp","WaitEvent.hpp","MultiComEvent.cpp","MultiComEvent.hpp","MultiComUtils.hpp","Singleton.hpp"]]
        summary["source_sha256"]={str(path.relative_to(ROOT)):digest(path) for path in tracked}
        original=subprocess.check_output(["git","show",baseline["fork_commit"]+":src/slic3r/GUI/FlashForge/WanDevTokenMgr.cpp"],cwd=ROOT)
        if original!=(SOURCE/"WanDevTokenMgr.cpp").read_bytes():raise RuntimeError("Original token source differs")
        summary["test_sha256"]={str(path.relative_to(ROOT)):digest(path) for path in [Path(__file__),HERE/"test_token_manager.cpp",HERE.parent/"multicom/run.py"]}
        summary["compiler"]=subprocess.check_output([args.cxx,"--version"],text=True).splitlines()[0]
        for pattern in ["*.gcno","*.gcda","*.gcov.json.gz"]:
            for path in build.glob(pattern):path.unlink()
        includes,libraries=helpers.wx_flags(prefix)
        flags=["-std=c++17","-O0","-g","-pthread",f"-I{SOURCE}",f"-I{ROOT/'src'}",*includes]
        if prefix:
            library=prefix/"usr/lib/x86_64-linux-gnu"
            flags += [f"-I{prefix/'usr/include'}"]
            libraries += [f"-L{library}",f"-Wl,-rpath,{library}"]
            env["LD_LIBRARY_PATH"]=str(library)+os.pathsep+env.get("LD_LIBRARY_PATH","")
        libraries += ["-lboost_thread","-lboost_chrono"]
        instrument=["--coverage","-fprofile-abs-path","-fprofile-update=atomic"] if args.coverage=="gcov" else []
        sources=[SOURCE/"WanDevTokenMgr.cpp",SOURCE/"WaitEvent.cpp",SOURCE/"MultiComEvent.cpp",HERE/"test_token_manager.cpp"]
        objects=[];summary["compilation_units"]=[]
        for index,source in enumerate(sources):
            obj=build/(source.stem+".o")
            command=[args.cxx,*flags,*(instrument if index==0 else []),"-c",str(source),"-o",str(obj)]
            helpers.execute(command,build/("build-"+source.stem+".log"),cwd=ROOT,env=env)
            objects.append(obj);summary["compilation_units"].append({"source":str(source),"instrumented":bool(instrument) and index==0,"command":command})
        binary=build/"test_token_manager"
        command=[args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-Wl,--wrap=time","-Wl,--wrap=pthread_cond_timedwait","-o",str(binary)]
        summary["link_command"]=command
        helpers.execute(command,build/"link.log",cwd=ROOT,env=env)
        output=helpers.execute([str(binary)],build/"run.log",cwd=ROOT,env=env,timeout=55)
        if "failed with error" in output:raise RuntimeError("Framework lifecycle diagnostic in original run")
        match=re.search(r"PASS token_manager cases=(\d+) assertions=(\d+)",output)
        if not match:raise RuntimeError("Missing completed token suite result")
        summary["cases_passed"],summary["assertions_passed"]=map(int,match.groups())
        if args.coverage=="gcov":
            helpers.execute([args.gcov,"--json-format","--branch-probabilities","--branch-counts",str(objects[0])],build/"gcov.log",cwd=build,env=env)
            report=build/"WanDevTokenMgr.gcov.json.gz"
            summary["coverage"]=coverage(report)
            summary["header_emission_coverage"]=coverage(report,"WanDevTokenMgr.hpp")
        summary["artifact_sha256"]={str(path.relative_to(build)):digest(path) for path in build.glob("*")
            if path.is_file() and (path.suffix in {".gcda",".gcno"} or path.name in {"run.log",binary.name,"WanDevTokenMgr.gcov.json.gz"})}
        summary["mutation_controls"]=mutations(build,args.cxx,flags,libraries,objects[1:],env)
        for relative,expected in summary["artifact_sha256"].items():
            if digest(build/relative)!=expected:raise RuntimeError("Mutants changed original artifacts: "+relative)
        for relative,expected in summary["source_sha256"].items():
            if digest(ROOT/relative)!=expected:raise RuntimeError("Original source changed during test: "+relative)
        summary["status"]="passed"
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:
        summary["error"]=str(error)
    (build/"results.json").write_text(json.dumps(summary,indent=2)+"\n")
    printable={key:summary.get(key) for key in ["status","cases_passed","assertions_passed","error"]}
    printable["coverage"]={key:value for key,value in summary.get("coverage",{}).items() if key not in {"function_records","uncovered_branch_records"}}
    print(json.dumps(printable,indent=2))
    return 0 if summary["status"]=="passed" else 1

if __name__=="__main__":raise SystemExit(main())
