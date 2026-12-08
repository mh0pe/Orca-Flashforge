# FFTextCtrl production regression

This suite compiles the current, complete production `FFTextCtrl.cpp` with real
native wxWidgets controls. It contains no replacement widget, production method,
private-member override or application-header stub. The earlier original-source
constructor and wxMSW diagnostic receipts remain unchanged under `diagnostics/`.
These repaired-source observations grant no retrospective coverage credit to
the frozen original source.

## Repair

FFTextCtrl is now a `wxPanel` containing a native editor, a counter and a separate
hint page. A native GTK text widget cannot own the original counter child or
the original custom paint handler. The composite keeps both existing callers'
text/value, size, color, font, visibility and `wxEVT_TEXT` behavior. Its public
text event carries the composite's object and ID once, after normalization and
counter synchronization. `ModelApiDialog.hpp` includes `Label.hpp` directly
instead of obtaining it transitively through the old FFTextCtrl header.

The limit defaults to 150, matching the original default counter. Counter and
edit enforcement consistently use `wxString::Length`, and the count is formatted
with `%zu`. Silent changes update rollback history and the counter without
emitting a text notification. Rejected values restore accepted history and
place the caret after the native write. Selected clipboard text frees capacity;
native `WriteText` handles caret positions, including platform newline behavior.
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
later. Linux additionally requires GTK3 development files, `pkg-config`,
`xvfb-run` and Openbox. The Linux runner owns a fresh Xvfb display and window
manager. Windows and macOS run the GUI fixture on their native desktop.

```sh
python3 tests/flashforge/text_controls_portable/run.py --build-dir /tmp/fftextctrl-native-new
```

Use a new output directory. CMake honors the normal `CXX`, generator and toolchain
configuration. Additional arguments can be passed with
`--cmake-arg=-DCMAKE_TOOLCHAIN_FILE=...` or
`--cmake-arg=-DwxWidgets_ROOT_DIR=...`. No coverage flags are added on Windows
or for non-GNU compilers. The recorded commands, source SHA-256 values, native
environment, binary SHA-256 and test transcript are written even for a failed
configure, build or native test.

The 14 cases cover initialization before the first setter, the existing caller
API patterns, public event identity and propagation, setter rejection, caret
rollback, silent history, selected paste, actual keyboard paste and typing,
Unicode, multiline native positions, full/empty/nontext/readonly clipboard
paths, native writes and clearing, raster-visible wrapping, click and Tab focus,
explicit hint newlines, reduced/zero/negative limits and owner destruction with
queued focus work. Every wx assertion terminates the process with exit 86.

On GTK3 the raster check reads the actual root window through GDK. An independent
X11 capture showed that `wxScreenDC`'s Cairo root surface retained stale pixels
in this environment after the controls had redrawn. The fixture therefore uses
fresh screen pixels, with the same text-row and image-change assertions.
Windows and macOS use their native `wxScreenDC` implementation. The test never
substitutes logical visibility or an offscreen redraw for rendered pixels.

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

Native Windows and macOS execution remains a separate validation obligation.
This Linux run provides no evidence of either operating system, and the earlier
Wine diagnostics are not counted as Windows operating-system coverage. This
focused test also does not establish a full Orca-Flashforge application build,
native clipboard-open failure, accessibility behavior or every inherited
`wxTextCtrl` API beyond the explicitly forwarded methods and audited callers.
