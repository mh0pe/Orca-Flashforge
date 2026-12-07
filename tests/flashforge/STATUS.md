# Coverage status before rebase

**The complete Flashforge contribution is not at 100% coverage. No rebase has
been performed.** Accepted tests execute unchanged production source at
`c45cc8216c184574c36873314ae7caea67c7a1ad`. Missing measurements and observed
coverage gaps remain explicit.

The current native/Python aggregate is
[coverage-assessment.json](coverage-assessment.json).
[latest-runs.json](latest-runs.json) binds all 25 accepted execution reports,
three completed formal reports, and four separately reviewed JavaScript reports
by SHA-256. The native/Python aggregate has zero invalid reports, zero fixture
drift and zero proof-fixture drift. Its `--require-complete` result is exit
status 2, with `eligible_for_rebase: false`.

## Accepted execution evidence

| Measure | Observed result |
| --- | ---: |
| Native regression cases, excluding protocol vectors | 2,574 |
| Native assertions | 833,617 |
| Python regression cases | 44 |
| JavaScript regression cases | 237 |
| JavaScript assertions | 6,087 |
| Total regression cases, excluding protocol vectors | 2,855 |
| Rejected native/Python semantic controls | 218 |
| Rejected JavaScript semantic controls | 35 |
| Native changed lines emitted by measured configurations | 5,944 / 6,101 |
| Raw branch outcomes in measured changed native code | 5,320 / 8,373 |
| Functions emitted in the measured native scope | 722 / 748 |
| Native candidate files with measurements | 72 / 264 |
| Nonempty native candidate files without measurements | 191 |
| Empty native translation units retained as integration obligations | 1 |
| Python lines in the recorded changed scope | 638 / 639 |
| Python branch arcs in the recorded changed scope | 312 / 314 |
| Script files with native/Python-assessor measurements | 13 / 41 |

The collection response's raw `native_cases: 14867` is preserved unchanged.
It includes 12,293 protocol vectors alongside the 2,574 named native cases.
The vectors belong to the formal comparison census and are excluded from the
2,855 named native/Python/JavaScript regression cases above. The allocation
supplement's three successful restoration observations occur within its three
positive cases; they are not additional cases or rejected controls.

The 253 rejected semantic controls include login-controls' ten injected faults,
one constructor-policy restoration and one password-policy change, plus
toggle-controls' 21 injected faults and one selected-press bitmap policy change.
Button adds 28 injected faults and one policy change; choice adds 17 injected
faults and two policy changes. Progress adds 27 injected faults and three
policy changes; FFUtils adds ten rejected source variants. Scroll adds 32
injected-fault controls from its selected initialized Linux timer profile. The
FFUtils allocation supplement adds three exact injected fallback-return faults.
Rejecting an alternative policy characterizes the current behavior; it does
not establish that the alternative is defective. Successful restoration runs
are counted separately. The core positive report's standardized
`mutants_rejected` value is zero; its separate controls add nothing to the
218 native/Python and 35 JavaScript standardized totals. Core supporting evidence separately verifies two
distinct complete-TU mutations with four intended assertion failures, plus one
pressure assertion-restoration comparison. Infrastructure tests are not product
regression cases.

These emitted-code totals do not provide a complete source denominator. A file,
function body, platform path or instantiation absent from instrumentation remains
unknown. The whole-source line and branch percentages are therefore unset.
There are still 157 missing emitted changed lines and 3,053 missing raw branch
outcomes in the measured native scope. Exception branches remain included.

The earlier **77 measured files** included fifteen physically empty GCC source
records with neither lines nor functions. The reviewed guard removes only that
empty-record credit, correcting the prior 19-run baseline to **62**. The two new
GUI results added five measured files, giving **67 / 264**. Progress002 and
FFUtils002 added four more measured files, giving **71 / 264** at their first
23-report adoption. Scroll003 adds one implementation file, giving the current
**72 / 264**; its header remains unknown. The four other
zero-changed-code core headers have real unchanged emissions and retain measured
status. No prior executable line, branch or function count changes; original
raw records and all source obligations remain. `FFCheckBox.hpp` is also retained
as unmeasured because its record has no emitted lines or functions.
The exact audit and independent guard review are hash-bound in
[latest-runs.json](latest-runs.json).

### Core execution accepted from Colab

[Core Colab results](core/COLAB_RESULTS.md) contributes forty cases and 1,338
assertions from original production archives. Independent review verified
all case logs, eighty exact before/after scheduling profiles, the retained
native executable and all fourteen original note/counter pairs. Its measured
changed scope has 162 / 162 emitted lines, 265 / 402 raw branches and 41 / 46
emitted functions across nineteen candidate files. All 137 uncovered branches
remain included. Missing source bodies and configurations remain unknown.

