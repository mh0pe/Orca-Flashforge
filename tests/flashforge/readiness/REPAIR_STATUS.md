# December 8 repair continuation

The repair work is published in [draft PR #1](https://github.com/mh0pe/Orca-Flashforge/pull/1),
on `fix/rebase-readiness-20261208` against `coverage/reference-corpus-20261207`.
The branch contains production repairs, new regression suites, resource-reference
and packaging repairs, and native CI. It has not been rebased onto the pinned
upstream target. The original-source completion gate remains false.

The verified code head is `001be49796345b46d343b160727670b708b9d768`, tree
`412791bbf7b8822d942bfbc317acbb665dfc1fd5`. The
[native regression matrix](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207199690)
passes on Ubuntu 24.04, macOS 15 and Windows 2022. Its actual PR merge checkout
has the identical tree. The
[complete Linux application build](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207190150)
passes configuration, all compilation and the final executable link, then
verifies the actual executable and its resolved dynamic dependencies. This evidence branch records
outcomes and receipts without changing production, fixture or workflow inputs
from that verified code head.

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
| Localization missing cells, nonprogressing long-word wrapping and XLSX carriage-return loss | [45 tests, 621/621 statements and 280/280 arcs with both XML backends on all three platforms](../repairs/source_obligations/evidence/native_ci_48207199690/component-summary.json), with four original-defect controls rejected in every run | Actual Linux, macOS and Windows execution of the final binary-tempfile writer, including ordinary ZIP headers. Six raw databases and 312 original-control source copies verified. Earlier source denominators remain separate. |
| FFTextCtrl composite layout, limits, selection capacity, rollback/caret, events and keyboard hints | [All 15 cases pass on all three platforms](../text_controls_portable/receipts/native-three-platform-20261208/README.md): GTK 227 assertions, Cocoa 303, MSW 228; seven parser tests pass on each | Real native controls with active assertions and GUI loop, keyboard/mouse event delivery, clipboard, caret, focus and raster captures. Compiler-specific coverage remains separate and is not complete branch coverage. |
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

The [product-decision catalog](PROFILE_DEFAULT_DECISIONS.md) reconciles all 119
native obligations and the 54-reference census subset. It identifies every
affected source, inherited declaration, exact field, requested preset and reason,
and lists all eight or ten concrete products for each ambiguous set. Its source
checks verify 45 affected/declaring files and 18 product payloads against the
existing receipts. No profile decision was applied while writing the catalog.

The earlier AD3 0.6 reference repair explicitly selects the sole existing
compatible Standard process, which uses 0.3 mm layers. This is a recorded
maintainer choice, not a claim that the absent 0.2 mm process was recovered.

## Full application integration

The repaired branch fixes standard libnoise discovery, CGAL index iteration and
the OpenCV build graph. OpenCV now requests `core` and `imgproc`, propagates its
include directories, and links the discovered component libraries instead of
assuming `opencv_world` exists. The first integrated Linux configuration
succeeded and emitted 626 compiler commands with the required OpenCV headers
and libraries. The later complete WebKit configuration below has 629 records.

The [complete translation-unit check](../repairs/profile_metadata/evidence/production_tus/summary.json)
compiled WebGuideDialog.cpp, PresetBundle.cpp, FFTextCtrl.cpp and ModelApiDialog.cpp
with the emitted full-application flags. ModelApiDialog required direct wxDir
and wxFileOutputStream includes. MeshBoolean.cpp also compiled after its CGAL
repair. LocalesUtils.cpp now directly includes `<sstream>` after libc++ exposed
its reliance on a transitive include.

The individual-object and configure checks preceded the completed Linux build
documented below, with complete logs and source identities retained. The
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
`set_values` calls remain in the C/C++ source census. The
[isolated complete-TU check](choice_overload/README.md) reproduces the original
ambiguity and compiles the repaired source with the actual application flags,
GCC 13.3 and wx 3.2.4. The real object, logs and incomplete first positive attempt
are retained. The completed full build below validates the resulting application link.
The workflow now collects every independent Ninja target's diagnostics before
reporting failure, to expose remaining blockers in the same run.

The [second complete build](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48189261903)
at `dd37056e22c07c765f5eb0b1c90d796ebde43a0d` compiled every source target and
reached the final executable link, step 598 of 598. That link failed because
the OSMesa development library was absent. The retained artifact has SHA-256
`65dfb3a87c7568dfb6b748a78cc41324fc2fa49b9231e0d96edf9db4469907ee`.
The Linux CMake branch now discovers the library during configuration and gives
an actionable error if it is missing; the workflow installs `libosmesa6-dev`.
An [actual full-application configure control](osmesa_dependency/README.md) failed with the intended message
before installation and succeeded after installing exactly `libosmesa6` and
`libosmesa6-dev` version `25.1.7-1ubuntu2~24.04.2`. It resolved the real
`/usr/lib/x86_64-linux-gnu/libOSMesa.so`. This was configuration evidence; the
completed executable link and dynamic-library check are recorded below.

The [next complete build](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48197433139)
at `57f82d2cae27986e619e1264a6e7e6731ea906ae` resolved OSMesa and again compiled
all source targets. Its final link exposed three direct WebKit calls in
WebView.cpp that were not linked explicitly outside Flatpak. The retained
[official artifact and focused reproduction](webkit_link/README.md) establish
the missing-DSO diagnostic. The Linux CMake helper now determines the exact
WebKit2 ABI from the selected wx SDK's explicit libraries or shared-library
dependencies, links that pkg-config module and its matching JavaScriptCore,
and rejects conflicting or undetermined evidence. An opaque SDK can supply an
explicit module without overriding contradictory SDK metadata.

The focused positive links and executes a pointer-resolution probe through an
actual static archive; the restored omission reproduces the application error.
Mismatch, conflicting metadata and unspecified opaque-SDK controls fail as
intended. The final helper also accepts the historical WebKit2/GTK3 module 3.0,
whose primary headers and package definition preserve these three APIs. Its
fresh actual 4.1 positive passes. No historical 3.0 SDK execution is claimed.
The [complete-source configure](webkit_link/full_application_configure/README.md)
passes with 629 compiler commands and a final application link rule containing
matching WebKit 4.1 and JavaScriptCore 4.1. This remains configuration evidence;
the completed build below establishes the executable link. The workflow now
retains the actual link rule and source state on every attempt, and available
compiled link inputs after a build failure.

### Completed Linux application build

The [complete application run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207190150)
passes at exact published source `001be49796345b46d343b160727670b708b9d768`.
The actual build reaches all 598 steps, including the final `Flash Studio`
executable link. Compilation and linking take 43 minutes 4 seconds. The
workflow's executable/dynamic-dependency check and evidence upload also pass.

The [retained build receipt](full_application_ci/README.md) binds the source,
workflow, package/toolchain inventory, compiler commands, final link rule,
complete build log, source-state checks and produced binary. The real x86-64
ELF executable is 602,475,424 bytes with SHA-256
`4746a74997f25d21ea476d56e5d244135d88fdd0bed6f065ac7f526b9f369eac`.
All 58 direct ELF dependencies resolve in the retained `ldd` report; no entry
is missing. The loader's resolved non-arrow line is handled explicitly by the
independent artifact audit. The link command includes OSMesa, WebKit 4.1 and
matching JavaScriptCore 4.1, with WebKit also recorded as a direct ELF dependency.

The official 23-member artifact ZIP is 151,060,279 bytes, SHA-256
`46c1adeb56766e573f62c68f5b08df491eca598a7fd585873ea4ba981719419c`.
Its official digest, member CRCs and streamed file hashes are verified. The
tracked source diff and patch are empty; only `application-build/` and
`application-results/` are untracked generated directories. This is the complete
Linux Debug build using shared system dependencies and precompiled headers.
It establishes compilation, executable linking and dependency resolution on
the CI runner. Application GUI launch, release packaging, slicing quality and
printer/backend operation remain outside this check. No Windows or macOS
complete application build is claimed by this Linux result.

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
The [completed follow-up run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48189270926)
at `dd37056e22c07c765f5eb0b1c90d796ebde43a0d` passed all 45 tests, 618 statements,
278 arcs and all four original-defect controls with both et_xmlfile and lxml 6.1.1
on Linux, macOS and Windows. The assertion-enabled SDK and its real callback
probe passed on both new native platforms. Linux passed every component; macOS
also passed OBJ and GLB. Windows compiled both converters but failed to link
Boost.Log: its selected static library conflicted with the fixtures' forced
DLL-interface definition. The package's verified archive and symbol namespaces
identify the mismatch; no Windows API-version override is required.

The macOS text fixture reached ten passing cases before its hint assertion
failed. Investigation found an unverified button-focus handoff and an entirely
black 360 by 240 capture of a control whose explicit background is white.
The actual PNG, raw coverage and failed fixture report remain retained.
The fixture now verifies focus on a native text guard and uses an explicitly
owned, visible Cocoa-window capture with stable geometry and unchanged native
pixels. The temporary original-button diagnostic is removed before Tab tests.
No screen-recording permission setting is changed.

Windows reached four passing text cases, then exposed a stale counter after
selected paste even though the value and caret were correct. Its native write
can emit an early selection-deletion notification. The production wrapper now
blocks intermediate child text events during WriteText/AppendText, reconciles
after the native call returns, and publishes one final composite event. Paste
uses that same boundary. Accepted edits retain native undo data; ordinary
keyboard and undo/redo events still use the normal text handler. The 15-case
GTK run passes final-event, accepted-history, rejected-write and caret checks.
Independent production and Cocoa fixture reviews found no blocking issue.

A separate packaging follow-up removes unnecessary forced ZIP64 from the XLSX
writer. Binary temporary worksheets preserve exact CR/LF text and restore
openpyxl's known-size ZIP selection and file permissions. Both local backend
runs pass all 45 tests at the new 621-statement/280-arc denominator, including
ZIP-header parity and cleanup. The previous forced-ZIP64 writer fails the new
header oracle on both backends. This is a measured container-format repair,
not a claim that Excel was executed or that an Excel warning was observed.

The [next native run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48193392761)
at `4b26d4c6d333a33a99ccc4cb230d63351a2da462` used merge checkout
`36c0994c42221f0fe4037988564dbfa98fe46f48` on all three platforms. OBJ, GLB,
profile metadata, the actual guide page and both localization backends passed
on Linux, macOS and Windows. All six localization runs passed 45 cases,
621/621 statements, 280/280 arcs and all four original-defect controls, with
zero exclusions. Windows successfully linked and executed both converters,
confirming the Boost interface correction on the platform that had failed.
The [source-bound native receipt](../repairs/source_obligations/evidence/native_ci_48193392761/component-summary.json)
records the binaries, source and test hashes, raw reports, backend identities,
official artifact digests and remaining workflow failures.

Linux also passed all text-control cases. The real Cocoa capture produced valid
native pixels and passed the wrapped-hint raster assertions. macOS then failed
the hint click because the asynchronous pointer move had not reached its target
before the click was posted. Windows passed the repaired programmatic paste,
history and counter checks, then failed its first simulated keyboard paste
without evidence that its window owned foreground input. Both raw failures are
retained. The fixture now pumps and verifies the actual pointer position before
clicking, observes the hint's real mouse-down while preserving its production
handler, activates the editor by a native click, and checks Windows foreground
ownership. The original values, caret, focus, event and raster checks remain.
The updated GTK fixture passes 15 cases and 219 assertions plus seven coverage
parser tests. At this checkpoint, complete macOS and Windows execution remained pending.

CI retains raw GNU/LLVM profiles, compiler identities, binaries, logs and failure
receipts. The next artifact upload also explicitly includes hidden Python
`.coverage` databases and original-control source copies; the preceding native
artifacts retained their exported JSON and hashes but omitted these files.
No failed platform is described as passing until the replacement run finishes.

The [following native run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48197440048)
at `57f82d2cae27986e619e1264a6e7e6731ea906ae` again passed all converter, profile,
guide and localization components on all three platforms. The
[retention receipt](../repairs/source_obligations/evidence/native_ci_48197440048/component-summary.json)
verifies all six retained Python coverage databases against their reports,
reproduces every per-file statement and arc result, and verifies all 312
original-control source copies against the recorded repaired and original blobs.
These databases add no credit to the frozen original-source assessment.

The same run proved native pointer movement on Cocoa, and the Windows fixture
proved that its foreground window and process matched the test. Complete GUI
execution still failed: Cocoa's combined paste call inserted an ordinary `v`,
while Windows recorded no paste event. The
[pinned Cocoa source review](../repairs/source_obligations/evidence/native_ci_48197440048/cocoa-modifier-source-review.json)
shows that wx posts modifiers separately, without explicitly attaching them to
the Cocoa character event. The
[Windows review](../repairs/source_obligations/evidence/native_ci_48197440048/msw-input-source-review.json)
shows that its legacy keyboard API has no return value and wx reports success
unconditionally. These facts identify insufficient fixture preconditions; they
do not establish the precise cause of both native failures.

The fixture now holds the actual native modifier, pumps events, verifies that
it is down, posts and checks the V key sequence, then verifies both keys are
released. Best-effort cleanup remains armed through the release checks. The
original paste value, counter, caret, callback and history assertions remain.

This investigation also exposed a production regression in the earlier native
write repair: GTK deferred one changed signal until after the wx event blocker
ended, producing a second public callback for one keyboard paste. The production
wrapper now also scopes native text-change suppression through the public API
available since wx 3.0. Native delivery restores while the existing wx blocker
remains active; final normalization runs after both guards end. An actual GTK
positive/restored-negative pair uses the identical final fixture and other
inputs. The repaired source emits one public and one parent event and passes
15 cases with 226 assertions plus seven parser tests. Restoring the prior
boundary preserves the correct value, counter and caret but produces two events
of each kind and fails exactly the new event-count assertion.

The [native run at the repaired production source](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48202003750)
uses source `24dd0a1046083e6b5639f2970fd0473dd51f2521` and merge checkout
`db94e52c1cc152bc21d51a827dfbc2d8d0c2ba0f`. All converter, profile, guide and
localization components pass on all three platforms. The
[component receipt](../repairs/source_obligations/evidence/native_ci_48202003750/component-summary.json)
again verifies all six Python coverage databases and all 312 original-control
source copies. Cocoa passes all 15 GUI cases, 302 assertions and seven coverage
parser tests, including held-modifier paste, one public/parent event, hint click,
Tab, newline, lifetime and four owned-window raster captures. Its LLVM
denominator is 209/215 lines, 41/41 functions, 102/108 regions and 40/52 branches;
it is separate from GNU coverage.

Windows verifies foreground ownership and actual held/released key state, but
stops at six cases and 91 assertions with no paste delivery. The
[pinned wx source chain](../repairs/source_obligations/evidence/native_ci_48202003750/msw-event-loop-source-review.json)
shows that the fixture had no active GUI event loop: its temporary Yield loop
did not activate itself, and MSW keyboard dispatch returned before consuming
the queued events. The fixture now scopes a real wxGUIEventLoop and activator
around window creation, all input checks and destruction, retaining the existing
assertions. Actual GTK execution of this fixture passes 15 cases, 227 assertions
and seven parser tests with the same production hashes and coverage counts.
The [new GTK proof and retained native failures](../text_controls_portable/README.md)
remain distinct from the completed follow-up below.

### Completed native validation at the published code head

The [final native run](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207199690)
completed successfully on all three operating systems at published source
`001be49796345b46d343b160727670b708b9d768`. Its actual merge checkout
`7be038c5c3e92194cfcca99b9cd6c0551ed5a83e` has the same exact tree,
`412791bbf7b8822d942bfbc317acbb665dfc1fd5`. The
[component receipt](../repairs/source_obligations/evidence/native_ci_48207199690/component-summary.json)
binds the source, fixtures, binaries, original ZIP digests and actual component
results. Every converter, profile, guide and localization component passes.
All six raw localization databases independently reproduce their reports, and
all 312 original-control source copies match the recorded identities.

The [three-platform GUI receipt](../text_controls_portable/receipts/native-three-platform-20261208/README.md)
verifies all 11 input hashes, the actual binaries, raw profiles, exports and
native screenshots. GTK passes 15 cases and 227 assertions; Cocoa passes 15 and
303; MSW passes 15 and 228. Each platform also passes seven parser tests.
Windows now records an active loop and actual bounded keyboard paste yielding
`aWXYb`, counter `5/5`, caret 4, and exactly one public and parent notification.
Real typing, Unicode/newline selection, hint wrapping/click, Tab traversal,
rollback/history and owner cleanup pass on all three backends.

GNU coverage remains 184/187 lines and 41/41 functions on GTK and MSW, with
154/292 and 162/308 raw branch outcomes respectively. Cocoa LLVM retains
209/215 lines, 41/41 functions, 102/108 regions and 40/52 branches. These are
separate compiler denominators. The focused native regression is complete;
this does not imply complete original-source coverage or an application launch.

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

The [original source-obligation register](../KNOWN_UNREACHABLE.md) also establishes
three required original paths that cannot execute under the unchanged valid-input
assumptions. Their production repairs are new source identities. A successful
repair run cannot retroactively satisfy those immutable original-source paths.

The repaired-source native matrix and complete Linux application build are now
verified. Their results do not change the original-source completion policy.

1. Decide the acceptance policy for the three documented unreachable original
   obligations. Literal 100% execution is unattainable under the unchanged-source
   and defined-execution assumptions. This report does not change the policy.
2. Establish the missing original-source body/instantiation inventory and execute
   the uncovered original paths on the required platforms, retaining exact source
   identities and raw branch outcomes.
3. Resolve the remaining default-profile product choices with explicit settings
   and material intent, rather than inferring them from similar names.
4. After the original-source acceptance policy and its remaining evidence
   requirements are explicitly resolved, integrate the custom source,
   resources and 5,869 deletion obligations against the pinned upstream target,
   resolve conflicts, and validate the resulting application.

The repair continuation is reviewable independently of those remaining gates.
