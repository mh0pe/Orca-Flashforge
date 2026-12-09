# FFTextCtrl production regression

This suite compiles the current, complete production `FFTextCtrl.cpp` with real
native wxWidgets controls. It contains no replacement widget, production method,
private-member override or application-header stub. The earlier original-source
constructor and wxMSW diagnostic receipts remain unchanged under `diagnostics/`.
These repaired-source observations grant no retrospective coverage credit to
the frozen original source.

## Current native result

The complete focused suite passes on actual Linux GTK, macOS Cocoa and Windows
MSW in [GitHub run 48207199690](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207199690).
The published head `001be49796345b46d343b160727670b708b9d768` and actual merge
checkout `7be038c5c3e92194cfcca99b9cd6c0551ed5a83e` have the same Git tree,
`412791bbf7b8822d942bfbc317acbb665dfc1fd5`. Each run independently preserves
unchanged hashes for all 11 production, fixture and collector inputs. The native
binary and all recorded coverage artifacts were also hash-verified.

| Actual native platform | Fixture result | Compiler-native production coverage |
| --- | --- | --- |
| Linux wxGTK 3.2.4, GCC 13.3 | 15 cases, 227 assertions, seven parser tests pass | GCOV lines 184/187, functions 41/41, raw branch outcomes 154/292 |
| macOS wxCocoa 3.2.12, AppleClang 17 | 15 cases, 303 assertions, seven parser tests pass | LLVM lines 209/215, functions 41/41, regions 102/108, branches 40/52 |
| Windows wxMSW 3.2.12, GCC 16.2 | 15 cases, 228 assertions, seven parser tests pass | GCOV lines 184/187, functions 41/41, raw branch outcomes 162/308 |

All three use real assertion-enabled native wxWidgets controls. The active
event loop, checked native modifier state, bounded keyboard paste, final
callback value and exactly one public and parent event pass on each platform.
Native typing, Unicode and multiline selection, rollback/history, rendered hint
wrapping, genuine hint clicks, Tab traversal and queued-owner cleanup also pass.
The Windows run confirms that activating the GUI loop lets the existing native
input sequence reach the control without a production or injection change.

The production SHA-256 is
`31acf5c7762074f500cb1496af9999b3f2cacf09f43cb7919b6a677d3e098293`;
the fixture SHA-256 is
`3a3e7815283102c5586d53ef696f5f48a5e46b03d991bb72e7dda5bed37a225c`.
`receipts/native-three-platform-20261208/` retains source-bound results, raw
native transcripts, convenient wrapping images and original GitHub artifact
identities. Its 137-entry archive contains the exact inputs, actual executables,
raw profiles/exports, all raster images, SDK probe evidence and tree binding.
Archive SHA-256:
`d1fdee1375a55f58577d6ee22b63c9dca60ae2891df69312e6712d9d319a1e62`
(2,296,380 bytes). Gzip and tar timestamps are fixed at zero for this archive.

The per-compiler denominators remain separate, and this is not complete branch
coverage. It establishes this repaired-source native integration suite, not a
full application build or every application interaction. Earlier failures,
restored-source controls and frozen-original coverage gates remain unchanged.

## Repair

FFTextCtrl is now a `wxPanel` containing a native editor, a counter and a separate
hint page. A native GTK text widget cannot own the original counter child or
the original custom paint handler. The composite keeps both existing callers'
text/value, size, color, font, visibility and `wxEVT_TEXT` behavior. Its public
text event carries the composite's object and ID after normalization and
counter synchronization. `ModelApiDialog.hpp` includes `Label.hpp` directly
instead of obtaining it transitively through the old FFTextCtrl header.

The limit defaults to 150, matching the original default counter. Counter and
edit enforcement consistently use `wxString::Length`, and the count is formatted
with `%zu`. Silent changes update rollback history and the counter without
emitting a text notification. Rejected values restore accepted history and
place the caret after the native write. Selected clipboard text frees capacity;
native `WriteText` handles caret positions, including platform newline behavior.
Programmatic native writes are reconciled after `WriteText` or `AppendText`
returns. A scoped blocker consumes intermediate child text events; the final
accepted value, rollback history and counter are synchronized before one public
notification. A second balanced guard suppresses native text-change delivery
while the write is active, including GTK's deferred keypress notification.
Selected paste uses this same boundary. Native keyboard edits
continue through the real editor's text handler.
Negative limits clamp to zero. Lowering a limit preserves visible existing text;
the next oversized edit restores a prefix within the new limit.

