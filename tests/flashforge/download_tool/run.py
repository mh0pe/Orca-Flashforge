#!/usr/bin/env python3
"""Cover the whole original FFDownloadTool with real threads/files and local SDK callbacks."""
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
COMMANDS=HERE.parent/"commands"
spec=importlib.util.spec_from_file_location("download_helpers",HERE.parent/"multicom/run.py")
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def execute(command,log,env,**kwargs):return helpers.execute(command,log,cwd=kwargs.pop("cwd",ROOT),env=env,**kwargs)
def coverage(report):
    with gzip.open(report,"rt") as stream:data=json.load(stream)
    files=[file for file in data["files"] if Path(file["file"]).resolve()==SOURCE/"FFDownloadTool.cpp"]
    if len(files)!=1:raise RuntimeError("Missing exact original FFDownloadTool coverage")
    file=files[0];lines={}
    for line in file["lines"]:lines[line["line_number"]]=lines.get(line["line_number"],0)+line["count"]
    branches=[branch for line in file["lines"] for branch in line.get("branches",[])]
    return {"lines":len(lines),"covered_lines":sum(count>0 for count in lines.values()),
        "uncovered_lines":sorted(n for n,count in lines.items() if not count),
        "branches":len(branches),"covered_branches":sum(branch["count"]>0 for branch in branches),
        "uncovered_throw_branches":sum(not branch["count"] and branch.get("throw",False) for branch in branches),
        "functions":len(file["functions"]),"covered_functions":sum(fn["execution_count"]>0 for fn in file["functions"]),
        "function_records":file["functions"],"uncovered_branch_records":[dict(branch,line=line["line_number"])
            for line in file["lines"] for branch in line.get("branches",[]) if not branch["count"]],"branch_exclusions":[]}

