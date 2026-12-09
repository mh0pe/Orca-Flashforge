# Coverage status before rebase

**The original FlashForge fork remains below the required coverage target. No
rebase has been performed.** The frozen assessment below measures production at
`c45cc8216c184574c36873314ae7caea67c7a1ad`; the existing upstream target remains
`cb660ecfa5cd3913dcda7a73f892801bf3359d31`.

The repair branch now changes production code. Its new tests and build results
are documented in [the December 8 repair continuation](readiness/REPAIR_STATUS.md).
They do not alter this frozen original-source assessment or satisfy its gate.

The December 7, 2026 public-reference continuation used all **33 acquired model
and project references** in two additional Linux native suites through Better
Colab. Both suites passed independent artifact, oracle and compiler-graph review.
The current strict aggregate accepts **30 native/Python reports and four formal
reports**, with four JavaScript reports reviewed separately. Its result is still
`status: incomplete`, `eligible_for_rebase: false`, and exit status **2**.

The exact machine-readable assessment is
[coverage-assessment.json](coverage-assessment.json). The current report,
review and archive identities are in [latest-runs.json](latest-runs.json) and
[the reference continuation record](reference_corpus/continuation.json).
[The coverage comparison](reference_corpus/coverage-comparison.json) records the
change from the previous 28-report aggregate. The final assessment SHA-256 is
`933ef160aab7e089506ade8b9a1bb03d9ee844697fa8e75a7cffcec7458976a8`.
The baseline, scope inventory, assessor and all previously accepted execution
reports remain unchanged. Later component documents supplement frozen fixture
documentation.

## Public reference work completed through Better Colab

| Accepted component | Cases | Assertions | Rejected production mutants | Execution boundary |
| --- | ---: | ---: | ---: | --- |
| [OBJ/GLB reference conversion](reference_conversion/COLAB_RESULTS.md) | 38 | 99,525 | 2 | Original OBJ/MTL parsers and specialized conversion loaders; independent source/accessor expectations, explicit compatibility outcomes and bounded allocation failures |
| [3MF/project references](reference_3mf/COLAB_RESULTS.md) | 28 | 328 | 0 | Original BBS and legacy importers; independent geometry/settings expectations, malformed package targets and cancellation |
| **Added in this reference continuation** | **66** | **99,853** | **2** | Only accepted original-code positive profiles enter the aggregate |

The conversion lane imported four of the nine original GLB references. The
other five produced the expected compatibility rejections when an encountered
primitive lacked the base-color texture required by this specialized loader.
All 15 original OBJ references exercised the parsers and passed their
source-derived assertions; the specialized textured converter rejected those
original inputs. A separately recorded Spider derivation succeeded after adding
Linux filename aliases and appending exactly one LF byte to a copied MTL file.
Aliases alone still produced a rejection. Original corpus bytes were preserved.

All 28 3MF/project executions passed. The five official positive examples passed
both import paths; the two complete projects passed full, model-only and
configuration-only loading. The two invalid package relationships were rejected,
and ten cancellation executions stopped at their requested callback stages.
Material examples establish geometry import behavior; vertex-color, texture and
material preservation/rendering remain outside these assertions. Project
filament colors were compared as configuration values.

Three separate oracle-sensitivity controls rejected deliberately incorrect 3MF
triangle, world-bound and filament-color expectations at the intended assertions.
They add no production-mutant count or positive coverage. Failed setup and
diagnostic attempts, mutation profiles and control counters remain separate.

The [reference catalog](reference_corpus/CATALOG.md) also retains three external
UDP discovery examples. The frozen repository receives decoded device structures
from an external SDK and contains no raw UDP decoder. Those three examples
therefore cannot exercise an original decoder or add parser coverage.

## Historical Better Colab continuation: 25 to 28 reports

The earlier continuation added the following three suites and DeviceFilter's
TurboLean verification. Its accepted 28-report result is the preserved baseline
for the reference work above. [Its continuation record](better_colab/continuation.json)
retains the original archive and review identities.

| Accepted component | Cases | Assertions | Exact rejected controls | Execution boundary |
| --- | ---: | ---: | ---: | --- |
| [StaticBox](static_box/COLAB_RESULTS.md) | 9 | 264 | 19 | Complete original translation units; real wxGTK, Cairo, state changes and 26 paint captures |
| [MultiComMgr](multicom_manager/COLAB_RESULTS.md) | 16 | 96 | 8 | Complete original manager and 13 supporting translation units; real loader, workers and wx dispatch; external network ABI simulated |
| [DeviceFilter](device_filter/COLAB_RESULTS.md) | 10 | 245 | 20 | Real widgets, queued events, font metrics, paint, layout and popup dismissal with a verified native window manager |
| **Added in the earlier continuation** | **35** | **605** | **47** | Only accepted positive profiles enter native coverage |

