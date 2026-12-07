# Original scrolling-button characterization

This suite is a **source-only preparation** for the original
`FFScrollButton.cpp/.hpp` at commit
`c45cc8216c184574c36873314ae7caea67c7a1ad`. It compiles the actual existing
`FFButton.cpp` as the scrolling control's base implementation. This revision
supplies no coverage credit and has not been compiled or executed natively.
The two preserved predecessor attempts failed before completing the suite.

The planned Linux profile contains ten scenarios, 406 assertions, 28 retained
target screenshots, three native font-reference screenshots and 32 exact
complete-source controls. These are planned counts, not native results.
The original source preparation parsed both original
translation units, the two fixture translation units and all 32 source variants
using genuine retained wxGTK, Cairo and Clang headers. The separate preparation
receipts retain the exact diagnostics, input hashes and 645 actually included
file identities. The current oracle correction parses only the changed fixture;
all original source bodies and the 32 complete mutation sources are unchanged.

## Original scope and state limits

The source inventory retains all eight scrolling-button definitions and all 43
explicit bodies in the original base-button implementation and header. The
scrolling-button header has no explicit function bodies. Its declarations,
layout and in-class initializers remain source/integration obligations even if
a compiler emits no separate header record. No missing body, exception branch
or inactive platform obligation is removed from the denominator.

The original constructor leaves `m_should_scroll` uninitialized until
`CheckIfScrollNeeded` runs. The fixture constructs the control in a hidden
frame and immediately calls its public `SetLabel("")` before any event-loop
pumping. That original public call establishes the measured initial state.
Behavior between construction and that initialization remains explicitly
`UNEXECUTED`; this suite neither initializes the production member directly nor
claims the constructor alone establishes a safe scroll state.

The destructor's null-timer alternative, failed graphics-context allocation,
the base constructor's null-parent alternative, missing base/icon paths and
Windows/macOS execution remain explicit unforced or unmeasured obligations.
The normal constructor always creates a real timer. No null assignment, private
access change, fake wx object, modified production declaration or direct call to
a private timer/paint handler is used.

## Native timer observation

The fixture observes actual `wxEVT_TIMER` deliveries. From the real event it
records `GetTimer()`, the owner, event object/id, interval and periodic/running
state. A newest-bound observer stops that genuine timer after the requested
number of delivered events, then calls ordinary `event.Skip()` so the delivered
event continues to the unchanged production handler. The original handler
does not inspect the timer's running state or event data.

Subsequent steps restart that same native timer at its original 25-millisecond
interval. They require the exact actual delivery count, matching identities and
a stopped timer afterward. Scrolling steps also require a newly witnessed
native paint without first forcing a screenshot refresh. Requested events,
delivered events and paint counts are separate observations; no assumption of
one rendered frame per timer event is made. Every retained screenshot requires
the timer stopped and the delivery count unchanged before and after capture.

The destruction scenario starts the real timer before requesting native parent
destruction. It allows legitimate deliveries while the control remains alive,
records the actual count at its destruction event and requires no additional
deliveries after the weak references expire. It never dereferences the timer
after deletion.

## Native paint oracle

The screen-capture function is copied byte for byte from the independently
reviewed button fixture. It requires an actual native paint, retains the existing
event settling, flushes and marks the real Cairo target dirty, then performs a
genuine wx screen-to-memory blit. It records opaque PNGs with their native
dimensions. No synthetic paint event or direct renderer call substitutes for
displayed pixels.

A separate genuine `wxWindow` supplies three native glyph references, one for
each exact original, short and doubled label. Its real paint event uses
`wxPaintDC`, the same selected font, a fixed 32-pixel horizontal origin and the
same vertical alignment. Each reference canvas includes 32 pixels on both sides
of the logical text width. This preserves painted glyph ink beyond logical
advance boundaries. The second predecessor failure exposed one such pixel that
the old exactly fitting reference had clipped.

Reference capture leaves the target's initialized label, stopped timer and
offset state unchanged. Each image requires visible normal-color ink and blank
guards: observed ink may extend up to eight pixels around the logical bounds,
and must remain inside the vertical canvas. These font admissions keep the
two drawn copies' ink disjoint across the 20-pixel gap. An incompatible font or
capture is a harness failure, not a semantic rejection. The original fit image
is separately compared against its padded reference and actual paused timer
deliveries must leave that target image unchanged.

All movement and repeated-copy oracles compare every target RGB pixel exactly
against the appropriate retained reference at the declared integer offsets.
There is no edge masking, color tolerance or substitution of background beyond
the logical width in these pattern comparisons. The log records each reference
label, image, native window, logical width, padded origin and observed ink bounds,
plus every target image, reference, offset, repeat count and gap for review.
Pattern comparisons count as one behavioral assertion per image, rather than
inflating the assertion census by the number of pixels.

The font admission uses actual wx screen metrics for a bounded set of uppercase
and digit strings in the selected native font. It requires an even width between
100 and 220 pixels and additive repeated-label metrics. Failing that admission
is a harness failure with no coverage claim. The even-width requirement makes
the exact negative wrap boundary reachable in two-pixel steps.

