# Flashforge contribution coverage

This work builds characterization tests against the unchanged original fork at
`c45cc8216c184574c36873314ae7caea67c7a1ad` before rebasing it. The current evidence
is partial. No report in this directory establishes 100% coverage of the complete
Flashforge contribution, and no rebase has been performed.

Accepted evidence now includes 25 native/Python reports and four separately
reviewed JavaScript reports, with measurements for 72 of 264 native candidate
files. The core003 release cohort and reviewed button004, choice002, progress002,
FFUtils002, Scroll003 and the FFUtils allocation001 supplemental Linux profiles
are accepted. Prepared suites, failed attempts and runs
awaiting review add no accepted coverage. The measured-file count corrects
fifteen physically empty GCC source records in the previous 77-file claim;
that correction changes no executable line, branch or function total.

The machine-readable source pins and policies are in [baseline.json](baseline.json).
The complete contribution inventory, file hashes, changed-line ranges, deleted
files and byte-verified reuse are in [scope.json](scope.json). The upstream target
is pinned to `cb660ecfa5cd3913dcda7a73f892801bf3359d31`. A later upstream revision
must be reviewed and pinned separately.

## What is being counted

The fork history contains six cumulative source imports and five snapshot merges.
These are unsuitable as eleven independent feature patches: each import replaces
a large source snapshot, and every merge has the same `src/` tree as its imported
parent. The import's most closely matching tested upstream release progressed
from v1.8.0 to v2.2.0 and then v2.3.0. This release selection is a content-based
inference, supported by exact same-path Git blob matches.

The coherent content comparison uses upstream v2.3.0 at
`70931e5321fa66966a5bfb251efca0e82307d427`. It yields 1,165 added, 348 modified and
5,869 deleted paths. Among surviving files, 271 are native source candidates.
Five exact TinyGLTF dependency payloads and two exact upstream reuses are
identified separately, leaving 264 native candidates. Their callers and
integration behavior remain obligations. An empty translation unit is retained
as an integration obligation rather than silently counted as covered.

[CONTRIBUTIONS.md](CONTRIBUTIONS.md) gives the filtered commit inventory. Running
the inventory again requires the pinned Git objects and the exact TinyGLTF source:

```sh
python tests/flashforge/scope.py --tinygltf-source /absolute/path/tinygltf-v2.9.5
```

Without the byte-verified TinyGLTF checkout, the inventory conservatively retains
those five files as unresolved native candidates.

## Implemented suites

Every native suite compiles original production code. Test-only collaborators
replace external dependencies at explicit boundaries. A collaborator does not
establish execution of its real service or device. DeviceData, login-controls,
toggle-controls, button-controls, choice-controls, progress-controls and
scroll-controls also execute actual wx behavior within their documented component boundaries.

