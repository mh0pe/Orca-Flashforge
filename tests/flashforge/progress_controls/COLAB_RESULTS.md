# Progress controls: verified Colab Linux profile

The completed Progress002 `linux_gtk` execution passed **12 scenarios,
194 assertions and 30 exact semantic controls** through the official Colab CLI.
Independent review verified the complete **773-payload export**, all **456 report
bindings**, unchanged original production sources, positive raw GCC counters and
each selected control's expected assertion and exact scenario prefix.

The unchanged result was first admitted by the **23-report aggregate**, SHA-256
`fa5ae4336794a9b27989fce01f8b0ef599ff675a151d9f60edda793298edef9b`.
The historical V9 checkpoint remains a **21-report** acceptance snapshot and
does not include Progress002 in its accepted aggregate.

The validated scope is `selected_execution_profile_only`. All twelve positive
scenarios ran, but only thirty of the original thirty-one controls were selected.
`full_fixture_complete` and `all_original_controls_executed` are **false**.
This component does not establish complete custom-code coverage or qualify the
rebase.

## Original source and native profile

Production remains pinned to `c45cc8216c184574c36873314ae7caea67c7a1ad`.

| File | SHA-256 |
| --- | --- |
| `src/slic3r/GUI/Widgets/ProgressBar.cpp` | `aa9af64c5b76092a70c5229368de377e61b2fd6a5f819709e5ef863124751d29` |
| `src/slic3r/GUI/Widgets/ProgressBar.hpp` | `1a7310eed947c9cd6e95e73b7ec9ff101363a2aaf754a8bc2654966f2785c711` |

The complete original translation unit compiled at its original path with
GCC/gcov 13.3.0, genuine wxWidgets 3.2.4 headers and libraries, and a real Xvfb
display at 1280 by 1024 pixels and depth 24. The fixture used Sans 12.
Original production and fixture objects carried atomic GCC coverage counters;
the font collaborator did not. No target source slicing or dead-section removal
was used.

The fixture reaches the original protected renderer through a legitimate
derived wrapper and passes a real `wxMemoryDC`. It also observes genuine native
paint dispatch. Its only supplied static collaborator storage is
`Label::Head_12`, initialized as a real wxFont. This does not measure Label's
implementation or the other six captured original dependencies. All eight
original compiler dependencies and eleven executed fixture/helper inputs match
their recorded source identities.

## Executed behavior and constructor correction

The twelve scenarios exercise native identity, parent and child geometry,
height floors, range and font setup; appearance setters and the existing custom
disable policy; negative progress and reset; spacing, minimum size and height
boundaries; zero, partial, full and over-range rendering; native versus custom
enable state; vertical margins; rounded minimum fill; exact percentage text and
right-gutter geometry; disabled numeric text; real paint dispatch; and
parent-owned destruction.

There are 17 explicit original memory-render calls and four literal text
references. Their 21 positive PNG artifacts, all 200 by 40 pixels, remain
retained. The production counters record 21 render calls, including four real
native paint dispatches across the two controls. Observing a source span for a
constructor or destructor does not prove every ABI variant executed.

The constructor-state diagnostics now record final radii
`16.666666666666668` for the 40-pixel control and `5.8333333333333339` for the
14-pixel control. These agree with the source-reviewed wx `CreateBase` call to
virtual `SetMinSize(size)` and the original `ProgressBar::SetMinSize` division
by 2.4. The interim constructor assignment is overwritten by that native
callback. Progress001 failed the earlier radius expectation and did not log its
actual radius; its complete failed archive and the previous v2 preparation are
preserved without rewriting or retrospective credit.

## Exact controls and pending obligation

The thirty selected controls comprise **27 injected faults and three policy
changes**. The policy changes alter the foreground-named setter's existing
background behavior, retain custom disabled state for negative progress, or
change numeric-gutter spacing. Rejecting them characterizes the original
contract; it does not establish that an alternative policy is defective.

Every selected control modifies an exact anchor within the complete original
translation unit, compiles and links a separate uninstrumented executable, and
reaches its preselected assertion after the exact expected CASE prefix. All
mutated source bytes regenerate exactly from the retained original and declared
edit. Compiler failures, framework failures, crashes and unrelated assertions
do not count as semantic rejections. The captured execution helper enforces
exit code one; there are no separate per-control exit sidecars.