Each negative control in those historical suites is a deliberate source change
checked at its designated failing assertion. Wrong failure sites, infrastructure
errors, failed setup, timeouts and mutation profiles do not count as positive
execution. Earlier failed attempts remain in the complete evidence exports.

DeviceFilter's fixture correction maps and focuses a genuine native frame before
using the pointer simulator. Its launcher verifies a real Xvfb/Openbox session.
StaticBox's accepted profile uses independently calculated gradient references.
The manager fixture binds event assertions to exact device and command IDs.
None of these changes modifies the frozen production source.

## Cumulative measurements

| Measure | Historical 25-report baseline | Historical 28-report continuation | Current 30-report reference aggregate |
| --- | ---: | ---: | ---: |
| Native/Python execution reports | 25 | 28 | 30 |
| Measured native candidate files | 72 / 264 | 77 / 264 | 77 / 264 |
| Nonempty native candidate files without measurements | 191 | 186 | 186 |
| Changed native emitted lines covered / observed | 5,944 / 6,101 | 6,354 / 7,022 | 6,354 / 7,022 |
| Raw changed native branch outcomes covered / observed | 5,320 / 8,373 | 5,692 / 10,071 | 5,711 / 10,071 |
| Native functions executed / emitted | 722 / 748 | 795 / 887 | 797 / 887 |
| Named native cases, excluding protocol vectors | 2,574 | 2,609 | 2,675 |
| Native assertions | 833,617 | 834,222 | 934,075 |
| Native/Python rejected semantic controls | 218 | 265 | 267 |
| Formal laws verified | 21 | 29 | 29 |
| Finite native/model comparisons | 16,588 | 16,609 | 16,609 |

Python contributes 44 named cases. The separately reviewed JavaScript suites
contribute 237 cases, 6,087 assertions and 35 semantic controls. The combined
named regression census is **2,956 cases** and **302 rejected semantic controls**. The three 3MF oracle-sensitivity controls are
recorded separately and are excluded from that total.
The 12,293 protocol vectors belong to the formal comparison census, not to the
named regression-case total. Large assertion counts include exhaustive input
loops within individual cases.

The reference continuation adds **19 covered raw branch outcomes**: two ordinary
OBJ outcomes and 17 GLB exception outcomes from bounded allocation failures. It
also executes two additional BBS import methods in the existing function
inventory. Changed-line coverage and all three observed denominators are
unchanged. There are now **668 uncovered emitted changed lines and 4,360 uncovered
raw changed branch outcomes**. The earlier 25-to-28-report continuation enlarged
the observed denominator; that historical change remains visible in the table.

**There is no established whole-source coverage percentage.** The 186 unmeasured
nonempty candidates include headers that still require declaration/body
classification; they are not all known missing executable bodies. One empty
translation unit remains an integration obligation. The independently complete
function-body denominator is still missing. Absent source bodies, compiler
instantiations and platform paths are unknown rather than covered.

The native/Python aggregate has zero invalid reports, zero fixture drift and
zero proof-fixture drift. Original Python measurements remain 638 / 639 changed
lines and 312 / 314 branch arcs. The four JavaScript suites retain their separate
V8 observations and 702 finite comparisons; these are not native branch counts
or complete JavaScript control-flow coverage.

## TurboLean evidence

The original three completed proof suites and the DeviceFilter suite from the
earlier continuation use the pinned real TurboLean implementation and the
standard Lean kernel. DeviceFilter verifies eight exact laws and compares 21
independently evaluated model rows with actual native transitions, colors and
layout observations.

Seven DeviceFilter laws use no axioms; `empty_layout_retains_border` uses the
permitted `propext`. The retained DeviceFilter audit finds no `sorryAx`. A deliberately false
release-event theorem is rejected, and TurboLean rejects a deliberate `sorry`
for its soundness-hygiene violation.

Two failed compiler-discovery attempts remain preserved. The successful run
uses a correctly installed canonical Lean 4.35.0 toolchain with unchanged tool
binary hashes. No proof, production source, fixture or permissive checker flag
was changed to pass the verification.

These laws and finite comparisons supplement execution evidence. They do not
prove universal C++ refinement, arbitrary GUI rendering, all input states or
complete-source coverage, and they add no native branch coverage themselves.

## Why the rebase gate remains closed

