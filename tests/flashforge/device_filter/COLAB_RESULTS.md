# DeviceFilter on Better Colab

The selected Linux profile passed **10 cases, 245 assertions and all 20 exact
negative controls** against unchanged production commit
`c45cc8216c184574c36873314ae7caea67c7a1ad`. Independent review accepts this as
partial native evidence. Full-source coverage and rebase eligibility remain
false.

## Native execution

Attempt `device_filter-003` uses real wxGTK 3.2.4, Cairo, Xvfb and Openbox. It
compiles the complete original `DeviceFilterPopup.cpp`, `FFUtils.cpp` and
`PopupWindow.cpp` translation units with the original PCH. Linker section
garbage collection leaves every unexecuted body as an explicit obligation.

The cases observe construction, public state and font metrics, original text
elision, custom-event cloning, press/hit transitions, queued display payloads,
native color precedence, hide behavior, popup layout, clearing and re-adding
items, direct and actual outside-click dismissal, and native ownership cleanup.
The 13 positive images follow actual paint delivery. The fixture does not call
private paint handlers to manufacture rendering evidence.

The first attempt exposed a fixture lifecycle error and a missing window
manager. A simulator mouse move ran before any widget held focus. A diagnostic
backtrace retained that path. The corrected fixture maps and focuses a real
frame and checks that focus exists before moving the pointer. The separate
launcher starts an owned Xvfb and Openbox, checks the EWMH window-manager
identity, and verifies that it remains unchanged through the run. The second
attempt stopped at preparation because `xprop` was missing. Those attempts
receive no accepted coverage.

No GTK, wx, sanitizer, timeout or harness failure is suppressed. The accepted
positive run exits zero. Each one-edit negative control exits one at its exact
designated assertion with the expected completed-case and capture prefix.

## Independent review

[The native review receipt](native-review.json) verifies the initial complete
export's 656 payloads, 623 native artifact bindings, 189 original source
dependencies, 23 frozen fixture inputs and 88 actual command records. It
independently checks all 13 positive rasters, the control-image prefixes, every
exact source mutation and failure site, and all 21 native observation rows
against the actual positive transcript. Raw counters are nonnegative.

The launcher is a separately reviewed environment boundary outside the native
runner's artifact map. Its retained receipt binds the genuine Openbox process,
window-manager identity, and successful native exit. The setup export also
retains the exact launcher source. The earlier independent review remains bound
to its initial archive; a later complete archive retains the same native bytes.

## Measured scope

| Original source | Covered / emitted physical lines | Covered / raw branches | Executed / emitted functions |
| --- | ---: | ---: | ---: |
| `DeviceFilterPopup.cpp` | 155 / 234 | 118 / 338 | 26 / 40 |
| `DeviceFilterPopup.hpp` | 12 / 13 | 3 / 16 | 9 / 10 |

The cumulative assessor identifies eight duplicate uncovered header branch
records within the same compiler cohort. The accepted aggregate contribution
is therefore **167 / 247 changed lines, 121 / 346 changed branch outcomes and
35 / 50 emitted functions** across two newly measured candidate files. Shared
FFUtils observations add no aggregate line, branch or function credit beyond
the earlier accepted runs. The original PopupWindow files are unchanged context
and receive no new custom-file credit.

All 99 inventoried bodies in the six original files remain obligations. Icon
and type items, omitted platform paths, unbound popup paint handling, invalid
parents or rows, physical item input paths and unforced exceptional/allocation
paths remain uncredited and unexcluded. Native font metrics and a working
window manager do not establish physical hardware input or full-application
integration.

## Formal verification

The separate real TurboLean run `device-filter-contracts-003` passed all eight
exact declarations with the standard Lean kernel and matched all 21 actual
native observation rows: eight press transitions, eight color selections and
five layouts. Native font metrics are model inputs. The fresh axiom audit finds
no `sorryAx`; seven laws use no axioms and the empty-layout law uses `propext`.
The deliberately false release-event claim and deliberate `sorry` both fail
with exit one for their required semantic reasons.

[The independent formal review](formal-review.json) checks all 13 actual process
records and their 26 output streams, exact declarations and tool identities,
the finite oracle/native equality, and both rejection controls. It independently
checks all 1,096 final-export payloads and preservation of every initial payload.

Formal attempts 001 and 002 failed compiler discovery and remain excluded.
Attempt 003 uses a canonical installation of the same verified Lean 4.35.0
distribution under the exact toolchain directory. No production source, fixture,
proof, tool binary, version gate or path check was changed or weakened. The
setup receipt preserves the legitimate installation and both failed attempts.

These are independent Lean laws and finite observations. They do not prove
universal C++ equivalence, arbitrary native rendering or full-source coverage.

## Evidence identities

| Evidence | SHA-256 |
| --- | --- |
| Native result | `c9ea8795e4920394c74484af474ba09c5b245967eea85cc7d1f58822ca67568b` |
| Native executable | `025dd2c726c15827ed92f3fef12e9573703da78ab41a5da4b16d99cbfcedfdc8` |
| Native observations | `287b2cc2235896729c1797f68f7f63af4855b3d253083a77600b401fc1935602` |
| Initial archive, including failed formal001 | `67c77beae5e69edcf2aaf47c93d66c89b8dabd5582c826d8cf046aca2ce572d4` |
| Native independent review | `30e531f630dc4adfb395cda634bd5f43a00cf916fbad9a73825000fb55c25034` |

The [complete 12,955,872-byte archive](https://chatgpt.com/library?file_id=libfile_fde3_f-04a63ca6c34481918f7ae3cce8011cbd_c44702440d7481919f3597ef8fe106b6&account_id=personal)
has SHA-256 `946d92a09dad5312052aabef1b51a0a895cdf40bf530889b62fdec1e11f2dcf7`.
It contains 1,096 payloads, including unchanged native003, passed formal003,
launcher and setup records, complete earlier failed attempts and diagnostics.
All 656 initial-export payloads remain byte-identical.

The passed formal report has SHA-256
`960ef7094fd7b47b0b69c3c83fbe9c6867cbaa44d4e6e1b328a55ca74544bfce`.
The formal independent-review receipt has SHA-256
`ebd921fa960d6b5350650ee22cca925ebc4c74959dc132e48d666f3c8deab19b`.
The final 28-native/Python, four-formal assessment has SHA-256
`729f8b4818c7e3882f936fa24f0ceab0ba28b049d464c6f8b48117616e778683`.
It accepts this evidence and still exits two for incomplete overall coverage.

The accepted native report retains `coverage_credit: false` and
`full_source_state_coverage_complete: false`. Its finite observations can enter
the strict partial aggregate after review. They do not satisfy the full-fork
rebase gate.