The full export has 2,017 verified payloads and 1,164 retained report bindings,
with no integrity errors. Cache/source review distinguishes 229 original
production files from the inherited compatibility sources. Inherited,
semantic-control, pressure and failed-attempt profiles are not merged into
the original release cohort. The recorded global and task-arena limits are
both one; other scheduling configurations remain unmeasured.

### Native GUI components executed on Colab

The [DeviceData result](device_data/COLAB_RESULTS.md) contributes 17 cases,
554 assertions and six rejected controls. It executes actual original device
and operator methods, wx event dispatch and lifetime handling. Its complete
export and independent review were recovered and verified.

The [login-controls result](login_controls/COLAB_RESULTS.md) contributes nine
cases, 152 assertions and 12 rejected controls. The original username, password
and verification-code widgets execute with wxWidgets 3.2.4, GCC/gcov 13.3.0 and
a real 1,280 by 1,024, 24-bit Xvfb display. The component measures 204 / 204
emitted physical lines, 208 / 430 raw branch outcomes and 29 / 29 emitted
functions. Its 26 inventoried explicit bodies have 19 exact-symbol joins and
seven source-span joins to executed counters. The declaration-only
`PasswordCtrl.hpp` has no emitted denominator and receives no measured-file
credit. Pixel rendering, hardware input and full-application integration remain
outside this component profile.

The [toggle-controls result](toggle_controls/COLAB_RESULTS.md) contributes ten
cases, 218 assertions and 22 exact rejected controls. The whole original text
and bitmap toggle translation unit executes against real wxGTK, covering
constructor forwarding, deferred setters, state selection, original event
handlers, propagation and native lifetime. It measures 96 / 96 emitted physical
lines, 60 / 100 raw branch outcomes and 32 / 32 emitted functions across the
two original source files. Its 30 explicit source bodies have sixteen
exact-symbol joins and fourteen executed source-span candidates. ABI
destructor variants account for four emitted header functions from two
explicit destructor bodies.

All forty uncovered branch outcomes remain counted: 38 exception alternatives
and two false null-parent alternatives in the original constructors. The
selected-press bitmap control changes policy, characterizing the original
choice of `m_selectBitmap` without labeling the alternative defective.
Constructed wx events and public bitmap observations do not establish physical
input delivery, final theme pixels, Windows/macOS or complete application
execution. Independent review verified its complete 441-payload export and
174 report bindings; the original report bytes and nine fixture hashes remain
unchanged after relocation.

The [button-controls result](button_controls/COLAB_RESULTS.md) contributes ten
cases, 272 assertions and 29 exact rejected controls from `linux-text-subset`.
Its unchanged complete original files measure 233 / 272 changed lines,
152 / 300 branches and 39 / 45 emitted functions. Independent review checks
twenty positive screenshots, 38 exact color observations and sixteen text-ink
oracles. All 43 explicit bodies remain: 26 have exact-symbol observations,
eleven have executed source-span candidates and six remain unexecuted. The
148 missing branches include 123 exception and 25 other alternatives.

The [choice-controls result](choice_controls/COLAB_RESULTS.md) contributes nine
cases, 234 assertions and nineteen exact rejected controls from
`linux-native-bitmap-subset`. Its changed-hunk contribution is 54 / 82 lines,
64 / 139 branches and 10 / 16 functions across three measured source files.
Whole-file observations are separately 78 / 107 lines, 86 / 181 branches and
17 / 23 functions, including unchanged RadioBox definitions. All 22 active
bodies remain: eleven exact-symbol observations, five executed source-span
candidates and six emitted without execution. Four inactive platform
definitions and three unforced paths remain obligations. All 95 whole-file
missing branches remain, including 79 exception alternatives.

Both selected profiles passed their full selected controls and strict evidence
validation, but retain `full_fixture_complete: false`. Button's two icon
scenarios and four controls, and choice's three RadioButton visual scenarios
and eight controls, remain `UNEXECUTED`. Neither fixture substitutes direct
calls for unavailable native paint-event delivery. Original reports, raw
profiles, fixture README files and every executed helper input are unchanged.

### JavaScript observations

| Suite | Cases | Assertions | Rejected controls | Positive / observed V8 ranges |
| --- | ---: | ---: | ---: | ---: |
| [Web bridge](web_bridge/review.json) | 75 | 151 | 11 | 58 / 58 |
| [HLS customization](hls/review.json) | 56 | 1,428 | 3 | 12 / 12 |
| [Printer-selection guide](guide/review.json) | 56 | 2,516 | 8 | 26 / 26 |
| [Homepage recovery execution](homepage/recovery-review.json) | 50 | 1,992 | 13 | 116 / 117 |