| Suite | Behavior exercised | Runner |
| --- | --- | --- |
| Commands | All 69 explicitly inventoried command bodies, ownership, moves, payloads and allocation failures | `commands/run.py` |
| Connection | Queue and connection lifecycle, ordering, cancellation and result handling | `connection/run.py` |
| WAN connection | Connection transitions, request dispatch, timeout and failure handling | `wan_connection/run.py` |
| Communication helper | Original helper methods and callback bodies | `communication_helper/run.py` |
| Token manager | Insert, replace, lookup, removal, expiration and boundaries | `token_manager/run.py` |
| WAN workers | Original worker lifecycle and message behavior with controlled collaborators | `wan_workers/run.py` |
| Downloads | Queue ownership, cancellation, callbacks and task-ID behavior | `download_tool/run.py` |
| Network interface | Real `dlopen`/`dlsym` loading, every missing required ABI symbol and initialization paths | `network/run.py` |
| Native utilities | Real thread pool, Boost waits, locking, RTTI, queue ownership and event cloning | `native/run.py` |
| Communication utilities | All original definitions, callbacks and scoped allocation failures | `multicom/run_suite.py` |
| DeviceData, executed on Colab | Original device/operator state, LAN/WAN precedence, real wx event dispatch and lifetime, persisted configuration arguments and six controls | `device_data/run.py` |
| Login controls, executed on Colab | Real original username/password/code widgets, paint, text transfer, native lifetime and twelve exact controls | `login_controls/run.py` |
| Toggle controls, executed on Colab | Real original text/bitmap toggle widgets, deferred setters, event propagation, state refresh, native lifetime and 22 exact controls | `toggle_controls/run.py` |
| Button controls, executed on Colab | Original text-button construction, layout, state, screenshot pixels and lifetime; ten selected cases and 29 exact controls | `button_controls/run.py` |
| Choice controls, executed on Colab | Original check/radio bitmap state, event propagation, native value and lifetime; nine selected cases and 19 exact controls | `choice_controls/run.py` |
| Progress controls, executed on Colab | Real original ProgressBar, native geometry and Cairo pixels; 12 cases, 194 assertions and 30 selected controls | `progress_controls/run.py` |
| FFUtils, executed on Colab | Original text and PID helpers, real wxGTK/curl and loopback HTTP; 27 cases, 262,365 assertions and ten controls | `ffutils/run.py` |
| FFUtils allocation supplement, executed on connected Colab | Three original null-allocation fallback paths through real libcurl callbacks, successful restoration and loopback HTTP; three cases, sixteen assertions and three exact controls | `ffutils_alloc/run.py` |
| Scroll controls, executed on Colab | Original native timer, public label and resize behavior, exact glyph pixels and lifetime; ten cases, 406 assertions and 32 controls | `scroll_controls/run.py` |
| Model conversion | All fourteen original conversion translation units, real OBJ/GLB parsing, real image and file libraries | `conversion/run.py` |
| NanoSVG | The changed CSS-style parser and matching behavior, plus a separate ASan regression witness | `nanosvg/run.py` |
| Localization | Original Python localization scripts, file round trips and known source constraints | `localization/run.py` |
| Translation conversion | Original PO/XLSX converter, Unicode, blank values, formatting, round trips and original main entry | `translation_conversion/run.py` |
| Protocol | Original error-code mapping compared with an independently executed Lean model | `protocol/run.py` |
| Core, executed on Colab | Forty cases using original core and CGAL archives: slicing, G-code, settings, model files and bindings; separate exact controls and seven native/model laws | `core/run.py` |
| Web bridge | Whole original globalapi.js, utilities, WX dispatch and theme transitions; separate raw V8 evidence | `web_bridge/run.py` |
| HLS customization | Whole original vendor bundle, the two removed local declarations, public CMCD behavior and subsequent controller corruption; finite canonical/restoration comparisons | `hls/run.py` |
| Printer-selection guide | Original pages, HTML, CSS, bundled jQuery, selection/filter state, actual save/continue helpers and failure ordering; full-source restoration controls | `guide/run.py` |
| Homepage | Original scripts, HTML/CSS and bundled Vue/I18n/Element Plus/jQuery/Swiper; actual mounting, state updates, host-message ordering and restoration comparisons | `homepage/run.py` |

The full-core build is substantial. [core/README.md](core/README.md) documents the
actual dependency build, inherited-test compatibility repairs, original
link attempts, explicit dependency-module adaptation, native cases and controls.
The recovery uses six repaired inherited test/support files and retains the
original production source. [Core Colab results](core/COLAB_RESULTS.md) records
the accepted forty-case release run, separate controls, raw branch gaps and
preserved failed attempts. Compilation or cache recovery alone supplies no test
coverage. Toggle-controls also has an independently reviewed native result;
[its Colab result](toggle_controls/COLAB_RESULTS.md) preserves the measured
branch gaps and distinguishes source-span candidates from exact symbol joins.

Use a fresh output directory for every evidence-producing run. Never merge
mutation profiles into positive test profiles. The suites preserve raw GCC
compiler notes, runtime counters and branch JSON, including exception branches.
Some suites attain complete emitted-line coverage while still retaining missing
branch outcomes or uninstantiated function bodies.

## Accepted GUI subsets and retained obligations

The button004 and choice002 complete exports passed independent evidence review
and the strict combined assessment. Their selected Linux profiles are accepted;
both complete fixtures remain partial. The original fixture README files and
all executed fixture/helper bytes are unchanged.

| Suite and selected profile | Accepted cases / assertions / rejected controls | Retained obligations |
| --- | ---: | --- |
| [Button controls](button_controls/COLAB_RESULTS.md), `linux-text-subset` | 10 / 272 / 29 | Both icon scenarios and four controls remain `UNEXECUTED`; all 43 original bodies remain |
| [Choice controls](choice_controls/COLAB_RESULTS.md), `linux-native-bitmap-subset` | 9 / 234 / 19 | Three RadioButton visual scenarios and eight controls remain `UNEXECUTED`; all 22 active bodies and four inactive platform definitions remain |

