#!/usr/bin/env python3
"""Exercise custom NanoSVG CSS code, retain full raw header coverage and defects."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from native_support import ROOT,BASELINE,bind_source,changed_ranges,collect,digest,run
SOURCE=ROOT/"src/nanosvg/nanosvg.h"

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--build-dir",type=Path,required=True)
    parser.add_argument("--compiler",default="g++");parser.add_argument("--gcov",default="gcov")
    args=parser.parse_args();build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    if any(build.glob("*.gcda")):raise RuntimeError("A fresh build directory is required")
    sources=bind_source([SOURCE]);flags=["-std=c++17","-O0","-g","-fno-inline","-fno-omit-frame-pointer",f"-I{ROOT/'src'}"]
    fixture=HERE/"test_nanosvg.cpp";obj=build/"test_nanosvg.o";binary=build/"nanosvg-tests"
    run([args.compiler,*flags,"--coverage","-c",str(fixture),"-o",str(obj)],build/"compile.log")
    run([args.compiler,"--coverage",str(obj),"-o",str(binary)],build/"link.log")
    output=run([str(binary)],build/"tests.log")
    match=re.search(r"PASS nanosvg: (\d+) cases, (\d+) assertions",output)
    if not match:raise RuntimeError("Missing successful assertion summary")
    full=collect(build,[obj],[SOURCE],args.gcov)
    changed=collect(build,[obj],[SOURCE],args.gcov,ranges=changed_ranges(SOURCE))
    before={p.name:digest(p) for p in build.glob("*.gcda")}
    asan=build/"nanosvg-asan"
    run([args.compiler,*flags,"-fsanitize=address",str(fixture),"-o",str(asan)],build/"asan-compile.log")
    asan_env=dict(os.environ,ASAN_OPTIONS="detect_leaks=0:abort_on_error=0:halt_on_error=1")
    failure=run([str(asan),"--malformed-style"],build/"malformed-style.log",env=asan_env,expected_code=1)
    if "heap-buffer-overflow" not in failure or "nsvg__parseStyle2" not in failure:raise RuntimeError("Expected original malformed-style defect was not diagnosed")
    mutants=[]
    for name,old,new in [
        ("class-equality","strcmp(p->styleStr[2 * i], value) == 0","strcmp(p->styleStr[2 * i], value) != 0"),
        ("class-style-application","nsvg__parseStyle(p, style);","(void)style;")]:
        location=build/"mutants"/name;location.mkdir(parents=True,exist_ok=True);text=SOURCE.read_text()
        if text.count(old)!=1:raise RuntimeError("Mutation must match exactly one original expression")
        header=location/"nanosvg.h";header.write_text(text.replace(old,new));mutant=location/"mutant-test"
        run([args.compiler,*flags,f'-DNANOSVG_TEST_HEADER="{header}"',str(fixture),"-o",str(mutant)],location/"compile.log")
        output=run([str(mutant)],location/"test.log",expected_code=1)
        if "FAIL nanosvg:" not in output:raise RuntimeError("Mutation failed without an assertion")
        mutants.append({"name":name,"rejected":True,"source_sha256":digest(header),"binary_sha256":digest(mutant),"log_sha256":digest(location/"test.log")})
    if before!={p.name:digest(p) for p in build.glob("*.gcda")}:raise RuntimeError("Secondary execution contaminated coverage")
    bind_source([SOURCE])
    result={"schema_version":1,"status":"passed","fork_commit":BASELINE["fork_commit"],"source_sha256":sources,"platform":sys.platform,
        "test_sha256":digest(fixture),"runner_sha256":digest(__file__),"native_support_sha256":digest(HERE.parent/"native_support.py"),
        "fixture_files_sha256":{str(p.relative_to(ROOT)):digest(p) for p in [fixture,Path(__file__),HERE.parent/"native_support.py"]},
        "binary":str(binary),"binary_sha256":digest(binary),"cases":int(match[1]),"assertions":int(match[2]),"changed_coverage":changed,
        "full_header_coverage":full,"changed_line_ranges":changed_ranges(SOURCE),"mutations":mutants,
        "malformed_style":{"sanitizer":"AddressSanitizer","observed":"heap-buffer-overflow in nsvg__parseStyle2","coverage_credit":False,"log_sha256":digest(build/"malformed-style.log")},
        "production_source_unchanged":True,"branch_exclusions":[],"eligible_for_rebase":False,
        "limits":["The whole original header is compiled; changed metrics intersect verified fork hunks and the complete raw profile is retained.","Allocation failure is not covered.","Missing closing CSS braces expose an existing out-of-bounds read; the crash is isolated and gives no positive coverage credit.","Class matching remains exact-string and forward-only, preserving the frozen baseline rather than claiming CSS conformance."]}
    (build/"results.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"status":"passed","cases":result["cases"],"assertions":result["assertions"],"changed_coverage":changed["totals"],"mutants_rejected":len(mutants)},indent=2))
if __name__=="__main__":main()
