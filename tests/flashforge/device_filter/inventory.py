#!/usr/bin/env python3
"""Pinned lexical bodies for complete original device-filter and dependency files.

This bounded scanner is not a C++ parser. It preserves inactive platform bodies,
inline methods and the native-show lambda independently of compiler emission.
"""
from __future__ import annotations
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
DEVICE = "src/slic3r/GUI/FlashForge/DeviceFilterPopup"
POPUP = "src/slic3r/GUI/Widgets/PopupWindow"
TARGETS = [stem + suffix for stem in (DEVICE, "src/slic3r/GUI/FFUtils", POPUP) for suffix in (".cpp", ".hpp")]
DEVICE_METHODS = [
    "DeviceFilterItem", "~DeviceFilterItem", "SetLabel", "messureSize", "SetSelect", "SetHover", "SetPressed",
    "SetTopCornerRound", "SetBottomCornerRound", "onPaint", "convertEventPoint", "onEnter", "onLeave", "onMouseDown",
    "onMouseUp", "updateChildrenBackground", "sendEvent", "mouseUpEvent", "DeviceStatusFilterItem", "mouseUpEvent",
    "SetStatus", "DeviceTypeFilterItem", "IsChecked", "SetChecked", "updateChildrenBackground", "mouseDownEvent",
    "messureSize", "updateBitmap", "DeviceFilterPopupWindow", "~DeviceFilterPopupWindow", "Create", "Popup",
    "OnDismiss", "AddItem", "ClearItems", "ProcessLeftDown", "ProcessLeftUp", "ProcessMotion",
    "DeviceFilterPopupWindow", "~DeviceFilterPopupWindow", "Create", "Popup", "OnDismiss", "AddItem", "ClearItems",
    "onPaint", "ProcessLeftDown",
]
INLINE_METHODS = ["DeviceFilterEvent", "Clone", "SetValid", "IsValid", "IsSelect", "IsPressed", "mouseDownEvent",
                  "GetStatus", "mouseDownEvent", "mouseUpEvent"]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def mask_noncode(source):
    pattern = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    return pattern.sub(lambda item: re.sub(r"[^\n]", " ", item.group()), source)


def close_brace(masked, start):
    depth = 0
    for index in range(start, len(masked)):
        if masked[index] == "{": depth += 1
        elif masked[index] == "}":
            depth -= 1
            if not depth: return index + 1
    raise ValueError("Unbalanced original source body")


def position(source, offset):
    return {"line": source.count("\n", 0, offset) + 1, "column": offset - source.rfind("\n", 0, offset)}


def record(source, masked, found, kind, label=None):
    opening = masked.index("{", found.start(), found.end()); end = close_brace(masked, opening)
    signature = " ".join(source[found.start():opening].split())
    line = position(source, found.start())["line"]
    lane = "public_base_status_or_linux_popup_behavior"
    if 246 <= line <= 314 and "DeviceTypeFilterItem::" in signature: lane = "unexecuted_icon_class_dependency"
    if 317 <= line <= 421: lane = "unexecuted_macos_body"
    if signature.startswith("void DeviceFilterPopupWindow::onPaint"): lane = "unexecuted_original_unbound_handler"
    if kind == "INLINE_BODY" and line >= 106: lane = "unexecuted_icon_class_dependency"
    return {"name": label or signature, "kind": kind, "mangled_name": "",
        "definition_extent": {"start": position(source, found.start()), "end": position(source, end)},
        "body_extents": [{"start": position(source, opening), "end": position(source, end)}],
        "definition_sha256": hashlib.sha256(source[found.start():end].encode()).hexdigest(),
        "body_sha256": hashlib.sha256(source[opening:end].encode()).hexdigest(),
        "planned_lane": lane, "execution_status": "not_executed"}