Both reports retain `full_fixture_complete: false`. No pending scenario,
unemitted body or raw branch is removed from its obligation. Button contributes
233 / 272 changed lines, 152 / 300 branches and 39 / 45 emitted functions.
Choice contributes 54 / 82 changed lines, 64 / 139 branches and 10 / 16 changed
emitted functions. Choice's whole-file observations are separately
78 / 107 lines, 86 / 181 branches and 17 / 23 functions. `FFCheckBox.hpp` has
neither emitted line nor function records and receives no measured-file credit.

The earlier button capture diagnostic remains uncredited. The recorded wxGTK
native button and toggle-button backends lack the ordinary wxPaintEvent route
required by the retained icon and RadioButton visual scenarios. The accepted
profiles do not replace those handlers with direct calls or synthetic paint.

[Progress002](progress_controls/COLAB_RESULTS.md) is independently accepted for
12 cases, 194 assertions and 30 selected controls. It measures 35 / 35 changed
emitted lines, 32 / 56 changed raw branches and 3 / 3 changed emitted functions.
All 19 handwritten bodies, two generated event-table methods and 31 original
controls remain in the inventory. One control cannot reach its intended later
assertion under the real GTK constructor lifecycle and stays `UNEXECUTED`.
The full fixture remains incomplete; 53 whole-file exception branches,
`GetEventTable`, the deleting destructor and platform/input obligations remain.

[FFUtils002](ffutils/COLAB_RESULTS.md) is independently accepted for 27 cases,
262,365 assertions and ten controls. Of these assertions, 262,144 check four
predicates over all 65,536 PID values within one case. Genuine wxGTK, curl and a
loopback HTTP server exercise the selected original methods. Seven methods have
zero execution and remain in the 35-body inventory. The raw report retains
286 / 361 lines, 397 / 732 branch records and 28 / 35 functions; exact compiler
cohort identities merge four duplicated uncovered header branches to 728.
No complete-source claim follows from section garbage collection.

[FFUtils allocation001](ffutils_alloc/COLAB_RESULTS.md) adds a separate accepted
supplement of three cases, sixteen assertions and three exact injected-fault
controls. Genuine libcurl allocation callbacks reach the original null-return
guards; disarmed calls restore decoding and loopback HTTP behavior. The actual
25-report assessment adds only lines 479, 485 and 520 and five branch outcomes
in `FFUtils.cpp`. It adds no measured file or executed aggregate function.
All 35 original body obligations, seven application-dependent unexecuted methods,
raw exception branches and platform gaps remain. The existing FFUtils002 report
and every captured fixture input remain unchanged.

The allocation worker, final production guard and export completed. Its separate
launcher retains `KeyboardInterrupt` with child exit 0; successful orchestration
is not claimed. The reviewed native evidence is accepted on its own retained
execution, control, trace and raw-counter records.

[Scroll003](scroll_controls/COLAB_RESULTS.md) is independently accepted for
ten cases, 406 assertions and 32 injected-fault controls. Genuine timer delivery,
native resize, original paint and widget destruction execute in the initialized
Linux profile. Independent review verifies 119 timer deliveries, all 31 positive
captures and all 313 control captures. Thirteen exact rendering comparisons
check 194,628 pixels with zero mismatches.

`FFScrollButton.cpp` adds 67 / 67 emitted lines, 51 / 84 raw branches and
9 / 9 emitted functions. The actual aggregate leaves both shared `FFButton`
files' metrics unchanged; it records Scroll003 as another contributing run.
`FFScrollButton.hpp` remains unknown because it has no raw denominator. All 51
explicit bodies remain, including 28 without execution in this run. Constructor
state before public `SetLabel`, unforced null/allocation paths, raw exception
outcomes and Windows/macOS remain uncredited and unexcluded.

Progress001's constructor expectation failure, FFUtils001's runner link-log
parsing failure and both Scroll001/002 failures remain preserved and uncredited.
Scroll001 stopped at the native client-size assertion; Scroll002 stopped at the
exact first moving-image comparison. The later panel and padded-font-reference
corrections do not grant either earlier attempt coverage.

