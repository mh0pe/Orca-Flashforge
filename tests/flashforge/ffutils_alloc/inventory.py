#!/usr/bin/env python3
"""Byte-bound lexical inventory of every explicit FFUtils body, including inactive routes.

This source scanner is not a C++ parser. It inventories these two pinned files
without a native toolchain and refuses a changed definition census. Native
compilation and compiler-emission observations remain separate future evidence.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
TARGET_HASHES = {
    "src/slic3r/GUI/FFUtils.cpp": "64e4a705e9a5ab5874eac74759ea25a278d1e6f36ab7ee0e1443a92441f92896",
    "src/slic3r/GUI/FFUtils.hpp": "95296bf0aaa0b334eb41d4c1550c4b6eb36544e63cdcb0a06397c29f244ec8fa",
}
UNREACHED = {"getPid", "flashforgeWebsite", "privacyPolicy", "userAgreement", "userRegister", "passwordForget", "CreateWebView"}
EXPECTED_METHODS = [
    "getBitmapFileName", "getPrinterName", "getPrinterModelId", "getPid", "isPrinterSupportAms",
    "isPrinterSupportCoolingFan", "isPrinterSupportDeviceFilter", "isNozzlesPrinter", "convertStatus",
    "convertStatus", "converDeviceError", "utf8Substr", "truncateString", "wxString2StdString", "trimString",
    "elideString", "elideString", "wrapString", "wrapString", "getStringLines", "flashforgeWebsite",
    "privacyPolicy", "userAgreement", "userRegister", "passwordForget", "calcContainedRect",
    "getTimestampMsStr", "urlUnescape", "getHttpHeaders", "CreateWebView",
]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def mask_noncode(source):
    """Preserve positions while masking comments and ordinary C++ string/char literals."""
    pattern = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    return pattern.sub(lambda item: re.sub(r"[^\n]", " ", item.group()), source)


def position(source, offset):
    return {"line": source.count("\n", 0, offset) + 1,
            "column": offset - source.rfind("\n", 0, offset)}


def close_brace(masked, start):
    depth = 0
    for i in range(start, len(masked)):
        if masked[i] == "{": depth += 1
        elif masked[i] == "}":
            depth -= 1
            if depth == 0: return i + 1
    raise ValueError("Unbalanced source body")


def record(source, name, kind, start, opening, end, planned):
    return {
        "name": name, "kind": kind, "mangled_name": "",
        "definition_extent": {"start": position(source, start), "end": position(source, end)},
        "body_extents": [{"start": position(source, opening), "end": position(source, end)}],
        "definition_sha256": hashlib.sha256(source[start:end].encode()).hexdigest(),
        "body_sha256": hashlib.sha256(source[opening:end].encode()).hexdigest(),
        "planned_lane": planned, "execution_status": "not_executed",
    }


def build_inventory():
    files = []
    for relative, expected in TARGET_HASHES.items():
        path = ROOT / relative
        if digest(path) != expected: raise ValueError("Pinned source changed: " + relative)
        source = path.read_text()
        masked = mask_noncode(source)
        obligations = []
        if relative.endswith(".cpp"):
            pattern = re.compile(r"^[ \t]*(?:[\w:<>,*&]+[ \t]+)+[*&]*[ \t]*FFUtils::(\w+)\s*\([^;{}]*\)\s*\{", re.M)
            names = []
            for found in pattern.finditer(masked):
                name = found.group(1); names.append(name)
                opening = masked.index("{", found.start(), found.end())
                end = close_brace(masked, opening)
                signature = " ".join(source[found.start():opening].split())
                planned = "selected_allocation_guard_and_restoration" if name in {"urlUnescape", "getHttpHeaders"} else "retained_unselected_source_obligation"
                obligations.append(record(source, signature, "OUT_OF_LINE_METHOD", found.start(), opening, end, planned))
            if names != EXPECTED_METHODS: raise ValueError("Method inventory changed: " + repr(names))
            lambdas = list(re.finditer(r"\[\s*\]\s*\([^{};]*\)\s*(?:->\s*[\w:]+\s*)?\{", masked))
            if len(lambdas) != 3: raise ValueError("Expected all three original lambdas")
            for found in lambdas:
                opening = masked.index("{", found.start(), found.end())
                end = close_brace(masked, opening)
                location = position(source, found.start())
                owners = [item for item in obligations if item["kind"] == "OUT_OF_LINE_METHOD" and
                          item["definition_extent"]["start"]["line"] <= location["line"] <= item["definition_extent"]["end"]["line"]]
                if len(owners) != 1: raise ValueError("Lambda owner is ambiguous")
                name = owners[0]["name"] + "::<lambda@" + str(location["line"]) + ":" + str(location["column"]) + ">"
                obligations.append(record(source, name, "LAMBDA", found.start(), opening, end,
                                          "selected_header_callback_restoration" if location["line"] == 496 else "retained_unselected_source_obligation"))
        else:
            constructors = list(re.finditer(r"\bFFPrinterPreset\s*\([^{};]*\)\s*(?::[^{};]*)?\{", masked))
            if len(constructors) != 2: raise ValueError("Expected both inline preset constructors")
            for found in constructors:
                opening = masked.index("{", found.start(), found.end())
                end = close_brace(masked, opening)
                signature = " ".join(source[found.start():opening].split())
                obligations.append(record(source, "Slic3r::GUI::" + signature, "INLINE_CONSTRUCTOR",
                                          found.start(), opening, end, "retained_static_initialization_obligation"))
        obligations.sort(key=lambda item: (item["definition_extent"]["start"]["line"], item["definition_extent"]["start"]["column"]))
        files.append({"path": relative, "source_sha256": expected,
                      "inventory_method": "pinned_source_lexical_body_inventory", "parse_valid": None,
                      "explicit_bodies": len(obligations), "obligations": obligations})
    if sum(item["explicit_bodies"] for item in files) != 35: raise ValueError("Expected 35 explicit bodies")
    return {
        "schema_version": 1, "source_commit": PIN, "generator_sha256": digest(__file__),
        "inventory_kind": "pinned_lexical_source_inventory_not_native_ast",
        "complete_source_inventory": False, "eligible_for_rebase": False,
        "native_compilation": False, "native_execution": False, "files": files,
        "explicit_body_census": {"out_of_line_methods": 30, "nested_lambdas": 3, "inline_constructors": 2, "total": 35},
        "platform_obligations": [
            {"path": "src/slic3r/GUI/FFUtils.cpp", "start_line": 12, "end_line": 16,
             "kind": "conditional_sdk_imports", "status": "retained_not_executed"},
            {"path": "src/slic3r/GUI/FFUtils.cpp", "start_line": 542, "end_line": 543,
             "platform": "windows", "condition": "__WIN32__", "status": "unmeasured"},
            {"path": "src/slic3r/GUI/FFUtils.cpp", "start_line": 544, "end_line": 545,
             "platform": "macos", "condition": "__WXOSX__", "status": "unmeasured"},
            {"path": "src/slic3r/GUI/FFUtils.cpp", "start_line": 546, "end_line": 547,
             "platform": "linux_other", "condition": "else", "status": "unmeasured"},
        ],
        "unresolved_behavior_obligations": [
            "getPid requires the actual MultiComMgr and valid LAN/WAN device state; no substitute is linked.",
            "All five GUI_App language-dependent URL methods remain unmeasured.",
            "CreateWebView is retained for Linux, Windows and macOS; this lane creates none.",
            "wrapString(wxWindow*) may not advance when width is below the first glyph. No positive fixture manufactures a completion.",
            "The wxDC wrap lambda calls C isspace on wxUniChar; positive cases use ASCII only. Non-ASCII domain safety remains unresolved.",
            "The header callback calls C tolower on plain char; positive header/key fixtures use ASCII only. Non-ASCII malformed input is not credited.",
            "UTF-8 truncation outputs are byte characterizations. No invalid output is submitted to a decoder.",
            "Only the selected easy-handle calloc and URL-decoder malloc failures are planned. Other allocation failures, TLS, redirects, public networking, translated catalogs and other backends remain unmeasured.",
            "Compiler-generated bodies, template instantiations and branches absent from this configuration are not inferred from lexical bodies.",
        ],
        "limitations": [
            "Every explicit definition in the two pinned files is retained, including application-dependent and inactive platform obligations.",
            "Lexical span matching is not C++ parsing, compilation, native execution, ABI equivalence or a complete application inventory.",
            "Whole-source function/data sections and linker garbage collection form an explicitly limited allocation-failure supplement. Missing emission stays unknown.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "source-obligations.json")
    args = parser.parse_args()
    result = build_inventory()
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": "source_inventory_only", "path": str(args.output), "sha256": digest(args.output),
                      "explicit_bodies": 35, "native_execution": False}, indent=2))


if __name__ == "__main__":
    main()
