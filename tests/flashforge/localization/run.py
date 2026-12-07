#!/usr/bin/env python3
"""Run original localization scripts against isolated fixtures with real coverage."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from mutations import run_controls

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "localization/tools"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, default=ROOT/"build/flashforge-localization")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    summary = {"schema_version":1,"status":"failed","platform":sys.platform,
               "whole_source_complete":False,"eligible_for_rebase":False,"coverage_exclusions":[],
               "recovered_after_workspace_reset":True,"known_findings":[
        {"status":"characterized_original_behavior","path":"localization/tools/AutoMergeXlsx.py",
         "finding":"Space-splitting a word longer than 79 characters without whitespace or hyphens never consumes input; the bounded test observes repeated output then interrupts it."},
        {"status":"characterized_original_behavior","path":"localization/tools/convertXlsxToMultiPo.py",
         "finding":"Blank/numeric source cells fail before the later None guard; non-ASCII source text raises UnicodeEncodeError."},
        {"status":"characterized_original_behavior","path":"localization/tools/AutoMergeXlsx.py",
         "finding":"Replacing a plural record drops both indexed translation lines and emits no replacement singular line."},
        {"status":"characterized_original_behavior","path":"localization/tools/AutoMergeDestPo.py",
         "finding":"Append checks invalid custom records but ignores invalid base records, which remain in the concatenated result."},
        {"status":"characterized_original_behavior","path":"localization/tools/AutoGetUnfinishedXlsx.py",
         "finding":"Only singular msgstr is inspected, so a completely translated plural record is still exported as unfinished."},
        {"status":"characterized_original_behavior","path":"localization/tools/PoRW.py",
         "finding":"Bare field keywords and empty helper values raise IndexError instead of returning an invalid-message result."},
        {"status":"characterized_original_behavior","path":"localization/tools/removeFuzzyMsgStr.py",
         "finding":"Clearing plural lines resets msgStr but leaves the cached msgStrPlural value unchanged."},
        {"status":"characterized_original_behavior","path":"localization/tools/AutoMergeXlsx.py",
         "finding":"Successful spreadsheet merge discards PO metadata headers because its reader excludes them."},
        {"status":"characterized_original_behavior","path":"localization/tools/AutoMergeXlsx.py",
         "finding":"Numeric context, identifier, or translation cells raise AttributeError before the destination is written."},
    ],"scope_notes":[
        "All twelve original scripts execute from exact frozen bytes; no program functions are mocked or rewritten.",
        "For command entry points, compile uses the original filename and bytes while __file__ points to the equivalent temporary fixture-tree position. All output stays in fixtures.",
        "The fixed external Windows pause command is replaced by a recording adapter; real PO and XLSX parsing/serialization use pinned polib/openpyxl.",
        "A real timer interrupts the original nonprogress loop. Observing that defect is not a claim that the algorithm terminates or is correct.",
        "Known defects are explicitly characterized; complete functional correctness and the repository rebase gate are not granted.",
        "Test sources were recovered after scratch reset. Conversion-main and automatic input fixtures were reconstructed; this result is from a fresh execution, not recovered old coverage data.",
    ]}
    try:
        import coverage
        import openpyxl
        import polib
        baseline=json.loads((HERE.parent/"baseline.json").read_text())
        summary["source_commit"]=baseline["fork_commit"]
        summary["checkout_commit"]=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        subprocess.run(["git","diff","--exit-code",baseline["fork_commit"],"--","localization/tools"],cwd=ROOT,check=True)
        paths=sorted(SOURCE.glob("*.py"))
        if len(paths)!=12:raise RuntimeError("All twelve frozen tools must be materialized in the sparse checkout")
        summary["source_sha256"]={str(path.relative_to(ROOT)):digest(path) for path in paths}
        for path in paths:
            original=subprocess.check_output(["git","show",baseline["fork_commit"]+":"+str(path.relative_to(ROOT))],cwd=ROOT)
            if original!=path.read_bytes():raise RuntimeError("Source bytes differ: "+str(path))
        summary["test_sha256"]={str(path.relative_to(ROOT)):digest(path) for path in [Path(__file__),HERE/"test_localization.py",HERE/"mutations.py",HERE/"requirements.txt"]}
        summary["versions"]={"python":sys.version,"coverage":coverage.__version__,"openpyxl":openpyxl.__version__,"polib":polib.__version__}
        os.environ["FF_TEST_TMP"]=str(build)
        os.environ.pop("FF_LOCALIZATION_SOURCE",None)
        cov=coverage.Coverage(data_file=str(build/".coverage"),branch=True,source=[str(SOURCE)],config_file=False)
        cov.erase()
        cov.start()
        spec=importlib.util.spec_from_file_location("flashforge_localization_tests",HERE/"test_localization.py")
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        suite=unittest.defaultTestLoader.loadTestsFromModule(module)
        log=io.StringIO()
        result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
        cov.stop()
        cov.save()
        (build/"tests.log").write_text(log.getvalue())
        cov.json_report(outfile=str(build/"coverage.json"),pretty_print=True)
        with (build/"coverage.txt").open("w") as stream:cov.report(file=stream,show_missing=True)
        report=json.loads((build/"coverage.json").read_text())
        summary["cases_run"]=result.testsRun
        summary["failures"]=[str(test)+": "+traceback for test,traceback in result.failures]
        summary["errors"]=[str(test)+": "+traceback for test,traceback in result.errors]
        summary["coverage"]=report["totals"]
        summary["files"]={name:{"summary":value["summary"],"missing_lines":value["missing_lines"],
                                "missing_branches":value["missing_branches"],"excluded_lines":value["excluded_lines"]}
                          for name,value in report["files"].items()}
        summary["function_coverage"]={
            "definition":"Named function regions reported by coverage.py; entry means at least one executable body line ran.",
            "num_functions":0,"entered_functions":0,"complete_function_regions":0,"files":{},
        }
        for name,value in report["files"].items():
            functions={key:region for key,region in value["functions"].items() if key}
            counts={"num_functions":len(functions),
                    "entered_functions":sum(bool(region["executed_lines"]) for region in functions.values()),
                    "complete_function_regions":sum(not region["missing_lines"] and not region["missing_branches"] for region in functions.values())}
            summary["function_coverage"]["files"][name]=counts
            for key,count in counts.items():summary["function_coverage"][key]+=count
        summary["uncovered_source_constraints"]=[
            {"path":"localization/tools/convertXlsxToMultiPo.py","line":20,"branch":[19,20],
             "reason":"_getSrcMsgid initializes strval as a string and only concatenates decoded strings, so it returns a string or raises before the later None guard."},
            {"path":"localization/tools/AutoMergeXlsx.py","branch":[50,39],
             "reason":"The for range includes zero and the i == 0 case always breaks, preventing normal iterator exhaustion. Its existing no-progress behavior is separately tested."},
        ]
        if len(summary["files"])!=12:raise RuntimeError("Coverage omitted an original tool")
        if any(value["excluded_lines"] for value in summary["files"].values()):raise RuntimeError("Source coverage exclusions are not permitted")
        summary["production_source_modified"]=False
        for path in paths:
            if digest(path)!=summary["source_sha256"][str(path.relative_to(ROOT))]:raise RuntimeError("A test changed original source")
        summary["mutation_controls"]=run_controls(SOURCE,build,HERE/"test_localization.py")
        if result.wasSuccessful() and all(control["status"]=="rejected_by_assertion" for control in summary["mutation_controls"]):
            summary["status"]="passed"
        for path in paths:
            if digest(path)!=summary["source_sha256"][str(path.relative_to(ROOT))]:raise RuntimeError("Mutation controls changed original source")
        summary["artifact_sha256"]={name:digest(build/name) for name in [".coverage","coverage.json","coverage.txt","tests.log"]}
    except Exception as error:
        import traceback
        summary["error"]=str(error)
        (build/"runner-error.log").write_text(traceback.format_exc())
    (build/"results.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
    print(json.dumps({key:summary.get(key) for key in ["status","cases_run","coverage","mutation_controls","failures","errors","error"]},indent=2))
    return 0 if summary["status"]=="passed" else 1

if __name__=="__main__":
    raise SystemExit(main())
