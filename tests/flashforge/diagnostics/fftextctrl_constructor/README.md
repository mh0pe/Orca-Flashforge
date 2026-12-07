# FFTextCtrl constructor diagnostic

This is a preparation for one focused native observation. It is outside the
accepted coverage suites and has no native result yet. It does not register
`text_controls` with the assessor or the shared Colab component dispatcher.

The complete original `FFTextCtrl.cpp`, `Label.cpp`, `StaticBox.cpp`,
`StateHandler.cpp` and `StateColor.cpp` compile against genuine wxGTK and the
original application PCH. There is no replacement for a target method,
constructor, wx control, static font variable or application header. No source
is instrumented. No test cases, assertions, mutations or source coverage can
be credited from this diagnostic.

## Concrete source question

Original FFTextCtrl constructs `new Label(this, "0/150")`. Original Label
delegates to wxStaticText. In the reviewed stock wxGTK 3.2.4 source,
wxStaticText calls its parent's `DoAddChild`, which reaches `AddChildGTK`.
That method requires the parent's `m_wxwindow` client area, asserts that it
exists, and then dereferences its wxPizza representation. The native
wxTextCtrl constructor creates a GtkTextView/GtkScrolledWindow or GtkEntry
without creating that wx client area.

This is a source-supported prediction, not an observed constructor failure.
The reviewed draw bridge also requires `m_wxwindow`, so direct calls to the
private OnPaint handler would not establish native hint rendering.

The original repository names a dependency fork without an immutable
`GIT_TAG`. Its CMake profile defaults to GTK2 and wx debug level zero, while
the proposed diagnostic uses the same stock wxGTK 3.2.4 profile as the other
Colab observations. The repository's Flatpak override names `master`; its
local patch changes only `settings.cpp` dark-theme behavior. The current
dependency-fork commit `139e4f2a62a9d1c40bdcf36523d94a517b14ca79` retains
the same constructor chain, but is not proof of the wx bytes in any historical
production binary. The compact external source-chain review preserves these
limits and all exact primary-source identities.

## Planned execution

One binary runs in two separate processes, in this order:

1. `panel_label` initializes an actual wxApp, initializes the original public
   Label fonts through `Label::sysFont`, and constructs a genuine wxPanel with
   an original Label. It checks public parentage, a literal Unicode value,
   font validity and original parent-color behavior. It then requires an actual
   panel paint, shown Label and completed ordinary window destruction.
2. `fftextctrl` repeats the same app, font and hidden-parent setup and calls
   the unchanged FFTextCtrl constructor with the production multiline style.
   If it returns, public `SetMaxLength(150)` is called immediately before any
   event pumping or text edit. This does not initialize private state by a
   substitute and does not test the previously uninitialized state.

The assertion callback records the actual file, line, function, condition,
message, mode and stage, flushes the log, and exits the process with code 86.
It does not return into the predicted null dereference. Only the exact
`m_wxwindow` assertion in GTK `AddChildGTK`, after the target-construction
marker and with no contradictory diagnostic, is classified as observing the
predicted assertion. A signal, a timeout, another assertion and an unexpectedly
returning constructor have separate classifications. A failed environment
control prevents the target invocation.

The runner reports `diagnostic_complete` only when these bounded observations
and final integrity checks complete. This status does not mean a positive
coverage suite passed. `coverage_credit`, `verification_complete` and
`eligible_for_rebase` remain false, and all credited counts remain zero.

## Genuine build and input boundary

Use an independently reviewed overlay at this exact path in a full checkout of
`c45cc8216c184574c36873314ae7caea67c7a1ad`. The sparse author worktree is for
source preparation only. The runtime needs the actual original source tree.
`inputs.json` binds all ten target source/header files, the original PCH and
every fixture/helper/build-header input. The runner checks production against
the frozen Git commit before and after the observation.

The retained 595-byte CMake version header is reused from
`tests/flashforge/ffutils/inputs/libslic3r_version.h`, with its unchanged origin
receipt. Its SHA-256 is
`45bcb9fba6aa95bc764bddea6738ba05cd5823b11e8f88401a15b7b88baa276b`.
The compiler uses a byte-identical copy at
`generated-input/libslic3r/libslic3r_version.h`; both original relative include
spellings must resolve to it. This is a genuine generated job input, not an SDK
file or a new set of invented macros.

The source-derived package proposal is in `packages.json`. Actual native
compilation and linkage have not established its closure. The runner obtains
wx flags from the actual `wx-config`, admits version 3.2.4, obtains real GTK3
include flags from pkg-config, and uses the application dynamic Boost.Log
definition with real Boost.Log and Boost.Thread libraries. It records the
compiler/backend, configuration tools, display tools, complete `-MD` compiler
dependency paths, linker file traces and loaded shared-library identities.
Whole-source function/data sections and linker garbage collection retain the
limited constructor path without inventing `resources_dir` or initializing
application font resources. Complete linker diagnostics are preserved.

An explicitly owned fresh Colab work root and Xvfb display are required. The
root operator may run the reviewed diagnostic after independent review:

```sh
xvfb-run -a --server-args='-screen 0 1280x1024x24 -nolisten tcp' \
  python3 tests/flashforge/diagnostics/fftextctrl_constructor/run.py \
  --job-work-root /content/OWNED_WORK \
  --build-dir /content/OWNED_WORK/Orca-Flashforge/build/fftextctrl-constructor-001
```

The values above are placeholders for the concrete owned work root. The
author has not created, accessed or launched a remote runtime. The runner
refuses an existing output directory and retains all compilation and process
logs, input copies, dependency identities, original source copies, objects,
binary and final result. Source, input, binary and dependency identities are
rechecked after execution. No credential, authentication-cookie or complete
environment dump is recorded.

## Deferred obligations

All original methods and their branches remain unmeasured. In particular, this
does not test max-length boundaries, the empty initial rollback history,
setter byte counts versus event string-unit counts, clipboard ownership or
paste truncation, selected replacement, caret movement, real hint paint,
negative limits, construction before public SetMaxLength, failed clipboard
Open, Windows or macOS. The broader scenarios in the feasibility review are
deferred until the genuine constructor/backend boundary is established.

The source-only fixture parse, Python result-classifier checks and archive
integrity checks are preparation evidence. They produce no object, executable,
runtime result or coverage counters.