The saved V9 checkpoint retains its historical 21-report cutoff. Progress002 and
FFUtils002 first entered the 23-report assessment; Scroll003 first entered the
24-report assessment. The FFUtils allocation supplement first enters the current
25-report assessment. Their earlier reports, observations and checkpoint
identities remain unchanged and are bound in `latest-runs.json`.

## Uncredited constructor diagnostic

The separate [FFTextCtrl constructor result](diagnostics/fftextctrl_constructor/COLAB_RESULTS.md)
records a paired observation through the user-selected Colab connector. The
ordinary wxPanel + original Label control completed; the original FFTextCtrl
constructor then reached wxGTK's `AddChildGTK` assertion and the diagnostic
handler exited 86. This stock wxGTK 3.2.4 observation adds no accepted coverage.
No SIGSEGV or equivalence to the unidentified historical GTK2/debug0 SDK is
claimed; editing, hint behavior and other platforms remain unexecuted.

## TurboLean evidence

The actual public TurboLean source is pinned to
`cf2b536909b0c2ef1ee006dcea66e55e3e287d3a`, using Lean 4.35.0 and the standard
kernel. The locally rebuilt executable is identified by SHA-256
`09448f8b0733a90c5ce59971af2e44bff93d9854787af948b21705ed101dd9a5`.

The protocol suite verifies five laws and compares 12,293 native outputs with the
Lean oracle. The texture suite verifies nine laws and compares 3,855 native
outputs with its Lean oracle. The accepted core suite verifies seven laws and
compares eight exact cache-byte outputs plus 432 typed binding rows. Across the
three suites, 21 theorems and 16,588 native/model comparisons are verified, with
zero mismatches. The core's nine file records represent 440 comparisons.

Each proof run records actual `theorem_verified` statuses, independently compiles
and audits the declarations' axioms, and rejects a deliberately admitted proof.
Only `propext`, `Classical.choice` and `Quot.sound` are permitted where they occur.
False model claims and semantically altered native code provide additional
negative controls. A proved Lean model and finite C++ comparisons do not prove
universal equivalence of the C++ implementation.

## Colab CLI execution

[colab/README.md](colab/README.md) describes the official Google Colab CLI workflow.
The job uploads a hash-bound test overlay, checks out the frozen production
commit, installs actual dependencies, builds the original core, runs native
tests and controls, and exports raw coverage evidence and executed binaries.
The default request is a CPU runtime with one compiler job. Additional component
suites can be requested explicitly.

Preparing or validating an upload package is not a remote execution result.
Authentication, allocation, compilation, execution and evidence collection each
have separate observable outcomes. A failed or unavailable Colab runtime cannot
be reported as a passing coverage run.

The dedicated DeviceData CPU job completed all 17 scenarios, 554 assertions and
six semantic controls through the official CLI. Its complete export was verified
before that owned runtime was stopped. [DeviceData Colab results](device_data/COLAB_RESULTS.md)
records the source identities, raw counters, independent review and remaining gaps.
The dedicated login-controls job passed nine scenarios, 152 assertions and
twelve semantic controls. [Login-controls Colab results](login_controls/COLAB_RESULTS.md)
records 204 / 204 emitted lines, 208 / 430 raw branch outcomes, source-body joins
and the exact scope of real wx execution. Two of its controls characterize
alternative policies rather than injected faults.

The dedicated toggle-controls job passed ten scenarios, 218 assertions and
22 exact semantic controls. [Toggle-controls Colab results](toggle_controls/COLAB_RESULTS.md)
records 96 / 96 emitted lines, 60 / 100 raw branch outcomes and 32 / 32 emitted
functions across 30 explicit source bodies. Twenty-one controls inject faults;
one changes the selected-press bitmap policy. All forty uncovered branch
outcomes remain included.

The three earlier accepted component exports were verified before their owned
runtimes were stopped. The completed core003 export is now also verified, saved
and accepted for its measured scope. The interrupted historical core
continuation's final outcome remains unknown. It is separate from these
replacement-runtime attempts:

- **Core001:** the complete failed export is verified and saved. Thirty-nine of
  forty case logs passed; the default-template assertion was incompatible with
  the recorded release configuration. Two negative raw GCC branch counts also
  prevented coverage acceptance.
- **Core002:** eighteen cases and 1,010 assertions completed before
  `export_bbl_vendor` reached the unchanged 90-second timeout. Its complete failed
  export is verified and saved. Source review supports a possible mismatch
  between the global TBB limit and task-arena size, but no blocked stack or actual
  arena value was captured. Raw coverage, controls and formal checks were not
  reached.
