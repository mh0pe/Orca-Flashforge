# FlashForge contribution coverage

This directory retains the characterization of the original fork and now also
contains a separately measured [repair continuation](readiness/REPAIR_STATUS.md).
The frozen original-source evidence is partial: **30 native/Python reports, four formal
reports, four separately reviewed JavaScript reports, and measurements for
77 of 264 native candidate files**. The strict completion check remains
`status: incomplete`, `eligible_for_rebase: false`, with exit status **2**.
No rebase has been performed.

Start with [the current status](STATUS.md) for measured gaps, completed work and
remaining decisions. [coverage-assessment.json](coverage-assessment.json) is the
exact cumulative assessment. [latest-runs.json](latest-runs.json) binds accepted
reports, reviews and archives by SHA-256. The current assessment SHA-256 is
`933ef160aab7e089506ade8b9a1bb03d9ee844697fa8e75a7cffcec7458976a8`.

## Current public-reference continuation

The latest Better Colab work used all **33 acquired model/project references**
through two new native suites, adding **66 cases and 99,853 assertions**. Both
passed independent source/oracle, artifact and compiler-graph admission review.

| Suite | Cases | Assertions | Rejected production mutants | Result |
| --- | ---: | ---: | ---: | --- |
| Reference conversion | 38 | 99,525 | 2 | [OBJ/MTL parsing, specialized OBJ/GLB conversion and bounded allocation paths](reference_conversion/COLAB_RESULTS.md) |
| Reference 3MF/projects | 28 | 328 | 0 | [Geometry, project settings, package rejection and cancellation](reference_3mf/COLAB_RESULTS.md) |

Four original GLB references imported successfully; five produced expected
compatibility rejections when the specialized loader encountered a primitive
without its required base-color texture. All 15 original OBJ inputs exercised
the parsers and passed their source-derived assertions. The specialized textured
converter rejected those original inputs. A separately recorded Spider copy
imported after Linux filename aliases and exactly one appended LF byte in its
copied MTL; aliases alone still failed. Original reference bytes were preserved.

All 28 3MF/project executions passed, covering both importers, complete-project
loading modes, invalid model relationships and cancellation. Material examples
assert geometry import; preservation or rendering of vertex colors, textures and
materials remains outside this suite. Three separate wrong-oracle controls
failed at their designated assertions and add no production-mutant count or
positive coverage.

The admitted gain is **19 covered raw branch outcomes**: two ordinary OBJ
outcomes and 17 GLB exception outcomes. Two additional BBS import methods
executed. Changed-line coverage and the observed line/branch/function
denominators are unchanged. Cumulative evidence now contains **2,675 named native
cases and 934,075 native assertions**, or **2,956 named cases** including the 44
Python and 237 separately reviewed JavaScript cases. There are **267 rejected native/Python semantic controls and 302 combined
with JavaScript**; the three 3MF oracle-sensitivity controls remain separate.

[The reference continuation record](reference_corpus/continuation.json) binds
the accepted archives and reviews. [The coverage comparison](reference_corpus/coverage-comparison.json)
records the change from the preserved 28-report baseline. [The reference catalog](reference_corpus/CATALOG.md)
also retains three external UDP discovery examples. The frozen code receives
decoded structures from an external SDK and has no original raw UDP decoder to
exercise with those files, so they add no parser coverage.

## Historical Better Colab continuation: 25 to 28 reports

Before the reference work, three additional suites passed native execution and
independent review. These figures describe the historical 28-report cutoff:

| Suite | Cases | Assertions | Exact rejected controls | Result |
| --- | ---: | ---: | ---: | --- |
| StaticBox | 9 | 264 | 19 | [Native painting, geometry and state](static_box/COLAB_RESULTS.md) |
| MultiComMgr | 16 | 96 | 8 | [Original loader, workers and event dispatch](multicom_manager/COLAB_RESULTS.md) |
| DeviceFilter | 10 | 245 | 20 | [Native state, paint, layout and popup dismissal](device_filter/COLAB_RESULTS.md) |

That continuation also added eight DeviceFilter standard-kernel TurboLean laws
and 21 actual native/model comparisons, including explicit rejection of a false
theorem and a deliberate `sorry`. Cumulative formal evidence is **29 laws and 16,609 finite
comparisons**. Models and finite comparisons do not establish universal C++
equivalence or add native branch coverage.

[Better Colab reproduction notes](better_colab/README.md) describe the actual
native entry points, GUI environment, pinned toolchain and compiler-discovery
requirements. [The earlier continuation record](better_colab/continuation.json) binds
the complete saved archives and independent reviews. Failed attempts remain
preserved and excluded from positive coverage. During that continuation, the
historical 25 reports were restored and checked locally without being rerun or
uploaded to that runtime.

## Source identity and scope

| Role | Pinned commit |
| --- | --- |
| Frozen original FlashForge production | `c45cc8216c184574c36873314ae7caea67c7a1ad` |
| Coherent upstream content reference, v2.3.0 | `70931e5321fa66966a5bfb251efca0e82307d427` |
| Intended upstream rebase target | `cb660ecfa5cd3913dcda7a73f892801bf3359d31` |

[baseline.json](baseline.json) retains the existing gate and proof policy.
[scope.json](scope.json) retains the contribution inventory, original file
hashes, changed-line ranges, deletion obligations and byte-verified reuse.
[CONTRIBUTIONS.md](CONTRIBUTIONS.md) explains the cumulative snapshot imports and
why they are not eleven independent feature patches.

