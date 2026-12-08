# December 8 repair continuation

The repair work is published in [draft PR #1](https://github.com/mh0pe/Orca-Flashforge/pull/1),
on `fix/rebase-readiness-20261208` against `coverage/reference-corpus-20261207`.
The branch contains production repairs, new regression suites, resource-reference
and packaging repairs, and native CI. It has not been rebased onto the pinned
upstream target. The original-source completion gate remains false.

## Source identities and the completion gate

| Role | Identity |
| --- | --- |
| Frozen original production | `c45cc8216c184574c36873314ae7caea67c7a1ad` |
| Original evidence branch | `4b84d2ceaae6958d71c82ad85572c92e63fdf8d3` |
| Coherent upstream content reference | `70931e5321fa66966a5bfb251efca0e82307d427` |
| Pinned upstream target | `cb660ecfa5cd3913dcda7a73f892801bf3359d31` |
| Frozen assessment SHA-256 | `933ef160aab7e089506ade8b9a1bb03d9ee844697fa8e75a7cffcec7458976a8` |

The [baseline](../baseline.json) requires 100% changed-line and changed-branch
coverage on Linux, Windows and macOS. The original native measurements remain
6,354/7,022 changed emitted lines, 5,711/10,071 raw branch outcomes and 797/887
emitted functions. There are 77 measured native candidate files out of 264,
186 nonempty candidates without measurements, and one empty translation unit.
The complete compiler-instantiated body denominator is not established.

New runs identify the repaired source by hash. They cannot contribute execution
to the old source identity. No baseline, scope, assessor, accepted report, or
gate threshold was changed to count a repair as original-code coverage.

## Implemented repairs and executed regressions

| Area | Result and evidence | Boundary |
| --- | --- | --- |
| OBJ vertex and UV bounds, relative texture indices, material colors | [1,667 cases and 5,918 assertions](../apk_bridge/validation-summary.json); ASan/UBSan; three original-defect controls rejected | Complete converter/parser translation units, selected contracts |
| GLB sampler defaults, wrap values, triangle strips, texture cache identity and failed-load cleanup | [62 cases and 327 assertions](../repairs/source_obligations/evidence/native-results.json); six original-defect controls rejected | Actual GLB production units; incomplete branch coverage |
| Localization missing cells, nonprogressing long-word wrapping and XLSX carriage-return loss | [45 tests, 618/618 statements and 278/278 arcs with both XML backends](../repairs/source_obligations/README.md), with four original-defect controls rejected | New 13-file repaired-source denominator; the retained 12-file 587/272 measurements remain separate. Native execution of the new exporter source is pending. |
| FFTextCtrl composite layout, limits, selection capacity, rollback/caret, events and keyboard hints | [14 cases and 183 assertions](../text_controls_portable/receipts/gtk-20261208/RESULT.json); three original-defect controls rejected | Real wxGTK with active assertions, event delivery and raster captures; 164/167 lines and 38/38 functions, incomplete raw branches |
| Native profile inheritance and default lookup | [166 cases and 4,027 assertions](../repairs/profile_metadata/evidence/native-results.json); seven native controls rejected | Actual helper compiled with a complete 800-config corpus; native caller translation units also compiled |
| Actual guide-page model and nozzle filtering | [33 cases and 237 assertions](../repairs/profile_metadata/evidence/js-results.json); two original-defect controls rejected | Actual HTML, jQuery, styles and scripts in JSDOM; not native browser layout evidence |
| Profile checker | [24 regression tests and whole-bundle validation](profile-validation-results.json) | Native metadata semantics including exact string instantiation flags; does not establish slicing or print quality |
| Profile references and packaging | [16 original/repaired reference witnesses](../profile_contracts/profile-validation-summary.json), [eight packaging groups](../profile_contracts/packaging-validation-summary.json) and 25 adversarial audit tests | All 888 bundled paths read; executable packaging fragments on Linux; macOS and Windows packaging selectors are not native release binaries |
| Remaining default-pointer census | [12 tests](../profile_contracts/default_pointers/verification.json) and [1,696 candidate comparisons](../profile_contracts/default_pointers/summary.json) | No compatible, unambiguous replacement preserves all inherited configured JSON settings |

The text-control coverage exporter now handles GNU and LLVM formats, preserves
backend-specific denominators and normalizes Windows source paths. Seven parser
contracts and a repeated GNU/Linux native run passed. A missing export fails
separately from a native fixture failure. Compiler-native coverage on other
platforms requires successful native execution and is not inferred from Linux.

Failed setup attempts, original-defect controls and mutant profiles remain
retained separately from accepted positive evidence.

## APK reversing evidence used

The [public-input correspondence](../profile_contracts/README.md#apk-reversing-reuse)
connects 702 current JSON payloads, including 678 custom-scope paths, to recovered
public source blobs. There are 578 complete matching ordered inheritance chains.
The narrower remaining-default census records 677 matching relevant payloads
and 560 complete matching chains. These are different scoped comparisons.

Only exact public origin commit/path/hash correspondence was reused. A matching
leaf alone does not establish an inherited configuration. No mobile-specific
normalization, target-derived profile override, or private native behavior was
treated as a desktop oracle. No printer or backend transaction was performed.

## Profile defaults still requiring a product decision

The repaired native loader accepts an exact, instantiated, compatible preset
and diagnoses unusable defaults. It does not choose an arbitrary descendant.
The complete post-repair corpus has 82 valid and 119 unresolved default references:
45 model template references, 32 machine filament template references, 22
incompatible process defaults, 19 incompatible model material defaults, and one
process template reference. These native findings overlap the structural audit
and must not be added to its 75 remaining findings.

The [exhaustive follow-up](../profile_contracts/default_pointers/README.md) checks
the 22 process and 32 machine filament defaults against all 140 instantiated
processes and 532 instantiated filaments. All 22 processes and 25 filament
defaults have no equal-settings compatible candidate. The other seven filament
defaults each match eight or ten distinct products. Shared inherited filament
IDs do not disambiguate them. All 1,638 unequal comparisons retain a concrete
different declared print option. Resource settings and compatibility lists were
preserved during this census.

The earlier AD3 0.6 reference repair explicitly selects the sole existing
compatible Standard process, which uses 0.3 mm layers. This is a recorded
maintainer choice, not a claim that the absent 0.2 mm process was recovered.

## Full application integration

The repaired branch fixes standard libnoise discovery, CGAL index iteration and
the OpenCV build graph. OpenCV now requests `core` and `imgproc`, propagates its
include directories, and links the discovered component libraries instead of
assuming `opencv_world` exists. The integrated Linux configuration succeeds
and emits 626 compiler commands with the required OpenCV headers and libraries.

The [complete translation-unit check](../repairs/profile_metadata/evidence/production_tus/summary.json)
compiled WebGuideDialog.cpp, PresetBundle.cpp, FFTextCtrl.cpp and ModelApiDialog.cpp
with the emitted full-application flags. ModelApiDialog required direct wxDir
and wxFileOutputStream includes. MeshBoolean.cpp also compiled after its CGAL
repair. LocalesUtils.cpp now directly includes `<sstream>` after libc++ exposed
its reliance on a transitive include.

These individual objects and a successful configure do not establish a linked
or launched application. The full Linux build is being continued with its
complete logs and source identities retained. The manual
[complete application CI workflow](https://github.com/mh0pe/Orca-Flashforge/blob/fix/rebase-readiness-20261208/.github/workflows/flashforge-system-build.yml)
reproduces the dependency graph and checks actual linking and dynamic-library
resolution. Its Debug build uses `-O0 -g1` and the default precompiled-header
setting; it is a build check, not an application execution or release package.

The [first complete application CI run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48184827779)
at `be5cea75fb79ba19c0b03c9465b8440f71b929e3` completed configuration and reached
428 of 598 build steps before an ambiguous `Choice::set_values` initializer in
PhysicalPrinterDialog.cpp stopped compilation. Its complete artifact is retained
with SHA-256 `4da51a3ea1235bf40c28479abc97a26439b9b961892534e62d13909156d9e090`.
The call now explicitly selects `std::vector<std::string>`, preserving that
overload's optional blank entry and string conversion. No other bare-braced
`set_values` calls remain in the C/C++ source census. The complete rebuild is
required to validate the resulting application.
The workflow now collects every independent Ninja target's diagnostics before
reporting failure, to expose remaining blockers in the same run.

## Native CI and retained failures

The [first three-platform run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48177788669)
ran at `17bc6de1c7eb621c27383e53bf43d31682b6f1e7` and failed. Its artifacts and job
logs are retained. Linux passed the native OBJ, GLB, text-control and profile
contracts. All three runners exposed the localization fixture's XML backend
dependency. macOS also exposed a missing `<sstream>` include, an incompatible
Eigen major version, and the fixture's need for an assertion-enabled wx SDK.
Windows stopped its native dependency installation on the unavailable MINGW64
wx package, while the independent metadata and JavaScript checks still ran.

The workflow uses UCRT64, Eigen 3, and a private assertion-enabled wx SDK on
macOS and Windows. Native regressions run once per PR update or manual dispatch.
The next [PR run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48181794495)
passed every Linux component. macOS and Windows then exposed an independently
enabled HTML help module in the minimal SDK; Windows also exposed worksheet
text-mode CRLF expansion. The helper now disables `WXHTML_HELP`, and the derived
XLSX fixture restores intended multiline cell values before byte serialization.
The [next completed native run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48184836772)
at `be5cea75fb79ba19c0b03c9465b8440f71b929e3` passed every Linux component and
the 40-case localization suite on all three platforms, retaining all 587 measured
statements, 272 arcs and both original-defect controls. macOS and Windows then
failed to link the SDK's unused wxQA library, because its XML dependency was
disabled. The helper now disables `wxUSE_DEBUGREPORT`, retaining debug level 1
and the real assertion callback probe. Both actual QA failures are retained.

Investigation separately demonstrated production carriage-return loss in both
XLSX exporters under et_xmlfile. Their shared binary worksheet writer preserves
the serialized cell and formula text while retaining openpyxl's styles, drawings,
relationships and package members. The new 45-case measurements cover 618
statements and 278 arcs, including cleanup after an actual serialization error.
Both original exporter controls must reproduce their defect with et_xmlfile.
Independent review repeated both backends and 124 additional text values.
The next native run explicitly exercises both et_xmlfile and pinned lxml 6.1.1 on
each platform. These new source and SDK corrections require that native run.

CI retains
raw GNU/LLVM profiles, compiler identities, binaries, logs and failure receipts.
No failed platform is described as passing until the replacement run finishes.

## Inventory and merge preflight

The [original-source inventory](original-source-inventory.json) verifies all 264
candidate hashes and records 9,965 explicit syntax bodies, of which 2,696
intersect the changed scope. It identifies 42 clean files without explicit
bodies. Sixty-seven files retain parse errors and three require an Objective-C++
compiler. Macro-generated and instantiated bodies remain unresolved. Eight
inventory tests pass; this analysis adds zero execution coverage.

A read-only three-way merge preflight between the pinned content reference,
original fork and upstream target reports 5,334 unmerged paths, including 5,202
resource paths and 100 source paths. A second invocation suppressed directory
rename heuristics but still produced rename conflict classes. Neither invocation
moved a branch or performed a rebase. The cumulative snapshot imports require a
deliberate integration plan; replaying their commits is not a resolved migration.

The [immutable-tree decision map](tree_migration/README.md) now accounts for every
one of the 7,382 original obligations using exact Git mode, kind and object ID.
Fourteen partition, provenance and namespace tests pass. It records 970 entries
whose target path is unchanged from the content reference, one already identical
entry, 1,098 leaves absent in both fork and target, 503 new-path collisions,
252 divergent modifications, 61 fork modifications removed upstream, and 4,497
fork deletions whose upstream entry changed. Of the last group, 4,493 are printer
profiles. All 5,869 deletion obligations and 1,513 surviving custom paths remain
explicit. Twenty-two of the 970 same-path-separable entries still appear in the
rename-aware preflight, and 33 casefold peer observations require namespace
review. The map selects zero resolutions and adds zero execution coverage.

## Remaining completion conditions

1. Finish and verify the repaired-source native CI and complete application build.
2. Establish the missing original-source body/instantiation inventory and execute
   the uncovered original paths on the required platforms, retaining exact source
   identities and raw branch outcomes.
3. Resolve the remaining default-profile product choices with explicit settings
   and material intent, rather than inferring them from similar names.
4. Once the unchanged original-source gate is met, integrate the custom source,
   resources and 5,869 deletion obligations against the pinned upstream target,
   resolve conflicts, and validate the resulting application.

The repair continuation is reviewable independently of those remaining gates.