The Homepage run executes complete original scripts with the actual bundled
Vue, I18n, Element Plus, jQuery and Swiper under the pinned Node runtime and
jsdom. All 34 custom explicit bodies have execution observations. Its 1,992
assertions consist of 1,511 behavior assertions and 481 integrity assertions.
Thirteen fault controls fail at their designated assertions, three restoration
controls pass, and six finite comparisons record their expected differences.
The sole zero-count range is the `?? 0` fallback following `Number(data?.total)`.

This is a new execution after the earlier raw Homepage run was lost. Its 1,423
artifact bindings were fully checked. All 54 retained static inputs match the
earlier independent semantic review. The fresh recovery review uses a separate
verification implementation but was invoked by the same agent as the runner;
the earlier independent semantic review and the fresh AST review remain
separate receipts. The old receipt listed 1,428 artifacts without retaining
its complete path map. The [census reconciliation](homepage/recovery-census-review.json)
does not invent identities for the five historical extras.

The four JavaScript suites retain 702 finite differential comparisons. Their
function/range observations are separate from native and Python measurements.
They do not establish JavaScript line, statement or control-flow branch
coverage, actual browser layout, or native WX integration. Template, locale,
deleted-source and remaining web behavior still carry obligations.

## TurboLean

The pinned real TurboLean executable and standard Lean kernel verified 21
theorems in three completed native-comparison suites. Independently executed
Lean models matched 16,588 native C++ results with zero mismatches. The
aggregate verifies 100 retained process output streams, declaration status,
kernel identity, independent axiom audits, corpus identity and native output
equality. Deliberately admitted proofs and false claims are rejected.

The accepted core contribution consists of seven declarations and 440
comparisons: eight exact cache-byte outputs and 432 typed binding rows in
one JSON corpus. Its twelve process records retain twenty-four output
streams. The logs disclose TurboLean's Git 2.43 fallback with locality
optimization disabled and dependent declarations rechecked by Lake. Models
and finite comparisons do not establish universal C++ equivalence or
increase native branch coverage.

## Accepted profiles and retained obligations

| Profile | Accepted cases / assertions / rejected controls | Retained obligations |
| --- | ---: | --- |
| Button `linux-text-subset` | 10 / 272 / 29 | Two icon scenarios and four controls remain `UNEXECUTED`; all 43 original bodies remain |
| Choice `linux-native-bitmap-subset` | 9 / 234 / 19 | Three visual scenarios and eight controls remain `UNEXECUTED`; all 22 active bodies and four inactive definitions remain |
| [Progress002](progress_controls/COLAB_RESULTS.md), real wxGTK | 12 / 194 / 30 | One of 31 original controls, two emitted functions, Windows and unforced input paths remain unexecuted; all 19 handwritten and two generated bodies remain |
| [FFUtils002](ffutils/COLAB_RESULTS.md), original methods and real loopback HTTP | 27 / 262,365 / 10 | Seven methods have zero execution; all 35 original bodies and raw exception branches remain |
| [Scroll003](scroll_controls/COLAB_RESULTS.md), initialized Linux timer profile | 10 / 406 / 32 | All 51 bodies remain, with 28 unexecuted in this run; pre-SetLabel constructor state, raw branch gaps and platform paths remain uncredited; the header has no denominator |
| [FFUtils allocation001](ffutils_alloc/COLAB_RESULTS.md), real libcurl allocation callbacks | 3 / 16 / 3 | All 35 original bodies remain; the seven application-dependent methods, other allocation failures, exception outcomes and platform/configuration gaps remain unexecuted |

The accepted cutoff contains **25 native/Python reports, four separately
reviewed JavaScript reports and 72 / 264 measured native candidate files**.
Progress002 and FFUtils002 first entered the 23-report assessment; Scroll003
first entered the 24-report assessment. The FFUtils allocation supplement now
joins after complete export review, exact relocation and the actual unchanged
strict combined assessment on connected Colab. The saved V9 checkpoint retains
its historical 21-report cutoff. Recorded source and fixture bytes remain
unchanged; no absent body, platform path or raw branch was excluded.

Progress measures 35 / 35 changed emitted lines, 32 / 56 changed raw branches
and 3 / 3 changed emitted functions. Its whole-file figures are 130 / 130,
89 / 142 and 20 / 22. The undefined default-constructor declaration, inactive
Windows renderer and three unforced input paths remain obligations. The pending
SetSize mutation reaches a GTK precondition before widget allocation, so that
framework failure is not accepted as its intended semantic rejection.

