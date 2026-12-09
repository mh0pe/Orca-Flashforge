#!/usr/bin/env python3
"""Retain stable Orca's read-only preset bindings for the Android plugin host.

The stable desktop transaction implementation depends on wx Tab/Plater validation,
selection dialogs, project invalidation, and sidebar refresh. Android does not yet
offer that transaction seam. Its corresponding methods therefore raise an explicit
error before changing anything. They never fall back to raw config assignment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

ORCA_REVISION = "40c05129f566f3aef354ef4f9a6b3761fc678365"
SOURCE_SHA256 = "483b7bc19217bb6dc4bd8b5bddb818f137fb0e3e98f86b5650ebe38ef1dede1b"

UNAVAILABLE_IMPLEMENTATION = r'''
[[noreturn]] void unsupported_preset_mutation()
{
    throw std::runtime_error("Android's plugin host does not expose desktop preset transactions. "
                             "Use the app's preset editor; no preset or selection was changed.");
}

void PresetTransaction::set(const std::string&, const std::string&) { unsupported_preset_mutation(); }
PresetUpdateResult PresetTransaction::commit() { unsupported_preset_mutation(); }

void reload_local_bundle(const std::string&) { unsupported_preset_mutation(); }
std::vector<std::string> list_bundle_ids()
{
    throw std::runtime_error("Android's plugin host does not expose the desktop local-bundle directory. "
                             "Installed presets remain available through the preset bundle read API.");
}

'''

READ_ONLY_EDITOR_BINDINGS = r'''    preset.attr("supports_mutation") = false;
    bundles.attr("supports_local_directory") = false;
    py::class_<PresetUpdateResult>(preset, "PresetUpdateResult", "Desktop preset result type; Android never fabricates a successful update.")
        .def_readonly("type", &PresetUpdateResult::type)
        .def_readonly("target_name", &PresetUpdateResult::target_name)
        .def_readonly("selection_changed", &PresetUpdateResult::selection_changed)
        .def_readonly("slot_number", &PresetUpdateResult::slot_number)
        .def_readonly("slot_assignment_changed", &PresetUpdateResult::slot_assignment_changed)
        .def_readonly("shared_slots", &PresetUpdateResult::shared_slots)
        .def_readonly("keys", &PresetUpdateResult::keys)
        .def_readonly("dirty", &PresetUpdateResult::dirty)
        .def_property_readonly("category", [](const PresetUpdateResult& result) { return preset_tab_name(result.type); });

    py::class_<PresetTransaction>(preset, "PresetTransaction", "Desktop transaction type; mutation is unavailable in this Android host.")
        .def_readonly("type", &PresetTransaction::type)
        .def_readonly("target_name", &PresetTransaction::target_name)
        .def_readonly("selection_changed", &PresetTransaction::selection_changed)
        .def_property_readonly("slot_number", [](const PresetTransaction& transaction) {
            return transaction.filament ? transaction.slot_number : -1;
        })
        .def_property_readonly("category", [](const PresetTransaction& transaction) { return preset_tab_name(transaction.type); })
        .def_property_readonly("staged_keys", [](const PresetTransaction& transaction) {
            std::vector<std::string> keys;
            for (const auto& item : transaction.staged)
                keys.push_back(item.first);
            return keys;
        })
        .def("set", &PresetTransaction::set, py::arg("key"), py::arg("value"))
        .def("commit", &PresetTransaction::commit);

    py::class_<PresetEditor>(preset, "PresetEditor", "Preset category handle. Android supports preset reads; mutations raise an explicit error.")
        .def_readonly("type", &PresetEditor::type)
        .def("begin_update", [](const PresetEditor&, py::args, py::kwargs) -> PresetTransaction {
            unsupported_preset_mutation();
        })
        .def("update", [](const PresetEditor&, py::args, py::kwargs) {
            unsupported_preset_mutation();
        });
    preset.attr("process") = py::cast(PresetEditor{Preset::TYPE_PRINT});
    preset.attr("printer") = py::cast(PresetEditor{Preset::TYPE_PRINTER});
    preset.attr("filament") = py::cast(PresetEditor{Preset::TYPE_FILAMENT});

'''


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def generate(source: Path) -> tuple[str, dict]:
    raw = source.read_bytes()
    if sha(raw) != SOURCE_SHA256:
        raise ValueError(f"unreviewed preset bindings: expected SHA256 {SOURCE_SHA256}")
    text = raw.decode("utf-8")

    def between(start: str, end: str) -> str:
        if text.count(start) != 1 or text.count(end) != 1:
            raise ValueError("missing or ambiguous reviewed preset source anchor")
        return text[text.index(start):text.index(end, text.index(start))]

    types = between("struct PresetUpdateResult\n", "GUI::GUI_App& require_gui_app()\n")
    old_implementation = between("// Marker for a user-declined selection:", "} // namespace\n\nvoid host_bindings::register_presets")
    text = text.replace(old_implementation, types + UNAVAILABLE_IMPLEMENTATION, 1)
    old_editors = between('    py::class_<PresetUpdateResult>(preset, "PresetUpdateResult",',
                          '    py::class_<Preset, std::unique_ptr<Preset, py::nodelete>>(host, "Preset")')
    text = text.replace(old_editors, READ_ONLY_EDITOR_BINDINGS, 1)
    read_only = text[text.index('    py::class_<Preset, std::unique_ptr<Preset, py::nodelete>>(host, "Preset")'):]
    text = "\n".join(line for line in text.split("\n")
                     if not re.match(r"#include\s*<(?:slic3r/GUI/|wx/)", line)
                     and line != '#include "PluginHostUi.hpp"')
    text = text.replace('#include "PluginHostBindings.hpp"',
                        '#include "slic3r/plugin/host/PluginHostBindings.hpp"', 1)
    text = text.replace('"Reload one local preset bundle from the active user\'s _local directory."',
                        '"Unavailable on Android; raises before changing any preset."', 1)
    text = text.replace('"IDs of local preset bundles in the active user\'s _local directory that reload_local() accepts, "\n'
                        '                "including bundles added after startup."',
                        '"Unavailable on Android; use the preset bundle read API for installed presets."', 1)
    for forbidden in ("GUI::", "wxString", "PluginHostUi::", "require_gui_app"):
        if forbidden in text:
            raise ValueError(f"unadapted desktop integration remains: {forbidden}")
    receipt = {"schema": 1, "upstream_revision": ORCA_REVISION, "source_sha256": SOURCE_SHA256,
               "source_bytes": len(raw), "output_sha256": sha(text.encode("utf-8")),
               "output_bytes": len(text.encode("utf-8")), "unchanged_read_api_sha256": sha(read_only.encode("utf-8")),
               "unchanged_read_api_bytes": len(read_only.encode("utf-8")),
               "supported": ["Preset metadata and serialized config reads", "PresetCollection enumeration and selection reads",
                             "PresetBundle and full-config reads"],
               "explicitly_unavailable": ["preset selection/edit transactions", "desktop local-bundle directory enumeration/reload"],
               "validation": "deterministic source extraction only; no compiler or runtime claim"}
    return text, receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    try:
        output, receipt = generate(args.source)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(1, f"extract_plugin_presets: {exc}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="utf-8")
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
