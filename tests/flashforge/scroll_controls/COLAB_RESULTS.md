# Scroll controls: independently reviewed Colab run 003

## Status and scope

The recorded `linux-native-timer` profile passed all **10 cases, 406 assertions and 32 exact injected-fault controls** on a task-owned Google Colab CPU runtime through the official CLI. The complete export was saved. An independent evidence review verified the original sources, complete archive, native logs, every control, raw profiles, timer observations and pixel comparisons. A separate, unchanged strict assessor then accepted the relocated evidence in one standalone `validate_run` invocation.

Scroll003 was first admitted by the actual 24-report assessment, SHA-256 `6b7bd5cf6869e2262cc658f181d057a83328048407cebebef593510972f3eea5`. Its independent evidence review and relocation preceded that admission. The historical V9 checkpoint remains at 21 reports, and Progress002/FFUtils002 retain their separate first-adoption 23-report assessment. The selected Linux profile is complete; full source-state coverage, full component coverage and the user's complete custom-code coverage goal remain incomplete. No production source or captured fixture input was changed during review or relocation.

The reviewed production revision is `c45cc8216c184574c36873314ae7caea67c7a1ad`. The thirteen fixture/helper inputs match prepared commit `b2977292048cbe0f1d792cd6305343c95085edb7`. Both complete original translation units, `FFScrollButton.cpp` and `FFButton.cpp`, were compiled with the genuine wxGTK/Cairo dependencies. The additional widget is a native font-reference window used by the test oracle; it does not replace an original production body and earns no production coverage credit. The original bitmap boundary remains in the fixture; the positive run recorded no icon calls and did not construct `FFPushButton`.

The exact native report is [results.json](../../../build/scroll-controls-colab-final/results.json), SHA-256 `d7d5fd5f1e7680d06b78684003ccfa045c67de5eddde5f4f0a7835a63037b172`. The companion [independent review](colab-review.json) binds the detailed inspections, relocation and strict validation receipts. The captured [source obligations](source-obligations.json) remain unchanged.

## Native behavior and meaningful assertions

The fixture calls the public `SetLabel("")` immediately after construction and before pumping events. This establishes `m_should_scroll` through the original `CheckIfScrollNeeded()`. The original constructor does not initialize that flag, so the state before this public call is explicitly **UNEXECUTED** and receives no credit. Its source and branch obligations remain in the retained denominator.

The timer observer receives actual `wxTimerEvent` deliveries from the original timer. It checks the timer identity, owner, identifier, 25 ms interval and periodic mode. When the requested number of events has arrived, the observer stops that same native timer and calls `Skip()` so the original `OnTimer` handler still processes the event. The production handler does not use the timer's running state or the event object. Each frozen capture checks that the timer remains stopped and that the delivery count is unchanged before and after capture. Paint observations are separate from timer observations, so the fixture does not assume one rendered frame per event.

The run observed **119 native timer deliveries**. The original `OnTimer` raw execution count is also 119. The destruction scenario restarted the original periodic timer, destroyed the host, observed all native weak references clear and confirmed the delivery count stayed at 119 after the wait. The timer and paint handlers were not called directly, and no synthetic timer or paint event was used.

| Case | Assertions | Behavior checked |
| --- | ---: | --- |
| Constructor and public initialization | 18 | Parent, identifiers, native timer configuration and initialized empty label |
| Exact text width fits | 57 | Genuine measured font width, equality at the fit boundary and paused timer behavior |
| Resize starts scrolling | 40 | Native resize, two-pixel movement and the repeated text copy |
| Strict wrap boundary | 56 | Penultimate phase, equality phase, next-tick reset and following movement |
| Wider resize pauses | 25 | Offset reset and centered original text after a genuine resize |
| Short label replaces wide text | 32 | Public label replacement, original text storage and scroll reset |
| Empty label clears | 26 | Blank native rendering and continued paused state |
| Hover, press and disabled priorities | 105 | Both disabled-priority states and original inherited color/enable behavior |
| Wide replacement preserves offset | 43 | Public replacement that still needs scrolling keeps the existing phase |
| Destruction retires timer | 4 | Native widget lifetime and no timer delivery after destruction |
| **Total** | **406** | |

