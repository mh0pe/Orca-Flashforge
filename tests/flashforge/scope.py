#!/usr/bin/env python3
"""Rebuild the contribution inventory from immutable Git trees and byte evidence."""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASELINE=json.loads((HERE/"baseline.json").read_text())
NATIVE={".c",".cc",".cpp",".cxx",".h",".hh",".hpp",".hxx",".m",".mm",".inl"}
UPSTREAM_RELEASES={"v1.8.0":"f5ec607b6afd00d80834e90badf13e1fe0e917e3",
                   "v2.2.0":"1088d0a6c713250ee3d14da791e27b76b4339363",
                   "v2.3.0":"70931e5321fa66966a5bfb251efca0e82307d427"}
TINYGLTF_PIN="b956fa3e9deeb7ee7f0f22c08bda9b3a684a98dc"

def git(*args):return subprocess.check_output(["git",*args],cwd=ROOT)
def sha(data):return hashlib.sha256(data).hexdigest()
def tree(ref):
    records={}
    for row in git("ls-tree","-rz",ref).split(b"\0"):
        if not row:continue
        meta,path=row.split(b"\t",1);mode,kind,blob=meta.decode().split()
        records[path.decode()]={"mode":mode,"kind":kind,"blob":blob}
    return records

def category(path):
    p=Path(path)
    if path.startswith("tests/"):return "existing_test_change"
    if path.startswith("src/") and p.suffix.lower() in NATIVE:return "native"
    if p.suffix.lower() in {".py",".js",".ts",".tsx",".jsx"}:return "script_or_web"
    if p.suffix.lower() in {".sh",".bat",".ps1",".cmake"} or p.name=="CMakeLists.txt" or path.startswith(".github/workflows/"):return "build_or_ci"
    if path.startswith("resources/profiles/"):return "printer_profile"
    if path.startswith("resources/web/"):return "web_resource"
    return "resource_or_documentation"

