#!/usr/bin/env python3
"""Compile and execute all fourteen original model-conversion translation units."""
from __future__ import annotations
import argparse
import concurrent.futures
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from native_support import ROOT, BASELINE, bind_source, collect, digest, run
spec=importlib.util.spec_from_file_location("wx_native_helpers",HERE.parent/"multicom/run.py")
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
SOURCE=ROOT/"src/slic3r/GUI/ConvertModel"
ALGORITHMS=["TextureSample","ConvertModelUtils","KMeansCluster","MeshSubdivideBase",
            "MeshSubdivide","SampleColorData","Vertex2FaceColor","MakeOutData",
            "RemoveSmallPatches","ConvertModelProc"]
IO=["CMLoadObj","CMLoadGlb","CMSaveObj","ConvertModel"]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir",type=Path,required=True)
    parser.add_argument("--deps-prefix",type=Path)
    parser.add_argument("--compiler",default="g++")
    parser.add_argument("--gcov",default="gcov")
    parser.add_argument("--jobs",type=int,default=2)
    parser.add_argument("--skip-mutations",action="store_true")
    args=parser.parse_args();build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    if any(build.glob("*.gcda")):raise RuntimeError("Use a fresh build directory: existing runtime profiles must not be merged")
    sources=[SOURCE/(name+".cpp") for name in ALGORITHMS+IO]
    support=[ROOT/"src/libslic3r/Format/objparser.cpp",ROOT/"src/libslic3r/LocalesUtils.cpp"]
    vendor=SOURCE/"tinygltf/tiny_gltf.cc"
    source_hashes=bind_source(sources+support+list(SOURCE.glob("*.hpp"))+list((SOURCE/"tinygltf").glob("*.*")))
    flags=["-std=c++17","-O0","-g0","-fno-inline","-fno-omit-frame-pointer",
           "-include","cmath","-include","math.h","-include","climits","-include","cfloat",
           "-include","memory","-include","cassert",f"-I{SOURCE}",f"-I{ROOT/'src'}",
           f"-I{ROOT/'src/fast_float'}","-DBOOST_LOG_DYN_LINK"]
    libs=[];env=os.environ.copy()
    if args.deps_prefix:
        prefix=args.deps_prefix.resolve();lib=prefix/"usr/lib/x86_64-linux-gnu"
        flags += [f"-I{prefix/'usr/include'}",f"-I{prefix/'usr/include/eigen3'}"]
        libs += [f"-L{lib}",f"-Wl,-rpath,{lib}"]
        env["LD_LIBRARY_PATH"]=str(lib)+(":"+env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    else:flags += ["-I/usr/include/eigen3"]
    wx_cxx,wx_libs=helpers.wx_flags(args.deps_prefix);flags+=wx_cxx
    libs += wx_libs+["-lboost_log","-lboost_log_setup","-lboost_filesystem","-lboost_thread","-lboost_chrono","-lboost_atomic","-pthread"]
    coverage=["--coverage","-fprofile-update=atomic"]
    def compile_file(source,*,instrumented=True,fixture=False,destination=None):
        output=destination or build/(source.stem+".o")
        run([args.compiler,*flags,*(coverage if instrumented else []),*(["-fno-access-control"] if fixture else []),"-c",str(source),"-o",str(output)],output.with_suffix(".compile.log"),env=env)
        return output
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        objects=list(pool.map(compile_file,sources+support))
    vendor_obj=compile_file(vendor,instrumented=False)
    algorithm_fixture=compile_file(HERE/"test_conversion.cpp",instrumented=False,fixture=True)
    io_fixture=compile_file(HERE/"test_io.cpp",instrumented=False,fixture=True)
    algorithm_objects=objects[:len(ALGORITHMS)]
    algorithm_binary=build/"conversion-tests";io_binary=build/"conversion-io-tests"
    run([args.compiler,"--coverage",*map(str,algorithm_objects),str(algorithm_fixture),*libs,"-o",str(algorithm_binary)],build/"algorithm-link.log",env=env)
    run([args.compiler,"--coverage",*map(str,objects),str(vendor_obj),str(io_fixture),*libs,"-o",str(io_binary)],build/"io-link.log",env=env)
    outputs={"algorithm":run([str(algorithm_binary)],build/"algorithm-tests.log",env=env),
             "io":run([str(io_binary),str(build/"fixtures")],build/"io-tests.log",env=env)}
    counts={}
    for name,output in outputs.items():
        match=re.search(r"PASS conversion(?:-io)?: (\d+) cases, (\d+) assertions",output)
        if not match:raise RuntimeError("Missing successful assertion summary: "+name)
        counts[name]={"cases":int(match[1]),"assertions":int(match[2])}
    measured=collect(build,objects,sources,args.gcov)
    before={p.name:digest(p) for p in build.glob("*.gcda")}
    mutations=[]
    specifications=[
        ("clamp-last-pixel","TextureSample","p = size - 1;","p = 0;","algorithm"),
        ("mirror-parity","TextureSample","repeatCnt % 2 != 0","repeatCnt % 2 == 0","algorithm"),
        ("triangle-area","ConvertModelUtils","return 0.5 * sqrt","return 1.0 * sqrt","algorithm"),
        ("obj-zero-based-indices","CMSaveObj","vertexIndices[0] + 1, vertexIndices[1] + 1, vertexIndices[2] + 1","vertexIndices[0], vertexIndices[1], vertexIndices[2]","io")]
    if not args.skip_mutations:
        for name,stem,old,new,kind in specifications:
            location=build/"mutants"/name;location.mkdir(parents=True,exist_ok=True)
            original=(SOURCE/(stem+".cpp")).read_text()
            if original.count(old)!=1:raise RuntimeError("Mutation must affect exactly one original expression: "+name)
            mutant=location/(stem+".cpp");mutant.write_text(original.replace(old,new))
            obj=compile_file(mutant,instrumented=False,destination=location/(stem+".o"))
            selected=algorithm_objects if kind=="algorithm" else objects
            replacement=[obj if item.stem==stem else item for item in selected]
            fixture=algorithm_fixture if kind=="algorithm" else io_fixture
            binary=location/"mutant-test"
            run([args.compiler,"--coverage",*map(str,replacement),*([str(vendor_obj)] if kind=="io" else []),str(fixture),*libs,"-o",str(binary)],location/"link.log",env=env)
            mutant_env=dict(env,GCOV_PREFIX=str(location/"profiles"),GCOV_PREFIX_STRIP="0")
            output=run([str(binary),*([str(location/"fixtures")] if kind=="io" else [])],location/"test.log",env=mutant_env,expected_code=1)
            if "FAIL conversion" not in output:raise RuntimeError("Mutant did not fail an assertion: "+name)
            mutations.append({"name":name,"rejected":True,"source_sha256":digest(mutant),"binary_sha256":digest(binary),"log_sha256":digest(location/"test.log")})
    if before!={p.name:digest(p) for p in build.glob("*.gcda")}:raise RuntimeError("Mutants contaminated original execution profiles")
    result={"schema_version":1,"status":"passed","fork_commit":BASELINE["fork_commit"],"platform":sys.platform,
        "source_sha256":source_hashes,"test_sha256":{p.name:digest(p) for p in HERE.glob("*.cpp")},
        "fixture_files_sha256":{str(p.relative_to(ROOT)):digest(p) for p in
            [HERE/"test_conversion.cpp",HERE/"test_io.cpp",Path(__file__),HERE.parent/"native_support.py",HERE.parent/"multicom/run.py"]},
        "runner_sha256":digest(__file__),"native_support_sha256":digest(HERE.parent/"native_support.py"),
        "compiler":subprocess.check_output([args.compiler,"--version"],text=True).splitlines()[0],
        "tests":counts,"cases":sum(v["cases"] for v in counts.values()),"assertions":sum(v["assertions"] for v in counts.values()),
        "coverage":measured,"mutations":mutations,
        "native_binaries":{"algorithm":{"path":str(algorithm_binary),"sha256":digest(algorithm_binary)},"io":{"path":str(io_binary),"sha256":digest(io_binary)}},
        "production_source_unchanged":True,"branch_exclusions":[],"complete_source_inventory":False,"eligible_for_rebase":False,
        "limits":["Coverage is of GCC-emitted code in these fourteen original translation units, not the full fork.",
                  "Unchecked allocation-exception edges remain in raw branch totals.",
                  "The valid-sampler guard leaves getWrapType's conversion body unreachable without an invalid out-of-bounds access.",
                  "Baseline defect assertions preserve observed behavior; they do not endorse that behavior.",
                  "Fixture access to private validators is enabled only while compiling test files."]}
    bind_source(sources+support)
    (build/"results.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"status":"passed","cases":result["cases"],"assertions":result["assertions"],"coverage":measured["totals"],"mutants_rejected":len(mutations)},indent=2))

if __name__=="__main__":main()
