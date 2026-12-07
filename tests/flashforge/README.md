# FlashForge contribution coverage

This work characterizes the unchanged original fork before rebasing it. The
current accepted evidence is partial: **28 native/Python reports, four formal
reports, four separately reviewed JavaScript reports, and measurements for
77 of 264 native candidate files**. The strict completion check exits **2**.
No rebase has been performed.

Start with [the current status](STATUS.md) for measured gaps, completed work and
remaining decisions. [coverage-assessment.json](coverage-assessment.json) is the
exact cumulative assessment. [latest-runs.json](latest-runs.json) binds accepted
reports, reviews and archives by SHA-256.

## Current Better Colab continuation

Three additional suites passed native execution and independent review:

| Suite | Cases | Assertions | Exact rejected controls | Result |
| --- | ---: | ---: | ---: | --- |
| StaticBox | 9 | 264 | 19 | [Native painting, geometry and state](static_box/COLAB_RESULTS.md) |
| MultiComMgr | 16 | 96 | 8 | [Original loader, workers and event dispatch](multicom_manager/COLAB_RESULTS.md) |
| DeviceFilter | 10 | 245 | 20 | [Native state, paint, layout and popup dismissal](device_filter/COLAB_RESULTS.md) |

DeviceFilter also adds eight standard-kernel TurboLean laws and 21 actual
native/model comparisons, including explicit rejection of a false theorem and
a deliberate `sorry`. Cumulative formal evidence is **29 laws and 16,609 finite
comparisons**. Models and finite comparisons do not establish universal C++
equivalence or add native branch coverage.

[Better Colab reproduction notes](better_colab/README.md) describe the actual
native entry points, GUI environment, pinned toolchain and compiler-discovery
requirements. [The continuation record](better_colab/continuation.json) binds
the complete saved archives and independent reviews. Failed attempts remain
preserved and excluded from positive coverage. The historical 25 reports were
restored and checked locally without being rerun or uploaded to the new runtime.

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
lines, 5,692 / 10,071 raw changed branch outcomes and 795 / 887 executed emitted
functions**. There is no established complete source/body denominator, so the
whole-source line and branch percentages remain unset. Exception outcomes,
unemitted bodies and platform paths remain explicit.

## Implemented component suites

Every accepted native suite compiles original production code. Component test
collaborators act only at documented external boundaries. A simulated network
ABI does not establish real printer or service behavior.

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
| OBJ/GLB and image conversion | [Conversion evidence](conversion/evidence-summary.json) |
| Changed NanoSVG CSS parsing | [NanoSVG evidence](nanosvg/evidence-summary.json) |
| Original localization and translation scripts | [Localization](localization/README.md), [Translation conversion](translation_conversion/README.md) |
| Error-code/native-model comparisons | [Protocol](protocol/README.md) |
| Slicing, G-code, settings, files and bindings | [Core](core/COLAB_RESULTS.md) |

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

The earlier detailed 25-report overview remains available at its
[published historical checkpoint](https://github.com/mh0pe/Orca-Flashforge/blob/34db0571b2edc0e2918b8d8047d2e0a04f3ab834/tests/flashforge/README.md).
Current counts are defined by the exact assessment linked above. Full native
body coverage, meaningful application integration, missing platforms, scripts,
packaging and deleted-source behavior remain unfinished.