def hunks(patch):
    ranges=[];deletions=[]
    for old,old_count,new,new_count in re.findall(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@",patch,re.M):
        a,n,c,m=int(old),int(old_count or 1),int(new),int(new_count or 1)
        if m:ranges.append([c,c+m-1])
        if n and not m:deletions.append({"old_start":a,"old_count":n,"new_anchor":c})
    return ranges,deletions,sha(patch.encode())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=HERE/"scope.json")
    parser.add_argument("--tinygltf-source",type=Path)
    args=parser.parse_args();base=BASELINE["content_reference"];fork=BASELINE["fork_commit"]
    print("Reading pinned Git trees and contribution identities",flush=True)
    before,after=tree(base),tree(fork)
    current_merge_base=git("merge-base",fork,BASELINE["upstream_commit"]).decode().strip()
    if current_merge_base!=BASELINE["common_ancestor"]:raise RuntimeError("Common ancestor differs from source pin")
    dependencies={}
    if args.tinygltf_source:
        vendor=args.tinygltf_source.resolve()
        pin=subprocess.check_output(["git","rev-parse","HEAD"],cwd=vendor,text=True).strip()
        if pin!=TINYGLTF_PIN:raise RuntimeError("TinyGLTF provenance checkout differs")
        for name in ("json.hpp","stb_image.h","stb_image_write.h","tiny_gltf.cc","tiny_gltf.h"):
            path="src/slic3r/GUI/ConvertModel/tinygltf/"+name
            original=git("cat-file","blob",after[path]["blob"]);reference=(vendor/name).read_bytes()
            if original!=reference:raise RuntimeError("Vendored dependency is not an exact upstream match: "+path)
            dependencies[path]={"kind":"exact_dependency_payload","upstream_repository":"https://github.com/syoyo/tinygltf","upstream_commit":pin,"upstream_path":name,"sha256":sha(original),"integration_obligation":True}
    historical_path="src/libslic3r/MeshBoolean.cpp";historical="7082e945b12f2e37584c3aa1dc68f513c8b4eee0"
    historical_tree=tree(historical)
    if historical_tree[historical_path]["blob"]!=after[historical_path]["blob"]:raise RuntimeError("Historical upstream identity differs")
    inherited={historical_path:{"kind":"exact_historical_upstream_file","upstream_commit":historical,"upstream_path":historical_path,"integration_obligation":True}}
    renamed="src/Orca-Flashforge.hpp";original_name="src/OrcaSlicer.hpp"
    if after[renamed]["blob"]!=before[original_name]["blob"]:raise RuntimeError("Exact header rename identity differs")
    inherited[renamed]={"kind":"exact_upstream_header_rename","upstream_commit":base,"upstream_path":original_name,"integration_obligation":True}
    rows=[]
    delta=git("diff","--name-status","--no-renames",base,fork).decode().splitlines()
    code_paths=[line.split("\t")[1] for line in delta if category(line.split("\t")[1]) in {"native","script_or_web","build_or_ci"}]
    print(f"Reading one batch of {len(code_paths)} source and build diffs",flush=True)
    patch_text=git("diff","--no-ext-diff","--no-renames","--unified=0",base,fork,"--",*code_paths).decode(errors="replace")
    patches={}
    for section in re.split(r"(?m)^diff --git ",patch_text)[1:]:
        header=section.split("\n",1)[0];names=shlex.split(header)
        if len(names)!=2 or not names[1].startswith("b/"):raise RuntimeError("Unrecognized diff header")
        patches[names[1][2:]]="diff --git "+section
    for line in delta:
        status,path=line.split("\t");kind=category(path)
        row={"path":path,"status":status,"category":kind,"before":before.get(path),"after":after.get(path),"behavior_or_integration_obligation":True}
        if kind in {"native","script_or_web","build_or_ci"}:
            row["changed_line_ranges"],row["deletion_only_hunks"],row["patch_sha256"]=hunks(patches.get(path,""))
            if status!="D":
                content=git("cat-file","blob",after[path]["blob"]);row["source_sha256"]=sha(content);row["source_lines"]=len(content.splitlines())
                if path in dependencies:row["implementation_provenance"]=dependencies[path]
                elif path in inherited:row["implementation_provenance"]=inherited[path]
                elif kind=="native" and not content:row["implementation_provenance"]={"kind":"empty_translation_unit","integration_obligation":True}
                else:row["implementation_provenance"]={"kind":"custom_or_unresolved_candidate","integration_obligation":True}
            row["execution_status"]="not_inventoried_yet"
        rows.append(row)
    releases={tag:tree(ref) for tag,ref in UPSTREAM_RELEASES.items()}
    print("Auditing cumulative source imports and merge residuals",flush=True)
    commits=[]
    for commit in git("rev-list","--reverse",BASELINE["common_ancestor"]+".."+fork).decode().splitlines():
        fields=git("show","-s","--format=%H%x00%P%x00%aI%x00%an%x00%s",commit).decode().strip().split("\0")
        parents=fields[1].split();record={"commit":fields[0],"parents":parents,"author_date":fields[2],"author":fields[3],"subject":fields[4]}
        current=tree(commit)
        if len(parents)>1:
            record["kind"]="snapshot_merge"
            record["src_tree_matches_import_parent"]=git("rev-parse",commit+":src")==git("rev-parse",parents[1]+":src")
            residual=[]
            for line in git("diff","--name-status","--no-renames",parents[1],commit).decode().splitlines():
                status,path=line.split("\t");row={"status":status,"path":path}
                if status=="M":
                    a=git("show",parents[1]+":"+path);b=git("show",commit+":"+path)
                    row["only_line_endings_changed"]=a.replace(b"\r\n",b"\n")==b.replace(b"\r\n",b"\n")
                residual.append(row)
            record["residual_changes_against_import_parent"]=residual
        else:
            record["kind"]="cumulative_source_import"
            eligible={p:m for p,m in current.items() if p.startswith("src/") and Path(p).suffix.lower() in NATIVE}
            scores={tag:sum(p in files and m["blob"]==files[p]["blob"] for p,m in eligible.items()) for tag,files in releases.items()}
            selected=max(scores,key=scores.get)
            record["exact_native_same_path_matches_by_release"]=scores
            record["best_of_tested_releases"]={"tag":selected,"commit":UPSTREAM_RELEASES[selected]}
            record["content_reference_is_inference"]=True
        commits.append(record)
    counts=collections.Counter(row["status"] for row in rows)
    categories=collections.Counter(row["category"] for row in rows if row["status"]!="D")
    candidates=[row for row in rows if row["category"]=="native" and row["status"]!="D" and row["path"] not in dependencies and row["path"] not in inherited]
    report={"schema_version":1,"baseline":BASELINE,"scope_method":"Exact Git tree delta against the coherent v2.3.0 content reference, with explicit byte-verified provenance and all deletions retained as obligations.",
        "status_counts":dict(counts),"surviving_category_counts":dict(categories),"native_candidates_after_verified_reuse":len(candidates),
        "verified_dependency_files":dependencies,"verified_upstream_reuse":inherited,"commit_inventory":commits,"files":rows,
        "complete_execution_denominator":False,"eligible_for_rebase":False,
        "limits":["Author names and generic commit subjects do not identify original implementation.","The six source imports are cumulative release snapshots, not six independent feature patches.","Best release scores compare three pinned releases; this is a content-baseline inference, not proof of each contributor's authorship.","Exact imported implementation retains integration obligations; provenance is not execution coverage.","Unknown source bodies, platform paths, scripts and deletion behavior are not credited as covered."]}
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"file":str(args.output),"status_counts":dict(counts),"surviving_categories":dict(categories),"native_candidates":len(candidates),"commits":len(commits)},indent=2))
if __name__=="__main__":main()