`minimum_size_changes_current_geometry_instead_of_constraint` remains
**UNEXECUTED**. This retained definition replaces the minimum-size constraint
setter with `SetSize`. The genuine GTK construction callback reaches it before
the native widget exists, violating GTK's `DoSetSize` precondition. A framework
failure would not prove its later declared geometry assertion, so this profile
grants it no control credit. Its original definition, intended assertion and
source/branch obligations remain intact. The full control mode remains
unvalidated.

No negative control is coverage-instrumented. No mutant note, counter or raw
profile file exists in the export, and all six positive `.gcno`, `.gcda` and
`.gcov.json.gz` identities remain unchanged after the controls.

## Whole-file emission and changed contribution

| Original file | Covered / emitted lines | Covered / raw branches | Executed / emitted functions |
| --- | ---: | ---: | ---: |
| `ProgressBar.cpp` | 125 / 125 | 89 / 142 | 19 / 21 |
| `ProgressBar.hpp` | 5 / 5 | 0 / 0 | 1 / 1 |
| Whole emitted component | **130 / 130** | **89 / 142** | **20 / 22** |

Intersecting raw records with the exact custom changed ranges gives
**35 / 35 changed emitted lines, 32 / 56 changed raw branches and 3 / 3 emitted
changed functions** in the `.cpp` file. These are the fork-specific contribution
measurements. The larger whole-file numbers include unchanged behavior and
must not substitute for those changed-range totals.

The header's `SetHeight` body executed, but it is outside the changed field and
declaration lines 29 and 54. Those changed header lines have no intersecting
emitted line, branch or function records. A zero denominator does not establish
100% changed-header coverage. The deletion-only hunk remains an integration
obligation.

All **53 uncovered whole-component raw branch outcomes**, including **24 within
changed hunks**, are throw edges and remain counted. No source or branch
exclusion was applied. Independent decoding checked all 121 file records,
2,551 line records, 923 function records and 2,024 branch records across the two
raw GCC documents. Every count is a nonnegative integer. None was clamped,
rewritten or omitted.

## Remaining body, platform and input obligations

The inventory retains **19 handwritten bodies and two macro-generated event
table methods**. Seventeen handwritten bodies have exact-symbol execution
observations and two have constructor/destructor source-span candidates.
`ProgressBar::GetEventHashTable()` executed 35 times, while
`ProgressBar::GetEventTable()` remains at zero. The emitted deleting-destructor
ABI entry `_ZN11ProgressBarD0Ev` also remains unexecuted. Both zero-hit functions
remain in the function denominator.

The Windows memory/GCDC renderer branch is inactive in this Linux profile.
Null-parent construction, nonpositive ranges and signed-overflow spacing inputs
remain unforced and uncredited. The original default-constructor declaration
has no definition in the translation unit. These obligations, the pending
control and the deletion-only hunk remain explicit; `complete_source_inventory`
is false.

This result does not establish Windows/macOS, full-application, physical input,
accessibility or complete runtime-environment coverage. It adds no TurboLean
theorem or native/model comparison claim.

## Evidence and byte-preserving relocation

The complete export is **6,785,663 bytes**, SHA-256
`5a5315cf95056f9960e2b358d5195d57a136a1bbf887d36e1e59e52f0b08079c`. Its unchanged positive report is SHA-256
`b2a5f739907be46f18cc56fcba33864e4576382a75c2529bad08b29467965bad`.
The independent execution review is SHA-256 `385278a81b606d25b5918405140bba5bc71d76c3d042dbba09dce8bafdc87ef0` and records no
unresolved evidence-integrity finding.

The final local closure is `build/progress-controls-colab-final/`. Its
**457 files**, totaling **19,849,063 bytes**,
comprise 438 unchanged result-folder payloads and nineteen original repository
source or fixture inputs under `export-context/`. All report, binary, source,
log, image and raw-profile bytes match the reviewed ZIP. The complete original
export remains retained separately.

The result retains 350 explicit external compiler, SDK, library, OS, display and
font dependency descriptors. Their identities were observed on the runtime;
their bytes are not represented as a retained complete environment.

Standalone strict `validate_run` accepts the relocated component with twelve
cases, 194 assertions, thirty exact rejections, two raw GCC documents and zero
changed or unresolved fixture bindings. The validator was
`9c2a7566e967d3dcecde9abf5822bee9217d810737f314b17da10c7ee46704b4`. Relocation performs no native execution or full aggregate
assessment. The original hash-bound README and all eleven executed input files
remain unchanged; this separate document records the result without changing
their identities.
