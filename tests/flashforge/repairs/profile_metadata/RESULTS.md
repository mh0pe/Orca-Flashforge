# Profile integration repair results

## Accepted focused behavior

The accepted detailed run is `/tmp/orca-profile-repair-run-2`. It ran against
the public profile corpus at commit
`4b84d2ceaae6958d71c82ad85572c92e63fdf8d3`, with repaired production C++ helper
and page 22 JavaScript. Source hashes distinguish the repaired adapters from
that corpus revision.

| Measurement | Observed result |
| --- | --- |
| Native helper regression | 166 cases, 4,027 assertions passed |
| Declared profiles resolved | 800 machine, process and filament profiles |
| Inherited guide compatibility | 61 sparse instantiated filament profiles recovered |
| Full production page 22 DOM regression | 33 cases, 237 assertions passed |
| Native negative controls | All 7 rejected at their nominated assertions |
| JavaScript negative controls | Restored original default truncation and isolated variant substring matching rejected |
| Standalone CMake/CTest | Configured, built and passed on Linux with GCC 13.3.0 and CMake 3.31.10 |

The detailed native run used GCC 14.2.0, UBSan and checked standard-library
access. The DOM run used Node 24.22.3, JSDOM 26.1.0, the repository's bundled
jQuery 3.6.0, original HTML and CSS, and every original page script. Native
messages and interval scheduling were recorded without delivering external
side effects.

The helper's raw gcov data observes 93 of 95 distinct emitted source lines.
The unobserved lines are the `resolved` diagnostic label and invalid-enum
fallback. Exception and template-instantiation branches remain partially
unobserved. This is focused behavior evidence, not a claim of complete native,
GUI, profile-semantic or original-reference-source coverage. Raw gcov and V8
records are retained without exclusions or altered denominators.

## Default declarations that remain unresolved

Against the stated corpus, 81 exact default references are valid and 120 are
rejected by the strict identity/instantiation/compatibility policy:

| Declaration problem | References |
| --- | ---: |
| Model `default_materials` names a non-instantiated template | 45 |
| Machine `default_filament_profile` names a non-instantiated template | 32 |
| Machine `default_print_profile` is incompatible with that printer | 22 |
| Model `default_materials` is instantiated but incompatible with every printer of that model | 19 |
| Machine `default_print_profile` does not exist | 1 |
| Machine `default_print_profile` names a non-instantiated template | 1 |

The 19 instantiated but incompatible model defaults are FusRock and Polymaker
profiles on Guider 2s, Guider4 and Guider4 Pro. Their exact identities are in
`evidence/unresolved-defaults.json`. The native guide/install path now rejects
these references and logs the reason. It does not manufacture compatible print
settings or substitute arbitrary descendants.

The separate resource repair changes the Adventurer 3 0.6 nozzle's missing
process reference to an existing compatible process. That choice belongs to
the resource commit, and is not retrospectively credited to this pinned corpus
measurement. A second native run against clean resource commit
`972c35754f693e00f4277327499d9137d739f5c9` passed the same 166 cases and 4,027
assertions. It reports **82 valid and 119 unresolved default references**. Its
per-file corpus hashes and exact remaining declarations are recorded separately
in `evidence/resource-repair-corpus-results.json` and
`evidence/resource-repair-unresolved-defaults.json`. The uninstrumented CMake
binary was used for that run, leaving the accepted positive gcov profiles
unchanged.

## Review corrections and retained evidence

The pre-review run passed its then-existing oracles but accepted explicit
`inherits: ""`, which disagreed with the native loader. Independent source
review identified that gap and the existing page 22 prefix match between normal
and HF nozzle variants. Both were repaired and given targeted regressions and
isolated negative controls before the accepted run. The earlier result remains
in `evidence/retained-prereview-results.json` and the complete evidence archive.

The native test compiles the production helper directly. It does not link the
complete `GuideFrame` or `PresetBundle`; a full application build and runtime
acceptance remain separate gates. The DOM fixture executes actual page code in
JSDOM and does not run wxWebView. The original guide characterization suite and
all historical coverage reports remain unchanged.

Machine-readable evidence is in `evidence/results.json`, `native-results.json`,
`js-results.json`, the original/mutated rejection reports, raw production-header
and V8 coverage, CMake logs, and the consumed-profile/source hash manifests.

## Complete production object compilation

A separate isolated Linux checkout compiled the actual complete production
translation units with the full application's emitted CMake flags, GCC 13.3.0
and wxWidgets 3.2.4:

| Complete translation unit | Result | Elapsed |
| --- | --- | ---: |
| `WebGuideDialog.cpp` with the repaired profile adapter | Passed | 130 seconds |
| `PresetBundle.cpp` with strict default validation | Passed | 93 seconds |
| Integrated `FFTextCtrl.cpp` | Passed | 6 seconds |
| Actual `ModelApiDialog.cpp` caller after explicit wx includes | Passed | 65 seconds |

The first caller compile failed because `wxFileOutputStream`, `wxDir` and
`wxDIR_FILES` lacked direct declarations. The FFTextCtrl owner added only
`wx/wfstream.h` and `wx/dir.h` in commit
`b746b14283651b9d31bbbe13a659c90965ccab94`. Only that translation unit was
recompiled; the original failed run remains intact.

No parent source or build artifacts were changed. Generated headers were copied
to the owned output directory. Compiler dependency manifests recorded 318, 133,
2 and 268 project/generated dependencies respectively, with zero parent-source
leakage. Every accepted object and consumed project/generated file was checked
against its recorded digest after compilation. The only added compiler flags
were `-MMD` and `-MF` to record those dependencies. No OpenCV include workaround
or semantic flag was added.

This additional result establishes complete translation-unit compilation,
including the real FFTextCtrl caller. It does not establish a linked or running
application, native Windows/macOS behavior, or execution coverage for the
complete GUI. The raw commands, logs, dependency digests and source provenance
are in `evidence/production_tus`; its archive retains all objects and source
snapshots.