Mouse-state transitions use constructed `wxMouseEvent` objects dispatched through the real bound handlers and parent propagation. They are not physical pointer input. The tested mouse behavior and the genuine timer/paint delivery are therefore stated separately.

### Native pixels and the corrected font oracle

The run retained 31 positive PNGs: 28 target captures and three separate native font-reference captures. The independent review recomputed all recorded checks from their RGB bytes:

- Thirteen exact rendering-pattern comparisons, covering **194,628 pixels**, with zero mismatches.
- Thirteen state-color checks using the recorded tolerance and minimum matching-pixel requirement.
- Four pairs proving unchanged pixels while scrolling is paused.
- Three uniform-background captures for empty text.

The reference window renders the same real font and text with 32 pixels of padding. The measured text width is 176 pixels, while genuine glyph ink reaches logical column 176. The new reference therefore preserves ink beyond the logical advance width. For example, target capture 8 at `(174,54)` and reference capture 2 at `(208,54)` both contain RGB `(240,240,242)`. This directly supports the correction to the previously clipped oracle without changing production rendering or relaxing the comparison. The independent review does not treat the failed attempts as passing runs.

The independent expected-pattern calculation places the retained native reference ink at the observed phase and at the second-copy period. It checks the two-pixel displacement, 20-pixel gap, centered fit, replacement text and wrap boundary against full captured images. No tolerance was introduced into these exact pattern comparisons.

## Exact fault controls

All **32** planned controls were regenerated as a single scoped source edit to a complete copy of the original `FFScrollButton.cpp`. Each native variant was compiled and linked, then failed with exit status 1 at its exact intended assertion after its exact expected `CASE` prefix. All variants are classified as `injected_fault`; framework crashes and build failures do not count as semantic rejections.

The controls exercise timer configuration and start, public label handling, paused state, movement direction and distance, redraw, wrap comparison and gap, fit comparison and resize, offset reset and preservation, first and second text copies, static versus scrolling rendering, unwanted base-paint propagation, centering and inherited state colors. The independent review also decoded all **313 control PNGs** and checked that earlier applicable pixel checks passed and the intended last comparison failed where required. The expected assertion and case-prefix contracts remain exact.

Controls were rebuilt without coverage instrumentation. Their retained executables and logs are separate from the original positive executable. No mutant `.gcno`, `.gcda` or `.gcov.json.gz` record exists in the evidence or enters the positive coverage calculation. The original notes, counters and raw reports remain hash-bound and unchanged after control execution.

## Original emitted coverage and retained obligations

The three positive raw reports use GCC 13.3.0 and gcov JSON format 1. The independent recount verifies all line, branch, function and block counts are nonnegative integers. All four source files are exact custom contributions in the frozen scope, so the available changed-line metrics equal the available whole-file emitted metrics for this component run.

| Original file | Covered/emitted lines | Covered/raw branches | Executed/emitted functions | Explicit active bodies | Executed body candidates |
| --- | ---: | ---: | ---: | ---: | ---: |
| `FFScrollButton.cpp` | 67/67 | 51/84 | 9/9 | 8 | 8 |
| `FFScrollButton.hpp` | Unavailable | Unavailable | Unavailable | 0 | 0 |
| `FFButton.cpp` | 102/242 | 70/300 | 14/35 | 35 | 14 |
| `FFButton.hpp` | 1/30 | 0/0 emitted | 1/10 | 8 | 1 |
| **Available records combined** | **170/339** | **121/384** | **24/54** | **51** | **23** |

`FFScrollButton.hpp` has no explicit body and no raw source record in this run. Its missing line denominator is not converted into 0/0 success. Compiler-emitted function counts include ABI variants and are not interchangeable with explicit source-body counts. Body observations that rely on source spans remain identified as candidates rather than being represented as exact symbol matches.