The original FFUtils002 report measures 286 / 361 emitted lines, 397 / 732 raw branch records and
28 / 35 emitted functions. Four repeated uncovered header branch records merge
under the assessor's exact compiler-cohort identity, giving 397 / 728 unique
branch identities. The seven zero-execution methods are `getPid`,
`flashforgeWebsite`, `privacyPolicy`, `userAgreement`, `userRegister`,
`passwordForget` and `CreateWebView`. The original full translation unit is
compiled, while section garbage collection leaves those methods unexecuted.
The PID corpus contributes 262,144 predicate assertions within one case;
it does not add 65,536 regression cases.

The separate allocation001 supplement adds the original fallback returns at
lines 479, 485 and 520 and five changed branch outcomes. Every other native
candidate's metrics remain unchanged. `FFUtils.hpp` only gains the contributing
run name. Combined FFUtils observations now cover 289 / 361 lines and 402 / 728
unique compiler-cohort branches, with the same 28 / 35 functions. This union
does not rewrite either original report or eliminate its missing body records.

The positive allocation process records 1,174 genuine libcurl callback events,
91 allocation identities, three injected null returns, completed global cleanup
and an empty final allocation ledger. All three exact controls reject at their
designated assertions; the real loopback HTTP restoration makes one request.
The worker and final production guard passed. The launcher separately retains
`KeyboardInterrupt` with child exit 0, so successful orchestration is not claimed.
Other allocation schedules, cleanup behavior in other libcurl configurations,
TLS, redirects, public networking and all earlier FFUtils limitations remain.

Scroll003 adds 67 / 67 emitted lines, 51 / 84 raw branches and 9 / 9 emitted
functions from `FFScrollButton.cpp`. The actual aggregate leaves the shared
`FFButton.cpp` and `.hpp` line, branch and function totals exactly unchanged;
only their contributing-run lists grow. `FFScrollButton.hpp` remains unknown,
with no denominator. All 51 body obligations remain, including 28 unexecuted in
the Scroll003 run. The constructor state before public `SetLabel`, unforced
null/allocation paths, 33 uncovered scroll branch outcomes and Windows/macOS
remain explicit. Raw destructor execution is supported; its captured merged
block fields are not aggregate block coverage.

Progress001's constructor-oracle failure, FFUtils001's runner link-log parsing
failure and prior button failures remain preserved and uncredited. Scroll001
completed one case before the native client-size assertion failed; Scroll002
completed two before the exact moving-image comparison failed. Both complete
failed exports and original analyses remain bound, and neither profile enters
the aggregate. Scroll003's complete export is saved and its owned runtime
stopped. Later text-control work supplies no accepted coverage in this cutoff.

The 25-report assessment completed in 21.5 seconds with strict incomplete exit 2.
Its recorded peak child RSS is 1,890,528 KiB. The earlier local assessment was
killed without an output; the first Colab attempt failed during partial-source
clone, before the assessor. The successful successor restored the same exact
inputs through an owned detached worktree and verified the source checkout
remained at the original commit. All prior failures are preserved. StaticBox
work and later component executions are outside this accepted cutoff.

The source, execution, relocation, saved-export and aggregate receipts are bound
in [latest-runs.json](latest-runs.json). No native tests, compiler invocation or
AST reparse was performed during this adoption. Whole-source percentages remain
unset, and `--require-complete` still exits with status 2.

## Later uncredited diagnostic observation

Observed December 6, 2026 at 18:35 PST, the
[FFTextCtrl constructor diagnostic](diagnostics/fftextctrl_constructor/COLAB_RESULTS.md)
ran through the user-selected Colab connector after the historical 24-report aggregate
was recorded. Five original translation units and the witness compiled and
linked. The ordinary wxPanel + Label control exited 0; the target reached the
actual `AddChildGTK` / `m_wxwindow` assertion and its diagnostic handler exited
86. No constructor return or SIGSEGV was observed.

The complete export was verified and saved before the owned connector session
closed; its runtime was retained under the connector policy. The observation
has zero coverage credit and changes no accepted report or total. Stock
wxGTK 3.2.4/debug1 does not establish the unidentified historical GTK2/debug0
SDK, editing/hint behavior or other platforms. The separately timestamped
observation and exact evidence references are in [latest-runs.json](latest-runs.json).

## Core and Colab continuation