def mutants(build,cxx,flags,libraries,support,env):
    original=(SOURCE/"FFDownloadTool.cpp").read_text()
    variants=[
        ("memory_success_reversed","event->succeed = ret == COM_OK;","event->succeed = ret != COM_OK;",2),
        ("memory_event_wrong_task","event->taskId = taskId;","event->taskId = taskId + 1;",2),
        ("callback_abort_inverted","return data->self->m_abortFlagMap.at(data->taskId);","return !data->self->m_abortFlagMap.at(data->taskId);",1),
        ("completed_abort_flag_retained","m_abortFlagMap.erase(taskId);","(void)taskId;",1),
    ]
    results=[]
    for name,before,after,count in variants:
        if original.count(before)!=count:raise RuntimeError("Mutation anchor count changed: "+name)
        out=build/"mutants"/name;out.mkdir(parents=True,exist_ok=True);source=out/"FFDownloadTool.cpp"
        source.write_text(original.replace(before,after,1));obj=out/"FFDownloadTool.o";binary=out/"test_download_tool"
        execute([cxx,*flags,"-c",str(source),"-o",str(obj)],out/"compile.log",env)
        execute([cxx,*flags,str(obj),*map(str,support),*libraries,"-o",str(binary)],out/"link.log",env)
        output=execute([str(binary),str(out/"fixtures")],out/"run.log",env,timeout=15,expected_code=1)
        failures=[line for line in output.splitlines() if line.startswith("FAIL download_tool:")]
        if len(failures)!=1 or not re.match(r"FAIL download_tool: \d+: ",failures[0]):raise RuntimeError("Mutation did not fail an assertion: "+name)
        results.append({"name":name,"status":"rejected_by_assertion","reason":failures[0],"instrumented":False,
                        "source_sha256":digest(source),"run_log_sha256":digest(out/"run.log")})
    if list((build/"mutants").rglob("*.gcda")) or list((build/"mutants").rglob("*.gcno")):
        raise RuntimeError("Mutants must not produce instrumented profiles")
    return results

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix",type=Path)
    parser.add_argument("--build-dir",type=Path,default=ROOT/"build/flashforge-download-tool")
    parser.add_argument("--cxx",default="g++");parser.add_argument("--gcov",default="gcov")
    args=parser.parse_args();build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    prefix=args.deps_prefix.resolve() if args.deps_prefix else None;env=os.environ.copy()
    summary={"schema_version":1,"status":"failed","eligible_for_rebase":False,"complete_source_inventory":False,"platform":sys.platform,
        "coverage_exclusions":[],"scope":"Whole original FFDownloadTool.cpp with real original thread pool and MultiComUtils support.",
        "scope_notes":[
            "Only the complete original target TU is instrumented. No production source rewriting, code extraction, shadow framework declarations or section removal is used.",
            "Original ComThreadPool, WaitEvent and MultiComUtils are linked uninstrumented. Real wx pending events, Boost dependency objects, standard threads and filesystem writes execute.",
            "Actual FlashNetworkIntfc and MultiComMgr objects use typed local SDK callbacks. No network service is contacted. Raw bytes and Unicode disk paths are asserted.",
            "A main-thread allocation failure interrupts original lambda capture before posting. Worker allocations and wx internals are not fault-injected.",
            "One cancellation test calls the provided SDK callback while its stack payload is kept alive by an explicit barrier. Queue/active flags are tested through original methods.",
            "Task-ID rollover through signed overflow is not exercised or credited as defined behavior.",
        ],"source_findings":[
            {"status":"source_inspection","finding":"m_baseTaskId is signed int; increment past INT_MAX is undefined before the later InvalidTaskId guard could reset it. The reset branch is not reachable through defined increments from constructor state."},
            {"status":"characterized_original_behavior","finding":"Queued tasks have no abort-map entry until execution begins; abort returns false for a queued task."},
            {"status":"characterized_original_behavior","finding":"wait(true) drops queued tasks without a completion event, while running tasks receive the abort callback flag."},
            {"status":"characterized_original_behavior","finding":"A zero worker limit accepts queued work that cannot execute until it is discarded using wait(true)."},
            {"status":"characterized_original_behavior","finding":"A failed lambda capture consumes a task ID but schedules no task; a subsequent request can still complete."},
        ]}
    try:
        baseline=json.loads((HERE.parent/"baseline.json").read_text());summary["source_commit"]=baseline["fork_commit"]
        summary["checkout_commit"]=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        subprocess.run(["git","diff","--quiet",baseline["fork_commit"],"--","src"],cwd=ROOT,check=True)
        if subprocess.check_output(["git","ls-files","--others","--exclude-standard","--","src"],cwd=ROOT):raise RuntimeError("Untracked production source")
        production=[SOURCE/name for name in ["FFDownloadTool.cpp","FFDownloadTool.hpp","MultiComUtils.cpp","ComThreadPool.cpp","WaitEvent.cpp"]]
        summary["production_source_modified"]=False
        summary["source_sha256"]={str(p.relative_to(ROOT)):digest(p) for p in production}
        original=subprocess.check_output(["git","show",baseline["fork_commit"]+":src/slic3r/GUI/FlashForge/FFDownloadTool.cpp"],cwd=ROOT)
        if original!=production[0].read_bytes():raise RuntimeError("Target differs from frozen source")
        summary["test_sha256"]={str(p.relative_to(ROOT)):digest(p) for p in [Path(__file__),HERE/"test_download_tool.cpp",
            COMMANDS/"allocation_fault.hpp",COMMANDS/"allocation_fault.cpp",HERE.parent/"multicom/run.py"]}
        summary["compiler"]=subprocess.check_output([args.cxx,"--version"],text=True).splitlines()[0]
        for pattern in ["*.gcda","*.gcno","*.gcov.json.gz"]:
            for p in build.glob(pattern):p.unlink()
        helpers.initialization(build);includes,libraries=helpers.wx_flags(prefix)
        flags=["-std=c++17","-O0","-g","-pthread",f"-I{SOURCE}",f"-I{ROOT/'src'}",f"-I{build}",f"-I{COMMANDS}",*includes,"-include","wx/string.h"]
        if prefix:
            lib=prefix/"usr/lib/x86_64-linux-gnu";flags += [f"-I{prefix/'usr/include'}"]
            libraries += [f"-L{lib}",f"-Wl,-rpath,{lib}"];env["LD_LIBRARY_PATH"]=str(lib)+os.pathsep+env.get("LD_LIBRARY_PATH","")
        libraries += ["-lboost_thread","-lboost_chrono"]
        instrument=["--coverage","-fprofile-abs-path","-fprofile-update=atomic"]
        sources=[SOURCE/"FFDownloadTool.cpp",SOURCE/"MultiComUtils.cpp",SOURCE/"ComThreadPool.cpp",SOURCE/"WaitEvent.cpp",
                 HERE/"test_download_tool.cpp",COMMANDS/"allocation_fault.cpp"]
        objects=[];summary["compilation_units"]=[]
        for index,source in enumerate(sources):
            obj=build/(source.stem+".o");command=[args.cxx,*flags,*(instrument if index==0 else []),"-c",str(source),"-o",str(obj)]
            execute(command,build/("build-"+source.stem+".log"),env);objects.append(obj)
            summary["compilation_units"].append({"source":str(source),"instrumented":index==0,"command":command})
        binary=build/"test_download_tool";command=[args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-o",str(binary)]
        summary["link_command"]=command;execute(command,build/"link.log",env)
        output=execute([str(binary),str(build/"fixtures")],build/"run.log",env,timeout=35)
        if "failed with error" in output:raise RuntimeError("Framework lifecycle diagnostic")
        match=re.search(r"PASS download_tool cases=(\d+) assertions=(\d+)",output)
        if not match:raise RuntimeError("Missing completed result")
        summary["cases_passed"],summary["assertions_passed"]=map(int,match.groups())
        execute([args.gcov,"--json-format","--branch-probabilities","--branch-counts",str(objects[0])],build/"gcov.log",env,cwd=build)
        summary["coverage"]=coverage(build/"FFDownloadTool.gcov.json.gz")
        summary["artifact_sha256"]={str(p.relative_to(build)):digest(p) for p in build.glob("*") if p.is_file() and
            (p.suffix in {".gcda",".gcno"} or p.name in ["FFDownloadTool.gcov.json.gz","run.log",binary.name])}
        summary["mutation_controls"]=mutants(build,args.cxx,flags,libraries,objects[1:],env)
        for name,value in summary["artifact_sha256"].items():
            if digest(build/name)!=value:raise RuntimeError("Mutation contaminated original artifacts")
        for name,value in summary["source_sha256"].items():
            if digest(ROOT/name)!=value:raise RuntimeError("Production source changed")
        summary["status"]="passed"
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:summary["error"]=str(error)
    (build/"results.json").write_text(json.dumps(summary,indent=2)+"\n")
    display={k:summary.get(k) for k in ["status","cases_passed","assertions_passed","error"]}
    display["coverage"]={k:v for k,v in summary.get("coverage",{}).items() if k not in ["function_records","uncovered_branch_records"]}
    print(json.dumps(display,indent=2));return 0 if summary["status"]=="passed" else 1

if __name__=="__main__":raise SystemExit(main())