The inventory retains all **51** explicit active body obligations, including **28 unexecuted obligations**. The unexecuted bodies include original `FFButton` lambdas, setters, painting, state/event helpers and `FFPushButton` construction, painting, destruction and inline event handlers. `FFScrollButton.cpp` alone retains 33 uncovered raw branches: 29 throw-related outcomes and four other outcomes. Across the four available source records, 152 uncovered throw outcomes and 111 other uncovered outcomes remain. No source or branch exclusions were applied.

The base `FFButton` records overlap the already accepted button suite. The first-adoption aggregate merged the exact raw observations; these per-run numerators and denominators must not be added directly to accepted totals. No aggregate increment was calculated during the preceding independent review.

### Destructor block-summary limitation

The captured merged `FFButton.hpp` record for `_ZN8FFButtonD2Ev` contains `execution_count: 1`, `blocks: 15` and `blocks_executed: 0`. Its two original raw instances explain the discrepancy:

| Raw report | Execution count | Blocks | Executed blocks |
| --- | ---: | ---: | ---: |
| `FFButton.gcov.json.gz` | 0 | 15 | 0 |
| `FFScrollButton.gcov.json.gz` | 1 | 15 | 15 |

The shared summary adds execution counts while retaining the first instance's block fields. The raw evidence supports execution of the destructor. The merged block fields do not represent aggregate block coverage. The captured report has not been rewritten to conceal this distinction.

## Integrity, relocation and remaining limits

The complete original archive is **9,255,480 bytes**, SHA-256 `b12103958737d03aaaceec10ff2aea838b2a34f80346df5645f74ca9f0bb2a9e`. The independent review rehashed all **939 manifest payloads** and checked zero export-integrity errors. It verified 109 actual process command headers and outcomes: 77 successful build, tool or positive processes and 32 exact failing control executions.

The report and inventory contain **843 retained binding occurrences** over **612 unique artifacts**, plus **355 reference-only external environment occurrences**. The full original archive retains additional execution context. Its exact assessment closure consists of the 612 bound artifacts and the report: **613 files and 28,831,113 bytes**. These files were copied with unchanged bytes into `build/scroll-controls-colab-final`; 21 direct source/fixture context files are retained under `export-context`. Every destination file was rehashed after copying.

The strict standalone validation used assessor SHA-256 `da8417d78bba48ea07ab82b690a564a1f7887c40e4011dd8bf9a17d63b1f060c` from isolated commit `b2977292048cbe0f1d792cd6305343c95085edb7`. It passed the report, original sources, 591 report artifact bindings, three raw groups, positive binary, all 32 exact controls and current fixture identity checks. Four original source files missing from that sparse checkout were materialized from their exact Git blobs, matching both the prepared commit and frozen production revision. No native execution, remote execution or aggregate assessment occurred during the independent review or relocation.

The remaining limits are explicit:

- Constructor state before public `SetLabel` remains unexecuted and uncredited.
- Null-timer destruction, failed graphics-context allocation and null-parent base construction were not forced.
- Windows and macOS have no execution evidence in this run.
- All uncovered raw outcomes and unexecuted source bodies remain in the obligations.
- The source-only active Linux inventory is not proof of complete platform/state enumeration.
- The full application was not instrumented. External SDK/compiler/library/display identities are references, not a retained full operating-system, font, theme or SDK image; system headers omitted by `-MMD` are not captured.
- No TurboLean/Lean law or formal native comparison is added by this component.
- Failed Scroll001 and Scroll002 evidence remains preserved and uncredited.

This admission grants no rebase eligibility. The original component README and all thirteen captured fixture/helper inputs remain byte-for-byte unchanged. The first-adoption assessment identified above binds the actual aggregate merge; this publication update changes only the recorded adoption status, while the original pre-adoption draft and independent review remain preserved.