The retained core cache contains 191 compiled main-core translation units and
five CGAL objects. Twelve thin archives resolve to 229 production objects.
Recovery compiled the missing inherited-test objects using six repaired
test/support files while leaving production source unchanged. Compilation and
cache reuse receive no accepted coverage credit.

The earlier historical continuation fixed an inherited OBJ call and failed at
a Clipper overload. A later historical continuation was observed compiling
before the workspace interruption, but its final outcome remains unknown. It is
neither a successful run nor a currently observed job. The replacement-runtime
attempts below do not establish an outcome for that interrupted continuation.

| Replacement attempt | Retained observation | Acceptance |
| --- | --- | --- |
| Core001 | 39 of 40 case logs passed; default-template assertion failed and original GCC branch counts contained two `-1` values. Complete 1,459-payload failed export verified and saved. | No native coverage credit |
| Core002 | 18 cases and 1,010 assertions completed, then `export_bbl_vendor` timed out at 90 seconds. Complete 1,440-payload failed export verified and saved. | No native coverage credit |
| Core003 | 40 cases, 1,338 assertions, separate controls, pressure comparison and seven-law/440-comparison formal result passed. Complete 2,017-payload export verified and saved. | Original measured release cohort accepted |

Core001's template failure was a fixture expectation incompatible with the
admitted release macro. Its negative branch counts were confirmed in original
GCC JSON, so treating them as a gcovr text-parser issue or silently clamping them
would be incorrect. Their underlying cause remains unproved.

For core002, source review supports an arrival-barrier deadlock when the global
TBB worker limit is one but the task arena reports more workers. The actual
arena value and blocked stack were not captured, so this remains a supported
inference. The attempt stopped before raw coverage collection, semantic controls,
pressure comparison or native/Lean checks, and did not resolve the counter issue.

Core003 preserves the complete forty-case corpus, release ABI/macros, behavioral
assertions and 90-second per-case timeout. The reviewed fixture runs each full
case inside genuine `task_arena(1)` while retaining `global_control(1)` and
requires observed global and arena limits before and after the case. Raw negative
counts still cause failure. All forty cases now pass with both actual limits
recorded as one in eighty snapshots. Independent decoding confirms all fourteen
raw groups contain valid nonnegative integer counts. The previously blocked
case passed, but the unobserved historical stack remains unknown and concurrent
profiling behavior is not established.

Core003's four retired variant binaries are absent: two semantic variants
are listed by the exporter, while the pressure runner records two additional
retirements under a different field. Their exact outcomes and remaining objects,
logs and profiles are retained. Tool/SDK bytes outside the work tree remain
runtime-verified external references, not a hermetic locally rehashed SDK.

The complete original reports and both failed histories remain unchanged. The
independent acceptance receipts and exact adoption recipe are recorded in
[core/COLAB_RESULTS.md](core/COLAB_RESULTS.md). Its owned runtime was stopped
after the complete export was saved. Button004 and choice002 were also
collected, saved and stopped, and their selected profiles are now independently
accepted. Progress002 and FFUtils002 have now also passed independent review
and are accepted for their documented profiles. Scroll003 is now accepted
for its initialized native timer profile. Failed earlier component attempts remain
uncredited, with their original reports and exported evidence preserved.

The shared progress-suite and button-Cairo integration has an independent bounded
delta review. Its existing 68 transport checks and seven focused exact-assessor
checks passed. The earlier 98-test assessor result retains its separate historical
receipt; the full suite was not rerun for this registration/dependency delta.
Infrastructure checks receive no Flashforge application coverage credit.
See [colab/README.md](colab/README.md) for the official CLI workflow.

## Findings and remaining obligations

The tests preserve baseline behavior, including:

* A GLB sampler guard returns early for every valid sampler index. Reaching the
  remaining conversion body through an invalid index violates the vector-access
  precondition, so those lines do not receive positive coverage credit.
* A malformed NanoSVG style produces an ASan heap-buffer-overflow. Its failing
  sanitizer witness remains separate from passing profiles.
* Message allocation can fail before a password/SMS token's cleanup guard exists.
  Tests observe the outstanding token and then release it in the fixture.
* The download task-ID reset follows a signed-overflow boundary and cannot be
  reached by defined increments from the constructor state.
* Login constructors ignore supplied text, style, validator and name.
  `ShowEncrypt` clears masked text while retaining hidden plain text until the
  next reveal overwrites it. Policy controls preserve these distinctions.

Remaining work includes the unresolved core branches and configurations,
the other unmeasured native and web source, a complete independent function-body
denominator, GUI
and external integration, packaging and deletion obligations, and Windows/macOS
execution. The coverage gate remains incomplete.
