# Android core port to Orca 40c051

This port starts from OrcaStudio Android commit
`4a0dfa370cc2fd2275e377be3f37c260a0450048` and targets Orca commit
`40c05129f566f3aef354ef4f9a6b3761fc678365`. Review receipts in
`android/tests/receipts/core-40c051/` distinguish source checks from build and runtime results.

## Core patch compatibility

The original five-patch series was checked against exact files read from the selected Orca Git
revision in an isolated directory. Patches 2 through 5 applied. Patch 1 failed because upstream
added per-region `top_color_penetration_layers` / `bottom_color_penetration_layers` and replaced
the former projection loops with parallel tiled projection and a deterministic gather.

The port retains those upstream projection stages. The existing mobile
`mmu_top_paint_layers` / `mmu_bottom_paint_layers` keys remain compatible with saved projects:

| Mobile value | Effective depth | Inset behavior |
| --- | --- | --- |
| `0` | Inherit upstream per-region paint penetration, which falls back to shell count at zero | Unchanged upstream taper |
| Positive integer | Explicit mobile layer count | Taper over the physical shell depth, at least one layer, then retain that inset |
| `-1` | The object's layer count | Same bounded taper as a positive mobile override |

The mobile preview now follows positive process/object color-penetration settings before shell
counts. An explicit object value of zero resets that setting to shell behavior. The zero-value
chip says **Inherit paint depth**. The preview remains an estimate, not a claim of identical
sliced geometry.

All five revised patches pass `git apply --check` and apply sequentially to the exact baseline.
This is a source compatibility result. Two Kotlin behavior regressions were added; their
execution and sliced-output comparisons require the Android validation run.

## Dependency recipe migration

The current OCCT recipe builds 8.0.1 with `USE_FREETYPE=OFF` and its visualization module off.
Orca removed the Freetype dependency recipe and its core Freetype/fontconfig links. Android now
removes the discontinued recipe/target, the core Freetype lookup, and the former empty fontconfig
compatibility target.

The deleted `deps_src/expat` subdirectory is removed from the Android core list. The core instead
requires installed EXPAT 2.10.0 or later, matching the pinned dependency recipe. All 20 included
dependency recipe paths and all 18 listed vendored core directories exist at the selected
revision. Upstream recipe download hashes and URLs are unchanged. These path checks do not
substitute for dependency configuration, cross compilation, or linking.

## Audit policy port

`extract_plugin_audit.py` reads the selected upstream implementation at build time. It rejects
any source or header that does not match the reviewed SHA256 values. The generated file replaces
desktop UI presentation/dispatch and excludes native test-prompt overrides from production
decisions. It retains 84,908 original bytes, with a byte-range/hash ledger for each retained
segment. The old Android no-hook implementation is removed from both the build and the source
overlay.

The retained policy includes the CPython hook installation, event classification, target
extraction, path normalization and containment, unconditional denied paths, allowed-root checks,
host permission matching, install-state validation/persistence, scoped context, operation-root
frames, and denial reporting. This is Orca's in-process Python audit policy. It does not turn
native extensions into isolated processes or claim a separate operating-system sandbox.

The Android runtime provides five explicit integration functions:

```cpp
bool request_permission(const std::string& plugin_key, const std::string& message);
bool is_ui_thread();
void post_permission_request(const std::string& plugin_key, const std::string& message,
                             std::function<void(bool)> result);
void report_permission_denied(const std::string& plugin_key, const std::string& message);
void permissions_changed(const std::string& plugin_key);
```

Declared load-time permissions use the real host dialog with a bounded wait. Missing handlers,
shutdown, cancellation, UI-thread blocking, and timeout deny the request. A worker's unexpected
audited event is denied immediately. For permissions that can be saved, the asynchronous dialog
may persist a grant for a later attempt. Worker-thread creation/deletion outside allowed roots
only receives an informational denial because those operations have no reusable grant in the
upstream policy.

Android cannot reproduce wx's synchronous modal dialog on its UI thread. Such an inline request
therefore fails closed when the host cannot obtain a synchronous decision. Normal plugin loads
and capability calls belong on workers. The source port does not claim identical desktop modal
UX or tested Android lifecycle behavior.

Four local Python checks passed: retained bytes match, the hook/core decision code remains,
unreviewed source is rejected, and an unreviewed public header is rejected. Those checks do not
execute an audit hook or a real Android dialog. Compilation and device/emulator validation remain
separate gates.

## Preset host compatibility

The selected upstream `PluginHostPresets.cpp` adds desktop editing transactions that depend on
Tab/Plater selection, field validation, unsaved-change dialogs, filament-slot side effects, and
project/UI refresh. Removing GUI headers alone cannot preserve those semantics.

`extract_plugin_presets.py` pins that source and retains the exact read bindings for Preset,
PresetCollection and PresetBundle, including metadata, serialized values, selection reads,
filament mappings and full-config reads. The existing result/transaction/editor type names remain
available for API inspection. The added desktop mutation methods raise a clear error before
changing any configuration or selection. Desktop local-bundle directory enumeration/reload also
raises explicitly because the Android host does not provide that directory contract.

`orca.host.preset.supports_mutation` and
`orca.host.preset.bundles.supports_local_directory` are false. These values are capability limits,
not successful no-op responses. Full preset-edit parity needs an Android transaction host that
preserves validation, confirmation, state invalidation and UI refresh. The standard Flashforge
printer-agent and Pages workflows do not require this desktop mutation API.

Three local extraction checks passed: the read-binding tail remains byte-identical, unsupported
mutations are explicit, and an unknown source hash is rejected. No Android binary build or live
printing result is implied by this document.