- **Core003:** all forty cases and 1,338 assertions passed. Eighty actual
  before/after observations confirm release mode, placeholder checking disabled,
  global TBB parallelism one and task-arena concurrency one. All fourteen raw
  profile groups are valid. Separate review verified two source mutations with
  four intended failures, one pressure assertion-restoration comparison, and
  seven standard-kernel laws with 440 matching native/model comparisons. Its
  complete 2,017-payload export has no integrity errors. Only its original
  positive release cohort enters the native aggregate.

Button job003 passed its selected native subset but failed export on an
unsupported external-dependency role; its complete failed evidence remains
uncredited. Fresh button004 and choice002 complete exports were collected,
saved and independently accepted after their owned runtimes were stopped.
Their coverage credit is limited to the documented selected profiles.
Progress001 and FFUtils001 failed attempts remain uncredited. The subsequent
Progress002 and FFUtils002 complete exports passed independent review and are
accepted for their documented profiles. Scroll003 is now also accepted after
its saved export, exact relocation and 24-report aggregate passed review. Its
owned runtime was stopped; Scroll001 and Scroll002 remain uncredited.
[STATUS.md](STATUS.md) and [latest-runs.json](latest-runs.json) bind the actual
reports, operational receipts, preserved failure histories and acceptance limits.

## Assessing results

`assess.py` validates each supplied report's source identity, raw artifacts,
executed binaries, test fixtures and mutation outcomes. It intersects raw
compiler observations with the pinned changed-source scope. Overlapping source
observations are combined without counting duplicated artifacts twice. A source
file or function absent from instrumentation remains unknown. A raw source
record with neither line nor function records does not create a measured file;
zero-hit emitted records and function-only records still do.
Reports that explicitly mark verification incomplete, or mutation checks skipped,
are rejected even if their overall status says `passed`. Legacy reports without
these flags still undergo their existing source, artifact and execution checks.

Example using completed runs:

```sh
python tests/flashforge/assess.py \
  --scope tests/flashforge/scope.json \
  --run network=build/flashforge-network \
  --run native=build/flashforge-native \
  --run multicom=build/flashforge-multicom \
  --run device_data=build/device-data-colab-final \
  --run login_controls=build/login-controls-colab-final \
  --run toggle_controls=build/toggle-controls-colab-final \
  --run button_controls=build/button-controls-colab-final \
  --run choice_controls=build/choice-controls-colab-final \
  --run progress_controls=build/progress-controls-colab-final \
  --run ffutils=build/ffutils-colab-final \
  --run ffutils_alloc=build/ffutils-alloc-colab-final \
  --run scroll_controls=build/scroll-controls-colab-final \
  --run commands=build/commands-final \
  --run connection=build/connection-final \
  --run wan_connection=build/wan-connection-final \
  --run communication_helper=build/communication-helper-final \
  --run token_manager=build/token-manager-recovered \
  --run wan_workers=build/token-workers-recovered \
  --run download_tool=build/download-tool-final \
  --run localization=build/token-localization-recovered \
  --run translation_conversion=build/translation-conversion-final \
  --run conversion=build/conversion-final \
  --run nanosvg=build/nanosvg-final \
  --run protocol=build/flashforge-protocol-platform-final \
  --run core=/orca-coverage-evidence/core003/Orca-Flashforge/build/colab-core \
  --formal build/conversion-formal-final/RESULT.json \
  --formal build/flashforge-protocol-platform-final/RESULT.json \
  --formal /orca-coverage-evidence/core003/Orca-Flashforge/build/colab-core-contracts/RESULT.json \
  --output build/coverage-assessment.json
```