The content comparison identifies 1,165 added, 348 modified and 5,869 deleted
paths. Of 271 surviving native source candidates, five exact TinyGLTF payloads
and two exact upstream reuses are identified separately, leaving 264 candidates.
Their callers and integration behavior remain obligations. Source absent from
instrumentation is unknown; declaration-only headers and an empty translation
unit are not automatically counted as fully covered.

The current measured native scope contains **6,354 / 7,022 changed emitted
lines, 5,711 / 10,071 raw changed branch outcomes and 797 / 887 executed emitted
functions**. There is no established complete source/body denominator, so the
whole-source line and branch percentages remain unset. There are 186 nonempty
native candidates without measurements. Unemitted bodies and platform paths
remain unknown, and raw exception outcomes remain included in the branch counts.

## Implemented component suites

Accepted native suites compile original production code or reuse hash-verified
original objects. Component test collaborators act only at documented external
boundaries. A simulated network ABI does not establish real printer or service
behavior.

| Area | Suite and documented scope |
| --- | --- |
| Command ownership and allocation | [Commands](commands/README.md) |
| Queue and connection lifecycle | [Connection](connection/README.md) |
| WAN connection transitions | [WAN connection](wan_connection/README.md) |
| Original communication helpers | [Communication helper](communication_helper/README.md) |
| Token and worker behavior | [Token manager](token_manager/README.md), [WAN workers](wan_workers/README.md) |
| Download callbacks and cancellation | [Download tool](download_tool/README.md) |
| Dynamic loading and network ABI | [Network](network/README.md), [MultiComMgr](multicom_manager/COLAB_RESULTS.md) |
| Native and communication utilities | [Native](native/README.md), [MultiCom](multicom/README.md) |
| Device/operator state and wx events | [DeviceData](device_data/COLAB_RESULTS.md) |
| Username, password and verification widgets | [Login controls](login_controls/COLAB_RESULTS.md) |
| Toggle widget state and events | [Toggle controls](toggle_controls/COLAB_RESULTS.md) |
| Button and choice selected profiles | [Buttons](button_controls/COLAB_RESULTS.md), [Choices](choice_controls/COLAB_RESULTS.md) |
| Progress and scrolling selected profiles | [Progress](progress_controls/COLAB_RESULTS.md), [Scroll](scroll_controls/COLAB_RESULTS.md) |
| Text/PID/HTTP helpers and fallback paths | [FFUtils](ffutils/COLAB_RESULTS.md), [Allocation supplement](ffutils_alloc/COLAB_RESULTS.md) |
| Border, gradient and native state rendering | [StaticBox](static_box/COLAB_RESULTS.md) |
| Device-filter state, rendering and native popup | [DeviceFilter](device_filter/COLAB_RESULTS.md) |
| OBJ/GLB and image conversion | [Original conversion evidence](conversion/evidence-summary.json), [public reference conversion](reference_conversion/COLAB_RESULTS.md) |
| Changed NanoSVG CSS parsing | [NanoSVG evidence](nanosvg/evidence-summary.json) |
| Original localization and translation scripts | [Localization](localization/README.md), [Translation conversion](translation_conversion/README.md) |
| Error-code/native-model comparisons | [Protocol](protocol/README.md) |
| Slicing, G-code, settings, files and bindings | [Core](core/COLAB_RESULTS.md), [public 3MF/project references](reference_3mf/COLAB_RESULTS.md) |

The four JavaScript suites have separate V8 evidence:
[web bridge](web_bridge/README.md), [HLS customization](hls/README.md),
[printer-selection guide](guide/README.md) and [homepage](homepage/README.md).
Their 237 cases, 6,087 assertions and 702 finite comparisons do not establish
complete JavaScript control-flow branches, browser layout or native WX
integration. They remain separate from native/Python denominators.

## Evidence rules and retained limitations

Use a fresh output directory for each evidence-producing run. Keep mutation
profiles separate from positive counters. Preserve raw compiler notes, runtime
counters, command records, logs, original source and test inputs, binary
identities, images and export manifests. A compiled binary, passing preparation
check or selected subset is not a full-source coverage claim.

Component result documents retain their own exact accepted cutoff. Their frozen
fixture README files, source snapshots and report bytes remain unchanged after
acceptance. The current aggregate reconciles overlap without adding empty raw
records to measured-file counts. Failed or incomplete runs remain uncredited.

[KNOWN_UNREACHABLE.md](KNOWN_UNREACHABLE.md) documents three specific original
paths that cannot execute with valid inputs under stated assumptions. It does
not remove them from the gate or authorize rebase. The separate FFTextCtrl
backend investigation is outside the accepted aggregate; its current status is
recorded in [STATUS.md](STATUS.md).

The earlier detailed [25-report overview](https://github.com/mh0pe/Orca-Flashforge/blob/34db0571b2edc0e2918b8d8047d2e0a04f3ab834/tests/flashforge/README.md)
and [28-report overview](https://github.com/mh0pe/Orca-Flashforge/blob/71573c87ad9c1bdc19f1e108556318d24f2225b4/tests/flashforge/README.md)
remain available at their published historical checkpoints.
Current counts are defined by the exact assessment linked above. Full native
body coverage, meaningful application integration, missing platforms, scripts,
packaging and deleted-source behavior remain unfinished.
