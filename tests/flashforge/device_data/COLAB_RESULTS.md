# Completed DeviceData Colab execution

The complete component suite passed on a Google Colab CPU runtime using the
official `google-colab-cli` 0.8.0. The unchanged production checkout was
`c45cc8216c184574c36873314ae7caea67c7a1ad`. No production fix or rebase was applied.

The run completed 17 named scenarios and 554 assertions. All six separate
whole-source controls compiled and failed their designated assertion. Five
inject semantic changes; the LAN-ready mode control restores the expected LAN
mapping and therefore characterizes a known defect rather than an undesirable fix.
The complete suite step took 101.355 seconds after dependency preparation.

The compiler was Ubuntu GCC 13.3.0. Raw observations from the two instrumented
translation units are retained without branch exclusions:

| Original target | Emitted lines executed | Raw branch outcomes executed | Emitted functions executed |
| --- | ---: | ---: | ---: |
| `DeviceData.cpp` | 671 / 673 | 565 / 862 | 69 / 69 |
| `DeviceData.hpp` | 15 / 15 | 5 / 28 | 11 / 11 |

The independent source inventory contains 68 explicit bodies in the source and
11 in the header. All 79 have executed emitted candidates: 70 exact-symbol matches
and nine explicitly labeled source-span candidates. These matches do not prove
complete application behavior or a complete cross-platform function denominator.
The aggregate assessor coalesces duplicate branch emissions within a recorded
compiler/platform cohort; the raw table above preserves separate object emissions.

## Retained evidence and review

The unchanged report is `build/device-data-colab-final/results.json`, SHA-256
`5dc511a2cd7e3a7360ff01d83b6e93022ae390d7c4ac222eae88f2fb7ed86e55`.
The complete Colab export is 5,197,644 bytes, SHA-256
`6f5c5c6f49bb0696d1dad9b8e5667e4198f582abd8afde2dff2e19e76fdb64e4`.

[colab-review.json](colab-review.json) records an independent verification of:

- All 438 exported payloads, all 229 report artifact bindings and the archive manifest.
- All 150 component artifacts, including executed binaries, objects, compiler notes,
  counters, raw GCC JSON, source snapshots, fixtures and control outputs.
- All 64 original dependencies against the pinned Git bytes and all 15 frozen inputs.
- The 17 case names, the raw assertion summary, the exact six source mutations and
  their specific failed assertions.
- The raw line, branch and function totals, plus all 79 source-body joins.

The exporter also checked 176 explicit installed-environment identities. Those
compiler, library and header bytes are reference-only dependencies and are not
retained as a complete SDK. The evidence does not claim a hermetic environment.

Collection verified the archive and every member before releasing only the
DeviceData runtime. The separately owned full-core runtime was unaffected.
The earlier local compiler-killed attempt remains failed historical evidence.

## Remaining obligations

Original source lines 717 and 776 remain unexecuted. They handle null scan-map
entries, and the suite does not fabricate invalid private state to reach them.
All unexecuted exception and other branch outcomes remain visible in the raw
denominator. `reset_update_time` executes, but its stored timestamp has no assertion.

The explicit GUI, persistent-configuration and network collaborators limit this
result to the documented component boundary. Only the executed Linux/GCC
configuration is credited. This passing suite does not establish 100% coverage
of the Flashforge contribution or satisfy the rebase gate.