The core paths require the exact restored, hash-verified evidence closure
described in [core/COLAB_RESULTS.md](core/COLAB_RESULTS.md). The accepted aggregate
measures 5,944 / 6,101 changed emitted native lines, 5,320 / 8,373 changed raw
branch outcomes and 722 / 748 emitted functions. It retains 191 nonempty
unmeasured native files and one empty translation-unit integration obligation.
The earlier 77-file measurement claim included fifteen source records with no
line or function observations. A hash-bound audit and independently reviewed
guard correct that prior 19-run baseline to 62 measured files; the five newly
measured button/choice files brought it to 67. Progress and FFUtils add four
more measured files, giving 71 at the 23-report cutoff. Scroll003 adds one
measured implementation file, giving 72; its header stays unknown. The allocation
supplement covers three more lines and five branch outcomes within the already
measured FFUtils implementation, so that file count remains 72. Four other
zero-changed-code core headers
retain real unchanged emissions and remain measured. Every original raw record
and source obligation is preserved, and this accounting correction changes no
prior executable line, branch or function count. The audit and guard receipts
are bound in [latest-runs.json](latest-runs.json).

The current unchanged strict assessment ran on the connected Colab runtime
against the exact restored report and fixture bytes at their original absolute
paths. It completed in 21.5 seconds and returned the expected incomplete exit 2.
The earlier local invocation was killed before producing an assessment, and a
first Colab restoration failed while cloning a partial Git source. Both failed
attempts remain preserved; neither is counted as a completed assessment.

The accepted regression census is 2,574 named native cases, 44 Python cases and
237 JavaScript cases, totaling 2,855. The collection helper's preserved value
`native_cases: 14867` also includes 12,293 protocol vectors and is not a named-case
count. Those vectors remain part of the unchanged formal comparison census.

Compilation, failed histories, inherited-test profiles and pressure/control
profiles supply no additional positive release coverage. Web bridge, HLS, guide
and Homepage V8 function/range observations
have separately bound reports and reviews outside these native/Python
denominators. Positive V8 ranges do not establish a CFG branch, statement or line
denominator. The guide's 56 page cases contain 1,060 behavior/state assertions
and 1,456 setup/source-integrity assertions. The fresh Homepage execution has
50 cases with 1,511 behavior assertions and 481 integrity assertions, all 34
custom explicit bodies observed, and 116 positive ranges out of 117 observed
ranges. Its three successful restoration controls are separate from the 13
rejected fault controls. The retained independent semantic review is bound to
unchanged static inputs; the fresh recovery review identifies that the same
agent invoked the runner and the separate verification implementation.
`--require-complete` exits with status 2 when obligations
remain. The current full-scope percentage is unknown: incomplete instrumentation
does not provide a valid complete denominator. In particular, native GUI paths,
other platform configurations, scripts, packaging and deleted behavior require
additional evidence.

## Baseline defects characterized by the tests

The production baseline is intentionally unchanged so these observations can be
used to assess a later fix or rebase:

* `CMLoadGlb.cpp` returns early for valid sampler indices. The remaining sampler
  conversion body cannot safely be reached by supplying an invalid index.
* The NanoSVG malformed-style witness produces an ASan heap-buffer-overflow.
  Its failure is evidence of a defect and receives no positive coverage credit.
* Communication utility allocation failures can occur before a password/SMS
  token's cleanup guard is constructed, leaving the token outstanding.
* DeviceData records WAN mode for an unsolicited LAN-ready event. A pre-existing
  selection instead retains its LAN mapping. Its event-clone constructors also
  discard wx base metadata, including `EventObject`. The Colab suite detects
  these behaviors through the actual original target methods and wx dispatch.
* Login constructors ignore supplied text, style, validator and name.
  `ShowEncrypt` clears masked text while retaining hidden plain text until the
  next reveal overwrites it. The tests distinguish these existing policies from
  injected faults and preserve the original compiler warnings.
* The HLS vendor delta removes two hoisted local declarations. Removing `var n`
  allows malformed public CMCD inputs to corrupt an enclosing shared helper,
  causing later controller construction to throw or lose getters. The frozen
  Orca home page does not configure CMCD, so an ordinary application trigger has
  not been established. No observable regression from the other deletion alone
  was established by the retained corpus.
* Other characterization cases retain observed triangle-strip, OBJ-index,
  texture-index, generated-material-name and localization behavior. The suite
  reports explain these constraints without removing their raw coverage gaps.

Fixes for these findings should be made after the frozen behavior has been
reviewed, with their intended behavioral change documented and tested.

The guide suite separately characterizes a selection-policy change without
assuming that it is unintended: the fork saves checked inputs currently present
in the DOM, while the upstream call saves the cached selection map. Filtering
can therefore omit a previously selected printer or prevent continuation. The
full original scripts, full upstream scripts and exact restored scripts run the
same explicit scenario corpus; their expected differences remain visible.