The hint appears when the editor is empty and unfocused. Its own legal paint
surface wraps text using the actual font and preserves explicit line breaks.
Clicking or tabbing into it exposes and focuses the native editor. The hint page
stays in the native tab chain while hidden, so switching pages does not remove
the control from keyboard navigation. The counter remains outside the native
editor and does not scroll with input.

## Native runner

Requirements are Python 3, CMake, a C++17 compiler and native wxWidgets 3.2 or
later with library assertions enabled. Linux additionally requires GTK3 development files, `pkg-config`,
`xvfb-run` and Openbox. The Linux runner owns a fresh Xvfb display and window
manager. Windows and macOS run the GUI fixture on their native desktop.

```sh
python3 tests/flashforge/text_controls_portable/run.py --build-dir /tmp/fftextctrl-native-new
```

Use a new output directory. CMake honors the normal `CXX`, generator and toolchain
configuration. Additional arguments can be passed with
`--cmake-arg=-DCMAKE_TOOLCHAIN_FILE=...` or
`--cmake-arg=-DwxWidgets_ROOT_DIR=...`. The recorded commands, source SHA-256 values, native
environment, binary SHA-256 and test transcript are written even for a failed
configure, build or native test.

### Assertion-enabled native SDK

Configuration now compiles and links an explicit assertion-symbol check.
Both the headers' `wxDEBUG_LEVEL >= 1` and the library's `wxTheAssertHandler`
must be available. Defining only the application macro cannot replace an
assertion-disabled wxWidgets library.

The first actual macOS CI build used Homebrew wxWidgets 3.3.4 with
`-DwxDEBUG_LEVEL=0`. The complete production `FFTextCtrl.cpp` compiled, but
the fixture correctly failed to compile its assertion-handler check. The
original failed logs and result are retained in
`receipts/macos-ci-first-20261208/`, with GitHub run, job, artifact and ZIP
identity. No GUI case ran in that attempt.

For native macOS and MSYS2 UCRT64 Windows, build a private assertion-enabled
SDK before running the fixture:

```sh
python tests/flashforge/text_controls_portable/build_wx_sdk.py \
  --work-dir regression-results/wx-sdk --jobs 3 --github-env
```

The helper requires Python with `tarfile` extraction filters, CMake, Ninja,
`sh` and the native compiler. It selects Cocoa on macOS and MSW on Windows.
Windows explicitly selects GCC/G++, honoring `CC` and `CXX`. The helper
downloads the official wxWidgets **3.2.12** release archive, verifies its
SHA-256 before extraction, and compiles the shared library itself with
`wxBUILD_DEBUG_LEVEL=1`. Optional GUI libraries are disabled to limit native
build time; core/base, clipboard, images and UI action simulation remain.
Bundled third-party sources come from the verified release archive.

