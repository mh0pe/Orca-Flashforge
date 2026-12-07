# Original FlashForge toggle-control characterization

This suite targets the unchanged `FFToggleButton.cpp` and `FFToggleButton.hpp`
from commit `c45cc8216c184574c36873314ae7caea67c7a1ad`. It compiles the complete
original translation unit and the fixture against real wxGTK. No production
collaborator, target body, private member, GUI model, include overlay or dead
section replacement is used in the positive build.

Source preparation alone establishes no runtime coverage. The native result
must come from the actual compiled executable, retained GCC profiles and all
specified rejection controls. This component does not establish whole-fork
coverage or authorize a rebase.

## Behavioral assertions

The fixture contains ten ordered scenarios:

1. Both constructors forward parent and identity, preserve the Unicode text
   label and bitmap geometry, use a borderless style, and copy the parent
   background. The text control starts with its normal foreground; the bitmap
   control initially has no normal bitmap.
2. All six color setters defer visible changes until a later state refresh.
3. All six bitmap setters defer visible changes. Real opaque bitmaps are
   installed before showing the frame, and both widgets are actually shown.
4. All four unselected text mouse handlers execute, prioritize press over hover,
   clear press and hover on leave, and propagate their constructed events.
5. The selected text states and both values of `SetValue` refresh color while
   preserving the current mouse flags.
6. The text toggle handler refreshes from the actual native value and preserves
   the command payload while propagating the event.
7. The corresponding four unselected bitmap mouse handlers and state priorities
   execute on the real widget.
8. Selected bitmap states and both values of `SetValue` execute. The selected
   press path uses `m_selectBitmap`, as the original source currently does.
9. The bitmap toggle handler refreshes from the actual native value and
   propagates the command payload.
10. Destroying the actual parent frame releases both native controls, expires
    all three `wxWeakRef` objects, and delivers each destruction event.

The mouse helper constructs actual `wxMouseEvent` objects and calls the real
control event handler. It explicitly requests parent propagation because mouse
events do not propagate by default. A real handler on the actual parent counts
only events with the fixture timestamp. This observes the original lambdas'
`e.Skip()` behavior without replacing or directly calling those lambdas.

For toggle events the fixture uses the public, qualified
`wxToggleButton::SetValue` as setup, then dispatches a command event whose integer
payload deliberately differs from the actual native value. This isolates the
bound handler's refresh behavior and demonstrates that it reads `GetValue()`.
It does not mutate private flags or emulate the target implementation.

Bitmaps are opaque, real 13 by 9 `wxBitmap` objects. The public getter is checked
for validity, dimensions, and colors at opposite corners. These checks observe
the chosen bitmap, not the final GTK theme rendering pixels.

## Source obligations and branch limits

`inventory.py` independently parses the original translation unit with actual
wx headers and records 28 explicit definitions in the `.cpp`, including ten
bound lambdas, and the two inline destructors in the `.hpp`. It records original
source hashes, definition/body extents, USRs, mangled names where available,
parser diagnostics and the active compilation configuration.

The Linux source inventory is not a complete source inventory of every platform
or every template instantiation. Runtime joins distinguish exact symbols from
source-span candidates and missing compiler emissions. A missing record or an
empty denominator never becomes coverage credit.

The two false `if (parent)` edges remain visible in the raw branch report.
`wxToggleButton` and `wxBitmapToggleButton` require valid native parents in this
application. Passing a null parent to create an artificial state is outside the
fixture. GCC exception edges and every other uncovered branch remain included.
No branch exclusions are applied.

The profile does not establish physical pointer hardware delivery, keyboard or
IME input, rendered theme pixel equivalence, macOS or Windows behavior, complete
application startup, or all custom code in the fork.

## Native execution

The requested execution environment is the official Colab CLI. The parent task
owns authentication, runtime provisioning, upload and execution. This package
does not handle credentials or change global transport state.

Inside the authenticated Linux Colab runtime, with the frozen repository and
actual wxWidgets, GCC, gcov, Xvfb and xauth installed:

```sh
xvfb-run -a -s '-screen 0 1280x1024x24' python3 tests/flashforge/toggle_controls/run.py
```

The default result directory is `build/toggle-controls-characterization`. It
must be absent or empty; the runner refuses to overwrite retained evidence.
Use `--build-dir` for a different fresh location. `--deps-prefix` accepts an
extracted real wxWidgets SDK; the default uses the actual `wx-config`.

The runner validates the original source against the pinned Git commit, checks
the independent inventory and all original source dependencies, compiles the
original TU and fixture with GCC coverage, runs the real GUI binary, and reads
raw gcov JSON with branch counts. It retains source and fixture snapshots,
compile/link commands, dependency records, objects, executed binaries, logs,
`.gcno`, `.gcda`, `.gcov.json.gz` and their hashes. Actual compiler, coverage
runtime, Xvfb tools and shared libraries are recorded as external environment
identities. These external files are not a hermetic retained SDK.

## Exact rejection controls

`controls.py` defines 22 variants. Each changes exactly one unique textual
anchor within a uniquely identified original top-level definition and retains
the complete resulting original-source translation unit. Variants cover
constructor refresh, deferred setter behavior, both `SetValue` overrides,
every bound mouse/toggle lambda, state selection and propagation.

Each variant uses a separate uninstrumented executable and must exit at its
specified exact assertion after its specified positive-scenario prefix. Its
complete source, executable and run log are retained with full paths and hashes.
A framework assertion, crash, timeout, compile failure, wrong assertion or wrong
scenario prefix is not accepted as a semantic rejection. Mutant coverage files
are forbidden, and all original profiles must retain their original hashes.

`use_configured_selected_press_bitmap` is explicitly a `policy_change`. The
fork stores `m_selectPressBitmap` but chooses `m_selectBitmap` on selected press.
Rejecting a change to that selection characterizes current behavior; it does
not establish that the alternative policy is defective.

The development flag `--skip-mutations` leaves `verification_complete` false.
No result with skipped controls is complete verification.

## Source-only preparation

Source preparation requires genuine Clang resource headers, the Python
`libclang` binding, and actual wx development headers. It does not compile,
link, launch a display, or execute native code:

```sh
python3 tests/flashforge/toggle_controls/inventory.py \
  --deps-prefix /absolute/path/to/extracted/wx/packages \
  --resource-dir /absolute/path/to/actual/clang/resources \
  --syntax-check-fixture
```

The prepared `source-obligations.json` binds the exact fixture syntax input.
If the fixture or inventory generator changes, regenerate it before freezing
the upload input. Positive run logs must contain all ten unique `CASE` names in
order followed by `PASS toggle_controls cases=10 assertions=N`. The strict
coverage assessor additionally verifies the retained artifacts and the exact
rejection schema. Reported success is limited to this component and configuration.
