#!/usr/bin/env python3
"""Check nine laws with real TurboLean and compare 3,855 original C++ results."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from native_support import ROOT,BASELINE,bind_source,digest
PROJECT=HERE/"lean"
PIN="cf2b536909b0c2ef1ee006dcea66e55e3e287d3a"
DECLARATIONS=["clamp_bounded","repeat_bounded","mirror_bounded","clamp_fixed",
              "repeat_fixed","mirror_fixed","repeat_periodic","mirror_periodic","sample_bounded"]

def require(condition,message):
    if not condition:raise RuntimeError(message)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir",type=Path,required=True)
    parser.add_argument("--native-report",type=Path,required=True)
    parser.add_argument("--native-binary",type=Path,required=True)
    parser.add_argument("--turbo-lean",type=Path,required=True)
    parser.add_argument("--turbo-source",type=Path,required=True)
    parser.add_argument("--lean",default="lean");parser.add_argument("--lake",default="lake")
    args=parser.parse_args();build=args.build_dir.resolve();native_report=args.native_report.resolve()
    positive=json.loads(native_report.read_text());binary=args.native_binary.resolve()
    require(positive["status"]=="passed","Fresh native suite must pass first")
    require(positive["fork_commit"]==BASELINE["fork_commit"],"Native source commit differs")
    require(digest(binary)==positive["native_binaries"]["algorithm"]["sha256"],"Native binary identity differs")
    sources=[ROOT/"src/slic3r/GUI/ConvertModel"/name for name in ("TextureSample.cpp","TextureSample.hpp","ConvertModelDef.hpp")]
    hashes=bind_source(sources)
    require(all(positive["source_sha256"].get(p)==h for p,h in hashes.items()),"Native and formal source identities differ")
    require(digest(HERE/"test_conversion.cpp")==positive["test_sha256"]["test_conversion.cpp"],"Native fixture identity differs")
    source=args.turbo_source.resolve();turbo=args.turbo_lean.resolve()
    require(subprocess.check_output(["git","rev-parse","HEAD"],cwd=source,text=True).strip()==PIN,"TurboLean pin differs")
    require(not subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=source).strip(),"TurboLean tracked source was modified")
    version=subprocess.check_output([args.lean,"--version"],text=True).strip()
    require("version 4.35.0," in version,"Lean toolchain differs")
    require(not build.exists() or not any(build.iterdir()),"Fresh empty proof directory required")
    build.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,TURBO_LEAN_HOME=str(build/"turbo-cas"),TURBO_LEAN_TELEMETRY="off",DO_NOT_TRACK="1")
    native_profiles={str(p):digest(p) for p in native_report.parent.glob("*.gcda")}
    result={"schema_version":1,"status":"running","fork_commit":BASELINE["fork_commit"],
        "source_sha256":hashes,"native_report_sha256":digest(native_report),"native_binary_sha256":digest(binary),
        "native_test_sha256":digest(HERE/"test_conversion.cpp"),"turbo_lean_commit":PIN,
        "turbo_lean_binary_sha256":digest(turbo),"lean_version":version,"kernel_engine":"standard",
        "theorems":[],"steps":[],"universal_cpp_refinement_proved":False,"eligible_for_rebase":False,
        "scope":"Independent integer texture-wrap laws checked by the standard Lean kernel through TurboLean, plus a finite comparison with the frozen C++ binary.",
        "limits":["The Lean model uses unbounded integers; arbitrary C++ integer overflow, pointer validity and allocation failure are not proved.",
                  "Native comparisons cover dimensions 1,2,4,8,16, all three modes and integer coordinates -128 through 128.",
                  "Half-pixel sample coordinates are exactly representable binary fractions for this corpus.",
                  "Formal model evidence does not increase native execution coverage."]}
    for file in [*PROJECT.glob("*.lean"),PROJECT/"lakefile.toml",PROJECT/"lean-toolchain",Path(__file__)]:shutil.copy2(file,build/file.name)
    result["proof_source_sha256"]={p.name:digest(p) for p in build.iterdir() if p.is_file()}
    def save():(build/"RESULT.json").write_text(json.dumps(result,indent=2)+"\n")
    def step(name,command,*,input=None,process_env=None,timeout=240):
        started=time.monotonic();completed=subprocess.run(list(map(str,command)),cwd=PROJECT,env=process_env or env,text=True,input=input,capture_output=True,timeout=timeout)
        out=build/(name+".stdout");err=build/(name+".stderr");out.write_text(completed.stdout);err.write_text(completed.stderr)
        result["steps"].append({"name":name,"command":list(map(str,command)),"exit_code":completed.returncode,"seconds":round(time.monotonic()-started,3),"stdout_sha256":digest(out),"stderr_sha256":digest(err)});save();return completed
    try:
        require(step("lake-build",[args.lake,"build"]).returncode==0,"Lean project build failed")
        audit=step("axiom-audit",[args.lake,"env",args.lean,"TextureContracts.lean"])
        require(audit.returncode==0,"Independent Lean axiom audit failed")
        axioms={name:[item.strip() for item in values.split(",") if item.strip()]
                for name,values in re.findall(r"'TextureContracts\.(\w+)' depends on axioms: \[([^\]]*)\]",audit.stdout)}
        require(set(axioms)==set(DECLARATIONS),"Axiom audit did not identify all nine declarations")
        allowed={"propext","Classical.choice","Quot.sound"}
        require(all(set(values)<=allowed for values in axioms.values()),"A theorem depends on an unapproved axiom")
        result["axiom_audit"]={"allowed_axioms":sorted(allowed),"declarations":axioms,"sorry_absent":True}
        for name in DECLARATIONS:
            decl="TextureContracts."+name
            checked=step(name,[turbo,"--json","--no-daemon","check","TextureContracts.lean","--decl",decl,"--project-dir",PROJECT,"--kernel","standard","--timeout","180"])
            require(checked.returncode==0,"TurboLean check failed: "+decl)
            report=json.loads(checked.stdout)
            require(report.get("status") in ("theorem_verified","cache_hit"),"Theorem not verified")
            require(report.get("decl")==decl and report.get("kernel_engine")=="standard","Wrong declaration or kernel")
            # The strict verified path of this pinned tool omits these optional fields.
            # A separate fresh kernel axiom audit above establishes their absence.
            require(report.get("used_sorry",False) is False and report.get("sorry_count",0)==0,"Proof contains an admitted step")
            result["theorems"].append(report);save()
        oracle_env=dict(env,GCOV_PREFIX=str(build/"oracle-profiles"),GCOV_PREFIX_STRIP="0")
        native=step("native-oracle",[binary,"--wrap-oracle"],process_env=oracle_env)
        require(native.returncode==0,"Frozen C++ oracle failed")
        rows=[line.split() for line in native.stdout.splitlines()]
        require(len(rows)==3855 and all(len(row)==4 for row in rows),"Unexpected native corpus dimensions")
        expected={(str(size),str(mode),str(p)) for size in (1,2,4,8,16) for mode in range(3) for p in range(-128,129)}
        require({tuple(row[:3]) for row in rows}==expected,"Native corpus identity differs")
        corpus="".join(" ".join(row[:3])+"\n" for row in rows);(build/"corpus.txt").write_text(corpus)
        model=step("lean-oracle",[PROJECT/".lake/build/bin/texture-oracle"],input=corpus)
        require(model.returncode==0,"Lean oracle failed")
        require(model.stdout==native.stdout,"Native texture sampling differs from proved model on the corpus")
        result["differential"]={"comparisons":len(rows),"mismatches":0,"corpus_sha256":digest(build/"corpus.txt"),"native_stdout_sha256":digest(build/"native-oracle.stdout"),"lean_stdout_sha256":digest(build/"lean-oracle.stdout")}
        false=build/"FalseClamp.lean";false.write_text("import TextureContracts\nexample : TextureContracts.clampIndex 7 4 = 0 := by decide\n")
        rejected=step("false-clamp-control",[args.lake,"env",args.lean,false])
        require(rejected.returncode!=0 and "false" in (rejected.stdout+rejected.stderr).lower(),"False clamp result was not rejected")
        result["false_theorem_rejected"]=True
        admitted=build/"SorryControl.lean";admitted.write_text("import TextureContracts\nnamespace TextureNegativeControl\ntheorem unproved : False := by sorry\nend TextureNegativeControl\n")
        denied=step("sorry-control",[turbo,"--json","--no-daemon","check",admitted,"--decl","TextureNegativeControl.unproved","--project-dir",PROJECT,"--kernel","standard","--timeout","180"])
        require(denied.returncode!=0 and "sorry" in (denied.stdout+denied.stderr).lower(),"TurboLean accepted the admitted negative control")
        result["admitted_proof_rejected"]=True
        require(native_profiles=={str(p):digest(p) for p in native_report.parent.glob("*.gcda")},"Proof comparison contaminated baseline coverage")
        bind_source(sources);result["status"]="passed"
    except (RuntimeError,OSError,ValueError,KeyError,subprocess.SubprocessError) as error:result["status"]="failed";result["error"]=str(error)
    save();print(json.dumps({"status":result["status"],"theorems":len(result["theorems"]),"differential":result.get("differential"),"error":result.get("error")},indent=2))
    return 0 if result["status"]=="passed" else 1
if __name__=="__main__":raise SystemExit(main())