The wrap test observes the penultimate position, exact equality, the next tick
and the following two-pixel move. Equality alone is insufficient: the repeated
image at one negative period can look identical to phase zero. The next-tick
capture distinguishes the original strict `<` reset from a `<=` mutation.

Color-state checks retain the button fixture's requirement of at least twelve
pixels within three channel values of the expected font color. Native hover,
pressed and both disabled priorities are observed after dispatching constructed
real mouse events through the actual bound handlers. Explicit propagation
reaches the real parent. This does not establish physical input-device delivery.

Public `SetMinSize` permits intentionally narrow panels for the fit boundary;
actual `SetClientSize` events drive the original resize handler. No private
width, offset, scroll flag or timer field is read or assigned. The short-label
and still-wide replacement oracles use their own exact-label native captures;
neither is constructed by cropping or repeating another label's glyphs.
These characterizations do not
establish arbitrary Unicode shaping or every font/backend combination.

## Planned scenarios and assertion census

| Scenario | Planned assertions |
| --- | ---: |
| Constructor timer, public empty-label initialization and blank native paint | 18 |
| Native padded references, exact text-width fit boundary and timer pause | 57 |
| Native resize, two-pixel movement and second copy | 40 |
| Strict wrap equality and subsequent reset phase | 56 |
| Wider resize, offset reset and centered text | 25 |
| Short replacement label, width update and reset from scrolling | 32 |
| Empty label clears paint and stays paused | 26 |
| Hover, pressed, native-disabled and visual-disabled priorities | 105 |
| A still-wide replacement retains the existing offset | 43 |
| Native destruction removes the live timer and widget | 4 |
| Total | 406 |

The first scenario includes the single display admission assertion. Font
compatibility admissions use a separate uncounted harness-failure path. Every
completed native scenario emits its actual assertion delta; the runner requires
the complete ordered census, exact deltas and final total. The timer-loop length
depends on the admitted real width, but does not change the assertion count.
The oracle revision adds thirty assertions for three reference captures and
their visible ink, plus one exact fit-to-reference comparison. The original
375-assertion inputs and both failed archives remain preserved. The 32 mutation
edits, designated failure expressions and completed-case prefixes are unchanged;
any completed second case now carries its explicit 57-assertion census.

## Exact controls

All 32 controls make one unique scoped edit in a complete retained
`FFScrollButton.cpp`. The base implementation, fixture and asset-link support
are rebuilt separately without instrumentation for controls. The original
positive profile files are rehashed after all controls. No mutant counter may
enter positive evidence.

The variants cover timer startup and interval, public/internal label forwarding,
paused-state behavior, movement direction and distance, repaint scheduling,
strict wrap comparison and gap, reset position, fit comparison and dimensions,
offset preservation, resize recalculation, measured width, both drawn copies,
their gap and position, static/scroll layout selection, paint propagation to the
base renderer, centering and all four text-color choices.

Each control must return exactly exit 1 with its designated assertion text and
the exact expected prefix of completed scenarios and assertion deltas. The
runner retains numeric process outcomes as well as source, binary and log
hashes. Harness failures, unrelated assertions, framework diagnostics, crashes,
timeouts and compilation failures are not accepted rejections. Controls label
divergence from the frozen characterization as an injected fault; they do not
prove that a different animation policy would be an invalid product design.

No control removes the first fit initialization and then depends on reading an
indeterminate flag. Redundant cleanup calls and otherwise unobservable branches
are not forced into a false semantic rejection claim.

## Runtime and evidence contract

The original scroll/base objects and test fixture use GCC coverage with atomic
updates. The exact icon-support implementation, fixture declarations and
application-header prelude are copied unchanged from button-controls. The
scroll fixture constructs no icon button and requires zero calls to that
asset-loading boundary; the genuine original base TU remains linked in full.

Raw GCC JSON is retained before counter validation and summary generation.
Every line, branch and function count must be a nonnegative integer. All raw
exception alternatives remain present. The runner retains original source and
fixture copies, actual compilation dependency identities, original and control
objects/binaries, all screenshots and logs, and the notes/counters/raw JSON.
It rechecks original sources, fixtures and positive profiles after the controls.
Failures preserve their existing output rather than reuse an old directory.

The runtime uses actual wxGTK, Cairo, Xvfb and Xauth. Its external compiler,
library and SDK identities are recorded under the already accepted environment
roles. Fonts, theme, system headers omitted by `-MMD` and the whole operating
system are not a hermetic snapshot. The source-only parser records do not
substitute for the runtime's actual dependency and binary evidence.

Every owned subprocess starts in its own process group. Timeout/interruption
handling terminates that group and retains the partial output. A fresh absent
build directory is mandatory. The native fixture must be installed at
`tests/flashforge/scroll_controls`; the preparation-only source-root override
does not allow execution from a different fixture layout.

After the parent reviews the package and adds the required shared component and
strict-suite registrations, a genuine runtime invocation has this form:

```sh
xvfb-run -a --server-args='-screen 0 1280x1024x24 -nolisten tcp' \
  python tests/flashforge/scroll_controls/run.py \
  --build-dir build/colab-scroll_controls --cxx /usr/bin/g++ --gcov /usr/bin/gcov
```

The preparation does not edit those shared registrations, launch a runtime or
claim a passing native result. Original production sources remain unchanged.