The source SHA-256 is
`a62719bb5e1dcc41c1a6fc1eecd499c7ee8521f70402c7b1bb3342a1e16344e0`,
published for asset 625289824 by the
[official release API](https://api.github.com/repos/wxWidgets/wxWidgets/releases/tags/v3.2.12).
The [upstream build options](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/build/cmake/options.cmake)
and [installation implementation](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/build/cmake/install.cmake)
define the selected private SDK layout.

The SDK is installed into `<work-dir>/install`. A separate executable must
compile and link against that prefix and invoke its actual assertion handler
exactly once. Only after this native probe succeeds does `--github-env` publish
`WX_CONFIG`, `CMAKE_PREFIX_PATH` and the private `bin` directory to later GitHub
Actions steps. Omit that option outside Actions, then use the paths recorded
in `environment.json` when invoking the regression runner.

`SDK_RESULT.json` records the source digest, compiler paths and versions,
wx-config output, installed library/header hashes, probe identity and native
probe output. Configure, build, install and probe logs are outside the large
`source/` and `build/` directories. The dependency log records declared link
dependencies. An SDK probe pass is explicitly separate from a native GUI
regression pass, and a source-build failure cannot publish a usable prefix.

`receipts/sdk-assertions-20261208/` validates the final assertion check and
probe against the existing real Linux wxGTK 3.2.4 SDK. The native probe exits
zero with one callback; an assertion-disabled client configuration is rejected
at configure time. The exact final regression inputs pass 14 GUI cases,
183 assertions and seven parser tests, retaining the same GCC coverage counts.
Its evidence archive contains 58 hashed entries, including the complete
fixture inputs, binary, profiles, screenshots, positive/negative probe logs
and the earlier unsuccessful probe diagnostic. Archive SHA-256:
`e1070a5b47f541118157bb3938630b0e0701e9b331222a0b41143a7cbeda2847`
(603,181 bytes). This receipt does not claim execution of the macOS or Windows
SDK builder. Their subsequent native attempts are recorded below.

The next actual native run, GitHub run 48181794495, reached source compilation
on both macOS and Windows. Both verified the official source digest and
configured the selected native compiler, then rejected an inconsistent optional
feature combination: `wxUSE_HTML=OFF` with `wxUSE_WXHTML_HELP` still enabled.
The helper now explicitly disables `WXHTML_HELP`. General help support stays
enabled. The verified release's other direct dependencies already match the
minimal SDK: rich text is disabled with HTML, and XRC is disabled with XML.

`receipts/native-sdk-first-20261208/` retains both original failed SDK logs,
caches, compiler identities and downstream configure failures in a byte-exact
archive, with the GitHub job/artifact identities. The dependency review records
hashes of `chkconf.h` and `options.cmake` read directly from the SHA-256-verified
official release archive. That one-option correction required another actual native build; neither
failed attempt is a production GUI test result.

The following macOS attempt in run 48184836772 compiled and linked the core
and base libraries, then failed the optional QA target's unconditional link
to `wxxml`, which the minimal SDK disables. The helper now also disables
`wxUSE_DEBUGREPORT`, the option that creates that unused QA library. This is
separate from `wxBUILD_DEBUG_LEVEL=1`; the real library assertion configuration
and native assertion probe remain enabled. The exact release CMake source
confirms that XRC and rich text are the other XML-library consumers, and both
are already disabled. The native Windows attempt in the same run subsequently
reached the identical QA/XML link failure after building core/base.
`receipts/native-sdk-qa-20261208/` preserves both platforms' actual failed logs,
caches and identities plus the release-file dependency review.
Both corrected native SDK builds subsequently passed their real assertion
probe in GitHub run 48189270926, using wxWidgets 3.2.12 with debug level 1.
The resulting GUI failures and their distinct platform coverage are retained
below. An SDK probe pass alone is not a GUI regression pass.

### Compiler-native coverage

GNU builds, including MinGW on native Windows, use GCOV instrumentation.
Clang and AppleClang builds using the GNU-compatible driver use
`-fprofile-instr-generate -fcoverage-mapping`. The latter inherit a fresh
`LLVM_PROFILE_FILE` containing both process and binary-signature placeholders.
The runner preserves raw profiles, merges them with `llvm-profdata`, and
retains the full `llvm-cov export` JSON. AppleClang resolves both tools through
`xcrun --find`; other compilers prefer matching tools beside the compiler and
then versioned tools on PATH. Resolved tool paths, versions and exit statuses
are recorded. Other compiler drivers have an explicit unsupported status.

Schema 2 separates `native_status` from `coverage_collection.status`.
A passing run requires native tests, coverage collection and unchanged input
identities. Missing tools, missing profiles, failed export/merge commands and
an unmatched production source fail collection; they never become zero or
complete coverage. A failed native run can retain partial coverage with an
explicit `partial_or_failed_fixture` scope.

Source matching uses the complete normalized filename, including Windows
separators and drive casing, and resolves relative GCOV names against their
compilation directory. Repository identity keys always use forward slashes.
A matching basename in another directory, or multiple matches for the exact
source, is rejected.

GCC metrics retain emitted line records, unique physical executable lines,
emitted functions and raw branch outcomes separately. LLVM metrics retain the
exporter's per-file `lines`, `functions`, `instantiations`, `regions` and
`branches` summaries. Missing optional metrics remain null. LLVM's global
function list and other files do not contribute to the source's denominator.
LLVM branches are not relabeled as GCC branch outcomes, and counts from
different compilers are not combined.

Seven small parser-contract tests cover Windows names, duplicate line records,
exact source boundaries, LLVM export versions 2.0.1 and 3.1.0, optional missing
metrics and duplicate-source rejection. These synthetic records confer no
native platform or production coverage. CTest runs them alongside the native
fixture. See the primary [GCC GCOV JSON documentation](https://gcc.gnu.org/onlinedocs/gcc/Invoking-Gcov.html)
and [Clang coverage documentation](https://clang.llvm.org/docs/SourceBasedCodeCoverage.html).

The 15 cases cover initialization before the first setter, the existing caller
API patterns, public event identity and propagation, setter rejection, caret
rollback, silent history, selected paste, actual keyboard paste and typing,
Unicode, multiline native positions, full/empty/nontext/readonly clipboard
paths, selected native-write and append rollback, final callback values,
native writes and clearing, raster-visible wrapping, click and Tab focus,
explicit hint newlines, reduced/zero/negative limits and owner destruction with
queued focus work. Every wx assertion terminates the process with exit 86.

On GTK3 the raster check reads the actual root window through GDK. An independent
X11 capture showed that `wxScreenDC`'s Cairo root surface retained stale pixels
in this environment after the controls had redrawn. The fixture therefore uses
fresh screen pixels, with the same text-row and image-change assertions.
Windows uses its native `wxScreenDC` implementation. On macOS the fixture
captures its own visible WindowServer window with the system `screencapture`
tool. It retains the complete native image, checks window ownership, process
status, stable screen/client geometry and pixel scale, then crops the exact
client pixels without resampling. Cocoa and CoreGraphics are explicitly linked.
Capture denial remains an explicit failure and may require OS consent; the
fixture does not change consent settings. The test never substitutes logical
visibility or an offscreen redraw for rendered pixels.

## First actual native macOS and Windows GUI run

GitHub run **48189270926**, head
`dd37056e22c07c765f5eb0b1c90d796ebde43a0d`, passed the assertion-enabled
wxWidgets SDK build on both platforms and executed the complete production
source. Both native coverage collectors worked, preserving partial execution
as `partial_or_failed_fixture`:

| Native platform | Observed GUI boundary | Source coverage for this failed attempt |
| --- | --- | --- |
| macOS Cocoa, AppleClang 17 | 10 cases and 138 assertions before the unfocused-hint assertion failed | LLVM lines 160/191, functions 31/38, regions 90/104 and branches 37/52 |
| Windows MSW, GCC 16.2 | 4 cases and 40 assertions before the selected-paste counter assertion failed | GCOV lines 116/167, functions 19/38 and raw branch outcomes 124/296 |

The original macOS fixture assumed a button could receive focus. The pinned
[Cocoa focus implementation](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/osx/cocoa/window.mm)
can reject non-text controls when full keyboard access is disabled. The
fixture now uses a native text guard and asserts actual focus handoff before
testing the hint. A temporary original-button diagnostic records that native
outcome, then destroys the probe before keyboard traversal tests.

The same attempt also saved a 360 by 240 `hint-empty.png` whose 86,400 pixels
are all black, although `wxScreenDC::Blit` reported success. The exact pinned
[screen DC implementation](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/osx/carbon/dcscreen.cpp)
leaves its captured image null on macOS 14.4 or later. This real invalid raster
is retained before introducing the own-window system capture backend. All
rendered-text, wrapping, image-change and geometry checks remain gates.

On Windows the selected replacement already had the expected value `aWXYe`
and caret position 4 when its counter failed. Its earlier callback value and
counter were internally consistent, but the exact stale final count was not
printed. The pinned
[MSW native write implementation](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/msw/textctrl.cpp)
keeps only the first `EN_CHANGE` notification within a replacement operation.
An intermediate notification explains why observing only that callback can
leave the composite stale after native insertion finishes. The repair now
synchronizes once the native operation returns, including selected-paste
history and rejected selected-write/append caret placement. The fixture checks
the final callback value and exactly one public and parent event.

`receipts/native-first-gui-20261208/` preserves both original SDK successes,
failed GUI transcripts, actual binaries, raw compiler profiles/exports,
configuration logs and exact source inputs in a 93-entry hashed archive.
Its SHA-256 is
`85550151dc8082b7ec618a12116621aec97267c7e9646ed376b6012f42ed020c`
(1,607,550 bytes). The provenance includes both GitHub artifact identities and
verified ZIP hashes. Neither failed attempt grants complete native coverage,
and neither is reused as coverage of the subsequent production change.

## Native-write repair verified on GTK

`receipts/native-write-gtk-20261208/` records the exact updated production
source and fixture passing **15 cases and 212 assertions**, plus all seven
coverage-parser tests, on real wxGTK 3.2.4 with assertions enabled. All 11 input
hashes stayed unchanged. GCC 13.3 reports 176/179 emitted executable lines,
39/39 functions and 152/288 raw branch outcomes. The production source SHA-256
is `2ef588896ca24703b567f422f67f32395faae313f656ac9ff7bc03e75da92043`.

The 36-entry evidence archive retains the exact inputs, native executable,
logs, screenshots and raw profiles. Its SHA-256 is
`cb88c003c0f5c90a87834dfd5b0380edb2a0771c414dad91ed89dba908c21d14`
(577,208 bytes). At this receipt stage, macOS compilation and own-window
capture, plus the repaired Windows selected-paste behavior, required the next
actual native run.

## Native desktop input preconditions

Run **48193392761** exercised those changes on actual Cocoa and MSW. The
published head was `4b26d4c6d333a33a99ccc4cb230d63351a2da462`, with merge
checkout `36c0994c42221f0fe4037988564dbfa98fe46f48`. Linux passed all 15
cases and 212 assertions on that exact fixture. Both native SDKs passed again.

On macOS the Objective-C++ capture helper compiled, the original button focus
diagnostic confirmed rejection, and the native text guard received focus.
Three own-window system captures succeeded with capture preflight enabled,
correct screen/client geometry and actual white/gray pixels. Wrapped-hint and
image-change checks passed. The fixture then failed at the hint-click focus
check after 11 cases and 234 assertions. The actual LLVM profile shows zero
executions of the production hint mouse-down handler.

The pinned
[Cocoa simulator](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/osx/uiaction_osx.cpp)
posts mouse movement asynchronously, but constructs the next mouse-down event
from the current native pointer position. The fixture had called move and click
without a wait. It now pumps events, logs and asserts the actual pointer at the
requested position, then clicks. A listener observes exactly one real hint
mouse-down and allows the production handler to run. The original editor-focus
and hint-hidden gate remains unchanged. The old attempt did not record its
pointer position, so the specific ordering diagnosis is still an inference
until the corrected native run.

On Windows the selected-paste counter, final callback, history, selected-write
and append rollback cases all passed. The next real keyboard-paste check failed
after six cases and 78 assertions. GCOV records only the earlier direct paste
handler call and no native text-handler calls, confirming that this keyboard
attempt did not reach those handlers. Its actual foreground window and final
value were not printed in that attempt.

Windows distinguishes
[thread-local focus](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getfocus)
from the [desktop foreground window](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getforegroundwindow).
The fixture now retains its original public-focus assertion, activates the
shown editor through an ordinary native click, and asserts actual Windows
foreground ownership before restoring caret position 1 and injecting the
keyboard paste. User32 is explicitly linked. The original pasted-value and
caret assertions remain, with value, count, callback and focus diagnostics.
No production or capture implementation changes accompany these preconditions.

`receipts/native-mouse-macos-20261208/` retains the original native Cocoa
failure, successful captures, geometry, actual binary, raw LLVM profiles and
exact inputs in a 63-entry archive. Its SHA-256 is
`cc1933f17dc041d0f20b652bdeabe5346c54b4eaee7a4d632365e348e7a96bae`
(287,642 bytes). The paired Windows input failure is retained in
`receipts/native-input-windows-20261208/`, with a 52-entry archive SHA-256
`84a162b380326055d58f48caabacbf3f1c8adb3369d58629ab69b4b9764409e8`
(1,409,687 bytes). Both keep their partial coverage scope and per-tool
denominators.

The exact final precondition fixture passes **15 cases and 219 assertions**
plus all seven parser tests on wxGTK 3.2.4. Its 11 input identities are unchanged.
Production coverage remains 176/179 lines, 39/39 functions and 152/288 raw GCC
branch outcomes. `receipts/native-input-gtk-20261208/` retains the final run and
the preceding mouse-only diagnostic run, each with its own exact inputs and
binary. The 72-entry archive SHA-256 is
`f0afceebf3301345bc712011d50e9b96fc84cf32fb54d22ee259404f35542aaf`
(1,163,638 bytes). At this receipt stage the new Cocoa and Windows preconditions
required actual native execution; these GTK passes did not establish their outcome.

## Native modifier observations and checked keyboard gesture

Run **48197440048**, head `57f82d2cae27986e619e1264a6e7e6731ea906ae`
and merge checkout `f71c28246389c4b6cc54d89907fcbf3b4246747f`, executed
the preceding mouse and foreground preconditions. Both native SDKs passed
with wxWidgets 3.2.12 assertions enabled. The complete production source
compiled on both platforms. Each fixture passed six cases, then failed the
unchanged keyboard-paste value assertion:

| Native platform | Actual keyboard-paste observation | Partial source coverage |
| --- | --- | --- |
| macOS Cocoa, AppleClang 17 | Pointer reaches the editor; `v` is inserted, producing `avb`, count `3/5`, caret 2 and one event | LLVM lines 161/206, functions 25/39, regions 81/105, branches 31/52 |
| Windows MSW, GCC 16.2 | Pointer, editor focus and foreground process match; value remains `ab`, count `2/5`, caret 1 and zero events | GCOV lines 139/179, functions 24/39, raw branch outcomes 131/304 |

The actual Windows foreground HWND already matched before the click, so a
foreground mismatch does not explain this attempt. The macOS observation
establishes native key delivery to the editor, but the combined simulator
gesture did not carry out the intended Command+V paste. Neither attempt reached
the later raster cases, and neither provides coverage of the following repair.

The pinned [common simulator](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/common/uiactioncmn.cpp)
posts modifier and character events back to back. Its `Char` return value does
not report underlying key-operation failures. The
[Cocoa implementation](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/osx/uiaction_osx.cpp)
ignores the key method's modifier argument and does not explicitly set Command
flags on the character event. The fixture now sends modifier down, pumps the
native event loop, and requires the actual held state before V down/up. It
checks V release, the still-held modifier, and final modifier release. A
nonthrowing cleanup guard attempts any unconfirmed key releases on failure.
The original pasted-value, count, caret and public-event checks remain.

`WXK_CONTROL` means Command on Cocoa and Control on other ports. Windows
[`DoKey`](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/msw/uiaction.cpp)
uses `keybd_event` and returns true unconditionally, so its return value alone
is not evidence that the operating system delivered input. The checked native
held state and final paste behavior remain the meaningful gates. At this
receipt stage the changes were verified on GTK below, with corrected Cocoa
and Windows execution still pending.

`receipts/native-modifier-ci-20261208/` retains both actual failed native runs,
SDK successes, exact previous source inputs, executables, raw profiles and
exports in a 93-entry archive. Its SHA-256 is
`1558c186aec7ad0460045a70a944b0f38f294eda13505fbd411328812562e456`
(1,630,130 bytes). Both original GitHub artifact ZIP digests were verified.

## Native change suppression verified with a restored-source control

The post-write reconciliation repair introduced a duplicate GTK keyboard-paste
notification relative to the earlier repaired composite. During an active
keypress the [GTK text-change callback](https://github.com/wxWidgets/wxWidgets/blob/v3.2.4/src/gtk/textentry.cpp)
can mark a notification pending instead of dispatching a wx event immediately.
The wx event blocker therefore cannot consume it while the native write runs.
The manual final notification is followed by a second notification from GTK's
keypress completion callback.

The production boundary now also uses the public
[`ForwardEnableTextChangedEvents`](https://github.com/wxWidgets/wxWidgets/blob/v3.0.0/include/wx/textentry.h)
API, which was already available in wxWidgets 3.0.0 and 3.0.5.1. A noncopyable
scoped guard disables native text-change delivery before each native write and
restores it while the existing wx event blocker is still alive. Both guards
have ended before normalization and the public callback. The common nesting
counter preserves balanced suppression; GTK blocks its buffer callback before
it can set the pending flag. The existing wx blocker remains for explicit and
port-specific notifications. Native value, selection, caret and undo operations
are unchanged. This does not raise the production API baseline to wxWidgets 3.2.

The final fixture checks exactly one public event and one parent event for the
real keyboard-paste gesture, together with the accepted value, counter, caret
and last callback value. Genuine wxGTK 3.2.4 executions give this paired result:

| Production input with the same final fixture | Actual result |
| --- | --- |
| Scoped native suppression, source 037 | 15 cases, 226 assertions and seven parser tests pass; one public and one parent paste event |
| Exact previous production CPP restored, source 038 | Fails the one-event predicate after six completed cases and 99 assertions; two public and two parent events, with value `aWXYb`, count `5/5` and caret 4 still correct |

All other ten input hashes are identical across the pair, and the positive
inputs are rechecked unchanged after the negative control. Earlier diagnostic
runs 034, 035 and 036 also reproduce two, one and two callbacks respectively;
they remain separate from the final fixture's result.

The final production SHA-256 is
`31acf5c7762074f500cb1496af9999b3f2cacf09f43cb7919b6a677d3e098293`.
GCC 13.3 reports **184/187 executable lines, 41/41 functions and 154/292 raw
branch outcomes** for that actual passing source. These raw branch counts are
not combined with the earlier LLVM denominator. The result retains the native
typing, rollback/history, selected write/append, focus, rendered hint and owner
lifetime checks after notification delivery is restored.

`receipts/native-events-gtk-20261208/` contains the final result and control
summaries. Its 177-entry archive preserves all five complete inputs, binaries,
logs, screenshots and raw coverage artifacts. Archive SHA-256:
`b260ccc301945b46560b3aa77045aed27385932834a6fb216570ffc09120f245`
(2,894,616 bytes). A separate 35-entry public-source review archive records the
API's older-version availability, GTK/MSW/Cocoa notification implementations
and native keyboard simulator/state APIs. The exact new production and fixture
required actual Windows and macOS runs at this receipt stage.

## Native Cocoa pass and active Windows message loop

Run **48202003750** executes the notification guard and phased keyboard gesture
at head `24dd0a1046083e6b5639f2970fd0473dd51f2521`, merge checkout
`db94e52c1cc152bc21d51a827dfbc2d8d0c2ba0f`. All 11 input hashes, actual
binaries and coverage artifacts match their recorded identities:

| Native platform | Actual fixture outcome | Source coverage |
| --- | --- | --- |
| Linux wxGTK 3.2.4, GCC 13.3 | Pass: 15 cases, 226 assertions and seven parser tests | GCOV lines 184/187, functions 41/41, raw branch outcomes 154/292 |
| macOS wxCocoa 3.2.12, AppleClang 17 | Pass: 15 cases, 302 assertions and seven parser tests | LLVM lines 209/215, functions 41/41, regions 102/108, branches 40/52 |
| Windows wxMSW 3.2.12, GCC 16.2 | Fails keyboard paste after six cases and 91 assertions; seven parser tests pass | Partial GCOV lines 147/187, functions 26/41, raw branch outcomes 133/308 |

The actual Cocoa run observes the native modifier held and released, then the
correct paste value `aWXYb`, counter `5/5`, caret 4 and exactly one public and
parent event. All four own-window captures pass their geometry and raster
checks. The hint receives one genuine mouse-down, focuses the editor and hides;
Tab traversal, explicit hint newlines and queued-owner cleanup also pass.

Windows observes the held and released modifier and correct foreground/editor
focus, but still has `ab`, caret 1 and zero paste events. Source review identifies
a fixture dispatch defect. When no loop is active,
[`wxAppConsoleBase::Yield`](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/common/appbase.cpp)
creates a temporary loop without activating it. The
[MSW loop's DoYieldFor](https://github.com/wxWidgets/wxWidgets/blob/v3.2.12/src/msw/evtloop.cpp)
sees queued input and calls `wxTheApp->Dispatch`, which returns false with no
active loop. OS key state can therefore change while the fixture never
dispatches the queued key, character and paste messages. The fixture had called
wxEntryStart and CallOnInit without running or activating a GUI event loop.

The fixture now owns a `wxGUIEventLoop` and `wxEventLoopActivator` for the GUI
test scope and asserts that the loop is active. Frame destruction and the
queued-callback cleanup pump happen while it remains active; the activator and
loop are destroyed before wxEntryCleanup. Production code, input injection,
the pump implementation and all existing semantic and rendered-pixel gates
remain unchanged. The corrected fixture passes actual GTK **15 cases and 227
assertions**, plus seven parser tests, with the same production coverage.
At this stage its actual Windows and macOS execution was the next validation
gate. The current result above records those subsequent complete native passes.

`receipts/native-loop-ci-20261208/` retains the genuine Linux/Cocoa passes,
Windows failure, exact inputs, executables, raster images, raw profiles,
SDK evidence and reviewed primary message-loop sources. Its 141-entry archive
SHA-256 is `eefe7afa9b428ab6d21a09ca1beb0e3233f25d46d783f0fdd3b8ee75a3491fda`
(2,296,064 bytes). `receipts/active-loop-gtk-20261208/` retains the corrected
GTK fixture in a 39-entry archive with SHA-256
`8d9789bd2b7d3b0a2302be64dfdeb399ee2d206bf1884a8b0037274dc997e3aa`
(595,728 bytes). Neither a failed native run nor the preceding fixture's pass
is relabeled as complete execution of the new fixture on Windows or macOS.

## Recorded GTK result, December 8, 2026

`receipts/gtk-20261208/RESULT.json` records a native Linux wxGTK 3.2.4 run with
`wx_debug_level=1`: **14 cases, 183 assertions, exit 0**. Production source,
fixture and runner hashes are unchanged across execution. The binary SHA-256
is `348f42f62e0aa272f407a8a7cb965224b04752cb53a3463d817acec2950da6ae`.

The repaired source has 164 of 167 emitted lines and all 38 emitted functions
executed. Raw compiler branch outcomes are 148 of 280, including compiler
exception paths. These figures are not a claim of complete branch coverage or
of the frozen original suite passing. The remaining unexecuted source lines
are the defensive foreign-event branches.

`native-evidence.tar.gz` contains the exact source and fixture inputs, binary,
build and execution logs, CMake cache, raw coverage notes/profiles, GCOV JSON,
real raster images and a 25-entry SHA-256 manifest. Its SHA-256 is
`cda29988cb2ff648773067c67ff9448cbff422360ca0257b519cd7aa5cd769c2`
(563,907 bytes). Human-readable result and native log copies, plus the three
rendered hint images, are beside it.

### Negative controls and development receipts

Three isolated complete-source variants were compiled and executed against the
same fixture. Each failed at its intended condition:

| Variant | Observed failure |
| --- | --- |
| Restore `%d` for the length argument | `wxArgNormalizer` rejected the `size_t` format during construction. |
| Ignore selected text when computing remaining capacity | `selected text frees capacity for paste` failed. |
| Move the rejected setter's caret to zero | `rollback caret at end after SetValue returns` failed. |

`mutation-controls.json` records exact replacements, source hashes, failed
predicate transcripts and CTest runner exits. `mutation-controls.tar.gz`
contains the three independent source trees, binaries, build and native logs,
raw profiles and a 70-entry manifest. Its SHA-256 is
`deff13fffddc6b21d4f47c4e036bfb636424e8ca0274c55f40d0c143a15eff0d`
(1,655,723 bytes). `mutation-positive-integrity.json` independently rechecks all
25 original passing-artifact identities after these controls. None changed;
no mutant profile contributes to the reported repaired-source coverage.

The earlier candidate sources, build and native transcripts, raster captures
and result identities are retained in `diagnostic-attempts.tar.gz` with a
467-entry manifest. Its SHA-256 is
`2b58d3cc19e2d75a53485145a1ad691921b28101148be28cbe78a8bd081c983a`
(509,385 bytes). Candidate binaries are not duplicated in that diagnostic
archive. Candidate 018 includes both the stale wxScreenDC raster and an
independent FFmpeg X11 capture showing the rendered hint. Candidate 020 records
the failed keyboard navigation check before the hint page was added reliably
to the native tab chain. These partial and failed runs are not suite passes.

### Portable collector follow-up

`receipts/gtk-coverage-20261208/` records a fresh native run of the unchanged
production source and GUI fixture with the new collector: 14 GUI cases and
183 assertions pass, as do all seven parser-contract tests. GCC 13.3.0 and
`gcov-13` collected 164/167 unique lines, 164/167 emitted line records,
38/38 emitted functions and 148/280 raw branch outcomes. All eight source,
fixture and collector input identities remained unchanged. No Windows or
macOS coverage collection was executed for this receipt.

Its `native-evidence.tar.gz` retains the full inputs, binary, logs, raster
images, raw profiles and export, with a 31-entry SHA-256 manifest. Archive
SHA-256: `ed5499cf075d24084ae0c6d213c852a5e729cc7dcb60caf9ff255f058586778d`
(574,225 bytes). The earlier native receipt remains unchanged.

These historical Linux runs alone provide no Windows or macOS evidence; the
subsequent current result above records their separate actual native execution.
The earlier Wine diagnostics are not counted as Windows operating-system coverage. This
focused test also does not establish a full Orca-Flashforge application build,
native clipboard-open failure, accessibility behavior or every inherited
`wxTextCtrl` API beyond the explicitly forwarded methods and audited callers.
