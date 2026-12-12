#!/usr/bin/env python3
"""Build Android's audit manager from the reviewed Orca source, retaining its policy.

The source and public header are pinned to Orca 40c05129f566f3aef354ef4f9a6b3761fc678365.
Only the wx presentation/dispatch code and native testing seams are replaced. Any
upstream change requires an explicit review; an unknown input fails the build.
No permission is granted by this generator or by a test prompt in its output.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ORCA_REVISION = "40c05129f566f3aef354ef4f9a6b3761fc678365"
SOURCE_SHA256 = "7e4ac2961cefaf5733e0391532a07fe9ad27303847c0345d801d9462281716b3"
HEADER_SHA256 = "2e3c75b30f6779cb7d9aeee2e09ded0c3a3e5bd98e58af3ef40580211f1d5fa1"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


ANDROID_MESSAGES = r'''// Android presentation only. Permission targets and persistence remain upstream.
std::string audit_message(AuditEventCategory category, const std::string& plugin_name,
                          const std::string& event_name, const std::vector<std::string>& targets)
{
    const std::string who = "Plugin \"" + plugin_name + "\" ";
    if (targets.empty())
        return who + "requests permission for Python audit event \"" + event_name +
               "\".\n\nThis operation exposes no target for the audit hook to display.";

    std::string target_list;
    for (const auto& target : targets)
        target_list += target + "\n";
    switch (category) {
    case AuditEventCategory::FsRead:
        return who + "requests read access to:\n" + target_list;
    case AuditEventCategory::FsReadWrite:
        return who + "requests read/write access to:\n" + target_list;
    case AuditEventCategory::FsCreate:
        return who + "requests file creation:\n" + target_list +
               "\nApproval applies only to this operation and is not remembered.";
    case AuditEventCategory::FsDelete:
        return who + "requests file deletion:\n" + target_list +
               "\nApproval applies only to this operation and is not remembered.";
    case AuditEventCategory::Http:
        return who + "requests network access to:\n" + target_list +
               "\nApproval covers HTTP or HTTPS and raw connections to the listed hosts, without port restrictions. "
               "A URL containing a path, query or port is covered only as that exact URL.";
    case AuditEventCategory::Socket:
        return who + "requests raw network connections to:\n" + target_list +
               "\nApproval does not restrict ports.";
    case AuditEventCategory::ProcessCreate:
        return who + "requests execution of:\n" + target_list;
    case AuditEventCategory::ProcessReplace:
        return who + "requests replacement of the running application with:\n" + target_list;
    case AuditEventCategory::Threading:
        return who + "requests permission to create a thread.";
    default:
        return who + "requests permission for Python audit event \"" + event_name + "\".";
    }
}

std::string permission_denied_message(const std::string& plugin_name, const std::vector<std::string>& targets)
{
    std::string message = "Plugin \"" + plugin_name + "\" attempted a file creation or deletion that needs permission:\n";
    for (const auto& target : targets)
        message += target + "\n";
    return message + "\nThis worker-thread operation was denied. A saved read or write grant cannot authorize it.";
}

'''

ANDROID_EVENT_DISPATCH = r'''    // Production Android decisions always come from the host UI, never a test hook.
    if (orca::plugins::is_ui_thread())
        return orca::plugins::request_permission(plugin_key, audit_message(category, plugin_name, event_name, shown));

    // Preserve upstream's nonblocking worker policy: deny this event now. Creating/deleting
    // has no reusable grant, so it gets an informational denial rather than an approval button.
    if (is_create_delete_category(category)) {
        orca::plugins::report_permission_denied(plugin_key, permission_denied_message(plugin_name, shown));
        return false;
    }

    orca::plugins::post_permission_request(
        plugin_key, audit_message(category, plugin_name, event_name, shown),
        [category, plugin_key, by_event, keys](bool approved) {
            if (approved)
                persist_grant(plugin_key, category, by_event, keys);
        });
    return false;
}

'''

ANDROID_DECLARATION_DISPATCH = r'''    std::string message;
    for (const MissingBucket& bucket : missing_buckets) {
        if (!message.empty())
            message += "\n\n";
        message += PluginAuditDetail::audit_message(bucket.category, descriptor.name, "", bucket.targets);
    }

    // The Android host marshals this load-time request to a real dialog, with a bounded wait.
    // No UI handler, cancellation, app shutdown, UI-thread blocking, or timeout means denial.
    const bool granted = orca::plugins::request_permission(plugin_key, message);

'''

ANDROID_TEST_SEAMS = r'''void PluginAuditManager::set_permission_prompt_for_testing(PermissionPrompt prompt)
{
    if (prompt)
        throw std::logic_error("Permission test prompts are unavailable in the Android host");
}

void PluginAuditManager::set_permission_message_prompt_for_testing(PermissionMessagePrompt prompt)
{
    if (prompt)
        throw std::logic_error("Permission test prompts are unavailable in the Android host");
}

'''


def generate(source: Path) -> tuple[str, dict]:
    original_bytes = source.read_bytes()
    header = source.with_suffix(".hpp")
    if digest(original_bytes) != SOURCE_SHA256:
        raise ValueError(f"unreviewed audit source: {source}; expected SHA256 {SOURCE_SHA256}")
    if digest(header.read_bytes()) != HEADER_SHA256:
        raise ValueError(f"unreviewed audit header: {header}; expected SHA256 {HEADER_SHA256}")
    original = original_bytes.decode("utf-8")
    edits: list[tuple[int, int, str, str]] = []

    def span(label: str, start: str, end: str, replacement: str) -> None:
        if original.count(start) != 1 or original.count(end) != 1:
            raise ValueError(f"nonunique or missing reviewed anchor: {label}")
        first = original.index(start)
        last = original.index(end, first)
        edits.append((first, last, replacement, label))

    def exact(label: str, old: str, new: str) -> None:
        if original.count(old) != 1:
            raise ValueError(f"nonunique or missing reviewed text: {label}")
        first = original.index(old)
        edits.append((first, first + len(old), new, label))

    for line in original.splitlines(keepends=True):
        if (line.startswith("#include <slic3r/GUI/") or line.startswith("#include <wx/")
                or line == '#include "slic3r/GUI/I18N.hpp"\n'):
            exact("GUI include: " + line.strip(), line, "")
    exact("Android runtime include", '#include "PluginAuditManager.hpp"\n',
          '#include "PluginAuditManager.hpp"\n#include "AndroidPluginRuntime.hpp"\n#include <stdexcept>\n')
    span("wx permission dialog presentation", "struct PermissionMessage {\n",
         "// Canonicalize a path for containment comparison.", "")
    span("wx permission dialog preferences", "// A complete sentence of its own, so a translator can place it independently",
         "} // namespace\n\nbool PluginAuditManager::request_network_permissions", "")
    span("permission change UI notification", "void post_permission_changed_notification(const std::string& plugin_key)\n",
         "void PluginAuditManager::report_violation(",
         "void post_permission_changed_notification(const std::string& plugin_key)\n{\n"
         "    orca::plugins::permissions_changed(plugin_key);\n}\n\n")
    span("permission message presentation", "wxString audit_message(",
         "// Records a grant in the plugin's sidecar", ANDROID_MESSAGES)
    exact("remove native testing prompt storage",
          "static PluginAuditManager::PermissionPrompt s_permission_prompt_for_testing;\n"
          "static PluginAuditManager::PermissionMessagePrompt s_permission_message_prompt_for_testing;\n", "")
    span("audited-event UI dispatch", "    if (s_permission_prompt_for_testing)\n",
         "// Decides an event that no allowed root or running operation covers:", ANDROID_EVENT_DISPATCH)
    span("declared-permission UI dispatch",
         "    const auto build_message = [](const std::string& plugin_name, const std::vector<MissingBucket>& buckets) {\n",
         "    if (!granted)\n        return false;\n\n    // The dialog can stay open", ANDROID_DECLARATION_DISPATCH)
    span("disable native testing prompt setters",
         "void PluginAuditManager::set_permission_prompt_for_testing(PermissionPrompt prompt)\n",
         "int PluginAuditManager::audit_hook(", ANDROID_TEST_SEAMS)

    edits.sort()
    cursor = 0
    parts: list[str] = []
    ledger = []
    retained = []
    output_offset = 0
    for first, last, replacement, label in edits:
        if first < cursor:
            raise ValueError(f"overlapping reviewed edits: {label}")
        unchanged = original[cursor:first]
        parts.append(unchanged)
        unchanged_bytes = unchanged.encode("utf-8")
        if unchanged_bytes:
            retained.append({"source_byte_offset": len(original[:cursor].encode("utf-8")),
                             "output_byte_offset": output_offset, "bytes": len(unchanged_bytes),
                             "sha256": digest(unchanged_bytes)})
        output_offset += len(unchanged_bytes)
        parts.append(replacement)
        ledger.append({"label": label, "source_byte_offset": len(original[:first].encode("utf-8")),
                       "removed_bytes": len(original[first:last].encode("utf-8")),
                       "removed_sha256": digest(original[first:last].encode("utf-8")),
                       "replacement_bytes": len(replacement.encode("utf-8")),
                       "replacement_sha256": digest(replacement.encode("utf-8"))})
        output_offset += len(replacement.encode("utf-8"))
        cursor = last
    tail = original[cursor:]
    parts.append(tail)
    retained.append({"source_byte_offset": len(original[:cursor].encode("utf-8")),
                     "output_byte_offset": output_offset, "bytes": len(tail.encode("utf-8")),
                     "sha256": digest(tail.encode("utf-8"))})
    output = "".join(parts)
    for forbidden in ("wxString", "wxTheApp", "wxIsMainThread", "GUI::", "s_permission_prompt_for_testing",
                      "s_permission_message_prompt_for_testing"):
        if forbidden in output:
            raise ValueError(f"unhandled desktop/test integration remains: {forbidden}")
    receipt = {"schema": 1, "upstream_revision": ORCA_REVISION,
               "source_sha256": SOURCE_SHA256, "header_sha256": HEADER_SHA256,
               "output_sha256": digest(output.encode("utf-8")),
               "source_bytes": len(original_bytes), "output_bytes": len(output.encode("utf-8")),
               "replacements": ledger, "retained_segments": retained,
               "validation": "deterministic source transformation only; no compiler or runtime claim"}
    return output, receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    try:
        output, receipt = generate(args.source)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(1, f"extract_plugin_audit: {exc}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="utf-8")
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
