#!/usr/bin/env python3
"""Pinned lexical inventory; no C++ parsing, compilation or execution is implied."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
WIDGETS = "src/slic3r/GUI/Widgets/"
TARGETS = [WIDGETS + name + suffix for name in ("StaticBox", "StateHandler", "StateColor") for suffix in (".cpp", ".hpp")]
EXPECTED_METHODS = {
    "StaticBox.cpp": ["StaticBox", "StaticBox", "Create", "SetCornerRadius", "SetBorderWidth", "SetBorderColor",
        "SetBorderColorNormal", "SetBackgroundColor", "SetBackgroundColorNormal", "SetBackgroundColor2",
        "GetParentBackgroundColor", "eraseEvent", "paintEvent", "render", "doRender"],
    "StateHandler.cpp": ["StateHandler", "~StateHandler", "attach", "attach", "attach_child", "remove_child",
        "update_binds", "set_state", "StateHandler", "changed", "changed"],
    "StateColor.cpp": ["GetLAB", "LAB_Delta_E", "GetColorDifference", "GetLightness", "SetLightness", "LightenDarkenColor",
        "GetDarkMap", "SetDarkMode", "lightModeColorFor", "darkModeColorFor", "StateColor", "StateColor", "StateColor",
        "append", "append", "append", "clear", "states", "defaultColor", "colorForStates", "colorForStatesNoDark",
        "colorIndexForStates", "setColorForStates", "setTakeFocusedAsHovered"],
}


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
    raise ValueError("Unbalanced original body")


def position(source, offset):
    return {"line": source.count("\n", 0, offset) + 1, "column": offset - source.rfind("\n", 0, offset)}


def body_record(source, masked, found, kind, label=None):
    opening = masked.index("{", found.start(), found.end())
    end = close_brace(masked, opening)
    signature = " ".join(source[found.start():opening].split())
    return {"name": label or signature, "kind": kind, "mangled_name": "",
        "definition_extent": {"start": position(source, found.start()), "end": position(source, end)},
        "body_extents": [{"start": position(source, opening), "end": position(source, end)}],
        "definition_sha256": hashlib.sha256(source[found.start():end].encode()).hexdigest(),
        "body_sha256": hashlib.sha256(source[opening:end].encode()).hexdigest(),
        "planned_lane": "original_body_retained_no_execution_inferred", "execution_status": "not_executed"}


def build_inventory():
    files = []
    for relative in TARGETS:
        path = ROOT / relative
        actual = path.read_bytes()
        if subprocess.check_output(["git", "show", PIN + ":" + relative], cwd=ROOT) != actual:
            raise ValueError("Original Git source differs: " + relative)
        source = actual.decode(); masked = mask_noncode(source); bodies = []; generated = []
        if path.suffix == ".cpp":
            pattern = re.compile(r"^[ \t]*[^\n;{}]*(?:StaticBox|StateHandler|StateColor)::(?P<method>~?\w+)\s*\([^;{}]*\)(?:\s*const)?(?:\s*:\s*[^{}]*)?\s*\{", re.M)
            matches = list(pattern.finditer(masked))
            if [item.group("method") for item in matches] != EXPECTED_METHODS[path.name]:
                raise ValueError("Original method census differs: " + repr([item.group("method") for item in matches]))
            bodies += [body_record(source, masked, item, "OUT_OF_LINE_METHOD") for item in matches]
            if path.name == "StateHandler.cpp":
                matches = list(re.finditer(r"\[child\]\s*\([^{};]*\)\s*\{", masked))
                if len(matches) != 1: raise ValueError("Original remove_child lambda census differs")
                bodies += [body_record(source, masked, item, "LAMBDA", "StateHandler::remove_child::<lambda>") for item in matches]
            if path.name == "StateColor.cpp":
                matches = list(re.finditer(r"^[ \t]*[^\n;{}]*\b(?P<free>operator<|darkModeColorFor2|revert)\s*\([^;{}]*\)\s*\{", masked, re.M))
                if [item.group("free") for item in matches] != ["operator<", "darkModeColorFor2", "revert"]:
                    raise ValueError("Original free-function census differs")
                bodies += [body_record(source, masked, item, "FREE_FUNCTION") for item in matches]
            if path.name == "StaticBox.cpp":
                if source.count("BEGIN_EVENT_TABLE(StaticBox, wxWindow)") != 1 or source.count("END_EVENT_TABLE()") != 1:
                    raise ValueError("Original event table differs")
                for name in ("StaticBox::GetEventTable", "StaticBox::GetEventHashTable"):
                    generated.append({"name": name, "kind": "WX_EVENT_TABLE_GENERATED_FUNCTION", "start_line": 6, "end_line": 12,
                        "status": "pending_actual_compiler_emission", "coverage_credit": False,
                        "excluded_from_source_or_branch_denominator": False})
        else:
            pattern = re.compile(r"\b(?P<method>StateColor|count|fillOne|fill|states)\s*\([^;{}]*\)\s*(?:const\s*)?\{")
            matches = list(pattern.finditer(masked))
            expected = {"StaticBox.hpp": [], "StateHandler.hpp": ["states"], "StateColor.hpp": ["StateColor", "count", "fill", "fillOne", "fill"]}[path.name]
            if [item.group("method") for item in matches] != expected:
                raise ValueError("Original inline/template census differs: " + repr([item.group("method") for item in matches]))
            bodies += [body_record(source, masked, item, "INLINE_OR_TEMPLATE_BODY", path.stem + "::" + " ".join(source[item.start():masked.index("{", item.start(), item.end())].split())) for item in matches]
        bodies.sort(key=lambda item: (item["definition_extent"]["start"]["line"], item["definition_extent"]["start"]["column"]))
        files.append({"path": relative, "source_sha256": digest(path), "parse_valid": None,
            "inventory_method": "pinned_source_lexical_body_inventory", "explicit_bodies": len(bodies), "obligations": bodies,
            "generated_obligations": generated, "custom_scope_candidate": path.name == "StaticBox.cpp"})
    return {"schema_version": 1, "source_commit": PIN, "generator_sha256": digest(__file__),
        "inventory_kind": "pinned_lexical_source_inventory_not_native_ast", "files": files,
        "explicit_body_census": {item["path"]: item["explicit_bodies"] for item in files},
        "generated_obligation_count": 2, "complete_source_inventory": False, "eligible_for_rebase": False,
        "native_compilation": False, "native_execution": False, "coverage_credit": False,
        "source_exclusions": [], "branch_exclusions": [],
        "platform_obligations": [
            {"path": WIDGETS + "StaticBox.cpp", "start_line": 116, "end_line": 122, "condition": "__WXMSW__", "status": "unexecuted"},
            {"path": WIDGETS + "StaticBox.cpp", "start_line": 138, "end_line": 157, "condition": "__WXMSW__", "status": "unexecuted",
             "custom_changed_line": 156, "excluded_from_source_or_branch_denominator": False}],
        "unexecuted_state_obligations": [
            "StaticBox::eraseEvent is unbound in the original event table and is not invoked directly.",
            "Non-unit DC content scale, zero or negative native dimensions, negative radius/width, failed Create and allocation failures remain unforced.",
            "StateHandler child attachment/removal, direct set_state and borrowed-color misuse are not replaced or inferred from ordinary StaticBox use.",
            "The original second-edge Unbind uses owner_ rather than the handler; this profile makes no symmetric-unbind guarantee.",
            "StateColor LAB/color-science and unrelated public helper bodies remain in the denominator regardless of emission or execution.",
            "Other platforms, compiler-generated ABI bodies, template instantiations and inactive branches remain unresolved."],
        "limitations": ["Lexical spans are not an AST, compiler-emission proof or complete application inventory.",
            "All six original files remain bound. StateHandler/StateColor are unchanged upstream dependencies, not extra custom-file credit.",
            "Native emitted function, line and branch records will be retained separately without deleting missing or zero-count source obligations."]}


if __name__ == "__main__":
    result = build_inventory()
    output = HERE / "source-obligations.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": "lexical_source_inventory_only", "body_counts": result["explicit_body_census"],
                      "generated_obligations": 2, "native_execution": False, "sha256": digest(output)}, indent=2))