def build_inventory():
    helper = ROOT / "tests/flashforge/ffutils/inventory.py"
    spec = importlib.util.spec_from_file_location("device_filter_original_ffutils_inventory", helper)
    ffutils = importlib.util.module_from_spec(spec); spec.loader.exec_module(ffutils)
    inherited = ffutils.build_inventory()
    files = []
    for relative in TARGETS:
        path = ROOT / relative; original = path.read_bytes()
        if subprocess.check_output(["git", "show", PIN + ":" + relative], cwd=ROOT) != original:
            raise ValueError("Original production Git blob changed: " + relative)
        if "FFUtils." in relative:
            item = next(entry for entry in inherited["files"] if entry["path"] == relative)
            for body in item["obligations"]:
                body["planned_lane"] = "original_native_window_elision_dependency" if body["name"] == "wxString FFUtils::elideString(wxWindow* wnd, const wxString& str, int width)" else "retained_unexecuted_dependency_body"
            item.update(generated_obligations=[], custom_scope_candidate=True)
            files.append(item); continue
        source = original.decode(); masked = mask_noncode(source)
        if path.name == "DeviceFilterPopup.cpp":
            pattern = re.compile(r"^[ \t]*[^\n;{}]*(?:DeviceFilterItem|DeviceStatusFilterItem|DeviceTypeFilterItem|DeviceFilterPopupWindow)::(?P<method>~?\w+)\s*\([^;{}]*\)(?:\s*const)?(?:\s*:\s*[^{}]*)?\s*\{", re.M)
            matches = list(pattern.finditer(masked))
            if [match.group("method") for match in matches] != DEVICE_METHODS: raise ValueError("Original device method census differs")
            bodies = [record(source, masked, match, "OUT_OF_LINE_METHOD") for match in matches]
            show = list(re.finditer(r"\[this\]\s*\([^{};]*\)\s*\{", masked))
            if len(show) != 1: raise ValueError("Original show lambda census differs")
            bodies += [record(source, masked, show[0], "LAMBDA", "DeviceFilterItem::DeviceFilterItem::<show-lambda>")]
        elif path.name == "DeviceFilterPopup.hpp":
            pattern = re.compile(r"\b(?P<method>DeviceFilterEvent|Clone|SetValid|IsValid|IsSelect|IsPressed|GetStatus|mouseDownEvent|mouseUpEvent)\s*\([^;{}]*\)\s*(?:const\s*)?(?:override\s*)?(?::[^;{}]*)?\{")
            matches = list(pattern.finditer(masked))
            if [match.group("method") for match in matches] != INLINE_METHODS: raise ValueError("Original device inline census differs")
            bodies = [record(source, masked, match, "INLINE_BODY") for match in matches]
        elif path.name == "PopupWindow.cpp":
            pattern = re.compile(r"^[ \t]*[^\n;{}]*(?P<method>GetTopParent|PopupWindow::Create|PopupWindow::~PopupWindow|PopupWindow::topWindowActiavate)\s*\([^;{}]*\)\s*\{", re.M)
            matches = list(pattern.finditer(masked))
            if [match.group("method") for match in matches] != ["GetTopParent", "PopupWindow::Create", "PopupWindow::~PopupWindow", "PopupWindow::topWindowActiavate"]:
                raise ValueError("Original native popup context census differs")
            bodies = [record(source, masked, match, "ORIGINAL_CONTEXT_BODY") for match in matches]
            for body in bodies: body["planned_lane"] = "unchanged_context_no_custom_file_credit"
        else:
            matches = list(re.finditer(r"\bPopupWindow\s*\([^;{}]*\)\s*\{", masked))
            if len(matches) != 2: raise ValueError("Original popup inline constructor census differs")
            bodies = [record(source, masked, match, "ORIGINAL_CONTEXT_INLINE_BODY") for match in matches]
            for body in bodies: body["planned_lane"] = "unchanged_context_no_custom_file_credit"
        bodies.sort(key=lambda body: (body["definition_extent"]["start"]["line"],body["definition_extent"]["start"]["column"]))
        files.append({"path": relative, "source_sha256": digest(path), "parse_valid": None,
            "inventory_method": "pinned_source_lexical_body_inventory", "explicit_bodies": len(bodies), "obligations": bodies,
            "generated_obligations": [], "custom_scope_candidate": relative.startswith(DEVICE)})
    return {"schema_version": 1, "source_commit": PIN, "generator_sha256": digest(__file__),
        "dependency_inventory_generator": {"path": str(helper.relative_to(ROOT)), "sha256": digest(helper)},
        "inventory_kind": "pinned_lexical_source_inventory_not_native_ast", "files": files,
        "explicit_body_census": {item["path"]: item["explicit_bodies"] for item in files},
        "generated_obligation_count": 0, "complete_source_inventory": False, "eligible_for_rebase": False,
        "native_compilation": False, "native_execution": False, "coverage_credit": False, "source_exclusions": [], "branch_exclusions": [],
        "platform_obligations": [
            {"path": DEVICE+".cpp", "start_line": 317, "end_line": 421, "condition": "__WXMAC__", "status": "unexecuted"},
            {"path": DEVICE+".cpp", "start_line": 428, "end_line": 430, "condition": "__WINDOWS__", "status": "unexecuted"},
            *inherited["platform_obligations"]],
        "unexecuted_state_obligations": [
            "Every DeviceTypeFilterItem/icon body stays unexecuted. The whole original TU is compiled; genuine icon/application sections are explicitly eligible for linker section garbage collection, without substitute symbols.",
            "The original Linux DeviceFilterPopupWindow::onPaint has no event binding; this fixture does not bind or invoke it.",
            "macOS popup mouse dispatch and Windows double buffering stay unexecuted.",
            "Physical inside-item pointer/capture paths, capture loss, invalid parents, duplicate/foreign/dangling/null row pointers and failed native Create remain unforced. Incidental emitted counters never imply exhaustive state coverage.",
            "The custom eventObject field is borrowed. Sender destruction before queue delivery and malformed event types are outside this valid lifetime profile.",
            "Genuine PopupWindow context is unchanged upstream code; its record cannot add custom-file coverage.",
            "Only native wxWindow elision is intentionally used from FFUtils. All 35 FFUtils explicit bodies remain in the inventory, with no duplicate aggregate credit inferred.",
            "Non-unit DPI, other wx/platform versions, font substitutions, integer-overflow dimensions, allocation failures and exceptional branches remain unresolved.",
            "The show/hide, native outside-click and raster admissions require actual execution. Source-only preparation does not prove them.",
        ],
        "limitations": [
            "Lexical spans retain every explicit body in these six pinned files but are not AST or complete application inventories.",
            "Compiler-generated methods, ABI destructors, instantiations, missing emissions and all zero/throw branches remain uncredited until raw evidence exists.",
            "Lean proves only the independent transition/layout definitions when executed later; finite native comparisons do not prove universal C++ refinement."]}


if __name__ == "__main__":
    result=build_inventory(); output=HERE/"source-obligations.json"
    output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"status":"lexical_source_inventory_only","body_counts":result["explicit_body_census"],
        "sha256":digest(output),"native_execution":False},indent=2))