The [source-obligation register](KNOWN_UNREACHABLE.md) identifies three specific
original paths that cannot execute with valid inputs under the stated unchanged
source assumptions:

1. `CMLoadGlb::getWrapType` returns before the conversion body for every valid
   sampler index. Reaching the remaining array access requires an out-of-bounds
   index. Undefined behavior cannot supply a valid coverage witness.
2. `convertXlsxToMultiPo.py` checks whether a helper result is `None`, although
   the original helper returns a string or raises. The true arm is unreachable.
3. `AutoMergeXlsx.py` has a descending loop that always breaks by index zero,
   leaving its normal-exhaustion arc unreachable. The separately characterized
   no-progress defect in the outer loop remains distinct.

No exception or source repair has been applied to the existing gate. Resolving
these three obligations would not finish the remaining work: unmeasured native
code, observed reachable gaps, source-body inventory, full application paths,
actual Windows/macOS execution, scripts/web integration, packaging and deleted
source behavior still need evidence or an explicit scope decision.

The stored gate includes all raw compiler branches and Linux, Windows and macOS.
These details are retained from the earlier implementation of the coverage
policy; this document does not represent them as additional instructions newly
given by the user. The original request for complete custom-code coverage before
rebase remains the governing objective.

## Separate FFTextCtrl investigation

The [genuine wxMSW investigation](diagnostics/fftextctrl_msw/README.md) is complete
as diagnostic evidence. It does not change the accepted aggregate above.

The original constructor returned under wxMSW 3.2.4 with debug level 1, executed
as Windows PE code through Wine on Linux. The first public `SetMaxLength` call
then triggered wxWidgets' format-type assertion because `%d` receives a
`size_t`. Original execution exited 86 with zero completed fixture cases. Both
custom event callbacks and `OnPaint` had zero entries in the retained counters.

One separate complete source copy changed only the two first-field formats to
`%zu/%d`. The same fixture and debug1 SDK passed the constructor/limit case,
then exited one after 13 successful assertions at the rollback-caret predicate.
The rollback text check passed immediately before it. The actual caret value
was not logged. The [unapplied candidate patch](diagnostics/fftextctrl_msw/candidate.patch)
removes the observed format blocker in this control but is not a complete repair.
No further variant was tried, and all five original mutation controls stayed
blocked. Original profiles and objects remained byte-identical.

Independent review verified the complete 439-payload closure, 71 original source
and build-configuration snapshots, both binaries, separate profiles and the exact
patch. A captured dependency-hash field used the wrong local variable; the
[explicit correction](diagnostics/fftextctrl_msw/metadata-correction.json) identifies
both hashes without rewriting the original report. The actual dependency receipt
and all 12 linked library identities were independently checked.

`WINEDEBUG=-all` suppressed Wine host channels while the wx debug1 assertion hook
remained active. This is not actual Windows OS validation. The declared static
application debug-level-0 profile and historical unpinned wx SDK were not run;
the assertion is not generalized to those configurations. The earlier bounded
[wxGTK constructor diagnostic](diagnostics/fftextctrl_constructor/COLAB_RESULTS.md)
remains unchanged.

## Reproducibility and history

The two reference-suite exports retain immutable public inputs and attribution,
independent oracle inputs, exact native binaries, isolated raw profiles, source
and fixture identities, dependency records and failed attempts. Independent
review checked source-derived expectations and compatible compiler graphs before
admitting their profiles. The unchanged assessor retained all 28 historical runs
and all four formal reports when adding the two reference suites.

The three archives from the earlier Better Colab continuation retain source
identities, exact fixture bytes, compiler commands, binaries, raw notes/counters,
logs and export manifests.
StaticBox and DeviceFilter also embed original source snapshots and images;
MultiComMgr's original source is retrieved from the pinned Git commit and checked
against its recorded hashes and compiler dependencies. Component result
documents link the archives and review receipts.
The strict combined assessment was executed locally using the unchanged
assessor against the restored historical evidence and the new Colab exports.
No historical report was rewritten for relocation.

The earlier [25-report status](https://github.com/mh0pe/Orca-Flashforge/blob/34db0571b2edc0e2918b8d8047d2e0a04f3ab834/tests/flashforge/STATUS.md)
and [28-report status](https://github.com/mh0pe/Orca-Flashforge/blob/71573c87ad9c1bdc19f1e108556318d24f2225b4/tests/flashforge/STATUS.md)
retain their detailed historical caveats. Earlier component documents retain
their own cutoff counts. The current 30-report column and exact assessment
define this reference continuation's accepted totals.
