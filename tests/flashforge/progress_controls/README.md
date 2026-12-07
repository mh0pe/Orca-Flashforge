# Original progress-control characterization

This preparation targets the complete, unchanged `ProgressBar.cpp` and its
original `ProgressBar.hpp` at fork commit
`c45cc8216c184574c36873314ae7caea67c7a1ad`. Both files are genuine modified
custom-code candidates and were unmeasured when this suite was prepared.
The first native attempt compiled and linked the unchanged original source, then
failed the first constructor-radius assertion before completing any case. That
run did not log the actual radius and earns no accepted coverage. Its complete
failure archive and the preceding preparation remain preserved.

This correction awaits a fresh native run. Its default `linux_gtk` profile
selects all twelve positive cases and 30 of the 31 retained control definitions.
One control remains explicitly `UNEXECUTED` and uncredited because it violates a
native pre-widget creation requirement. A successful selected-profile run still
reports `full_fixture_complete: false` and preserves every original source/body
obligation and raw branch denominator.

## Exercised behavior

Twelve ordered scenarios cover:

1. Native ownership, identities, constructor height floor, range, number
   visibility, and the original external font object.
2. Appearance setters and custom disabled-mode idempotence. The original
   foreground-named setter updates the background, and the background-named
   setter updates the fill. These existing semantics are characterized.
3. Negative progress inputs, reenabling, reset and the distinction between a
   stored value above the range and its later rendering clamp.
4. Accepted, rejected, exact-boundary and bounded negative vertical offsets;
   native minimum-size constraints; current height and the separate
   `m_miniHeight` field.
5. Real memory rendering for zero, partial, full and lazily clamped progress.
6. Custom disabled fill independent of the native window's enabled state.
7. Vertical insets on both background and foreground while preserving the
   untouched top and bottom margins.
8. Rounded minimum width for small nonzero progress in enabled and disabled
   modes, with zero progress remaining zero.
9. Number-dependent bar width and exact percentage text in the right gutter,
   including both single-digit and multiple-digit source paths.
10. Disabled text using the original external font and number visibility.
11. The real bound paint event invoking the original renderer, observed through
    its progress clamp and computed public state.
12. Parent-owned destruction of both native controls.

The fixture calls the original protected `render(wxDC&)` using ordinary derived
class access. It supplies a genuine `wxMemoryDC` and retains the resulting PNG.
The renderer, drawing calls, native sizes, fonts and window events are intact.
No screen pixels are read, and no target implementation is copied into the
fixture.

Text references use literal expected strings drawn by a separate genuine native
DC at the required position with the required font and foreground color. The
entire right gutter is compared, and each reference must contain visible ink.
These comparisons characterize exact text and placement for the recorded
runtime. They are not independent implementations of wxWidgets font rendering.

## Dependency boundary

The only supplied application collaborator is the static storage definition
`Label::Head_12`. The fixture assigns a valid native `wxFont` after initializing
the real wx application. It retains the genuine `Label.hpp` declaration and
replaces no `Label` method. Font selection, font resource loading and `Label.cpp`
receive no execution credit.

The positive original translation unit and fixture are instrumented with GCC
coverage and atomic profile updates. The font storage unit and every control
binary are uninstrumented. Original headers, dependency identities, compile and
link commands, source snapshots, object files, binaries, raw counters, native
images and logs remain hash-bound evidence.

## Exact controls

There are 31 unique, complete-source edits: 28 injected faults and three explicitly
labeled policy alternatives. They probe height/range initialization, disable and
progress transitions, layout boundaries, clamping, palette choices, vertical
margins, rounded-width rules, text reservation, text values/fonts/placement and
the bound paint call.

Each selected control must exit with its declared assertion after its declared completed
scenario prefix. An unrelated assertion, framework error, crash, timeout, missing
log, surviving control or changed original profile is a failure. All expected
assertions and prefixes are fixed before native execution.

### Native constructor callback and pending control

The retained official wxWidgets 3.2.4 sources show that `wxWindowGTK::Create`
calls `wxWindowBase::CreateBase` before allocating `m_widget`. `CreateBase` calls
the virtual `SetMinSize(size)` for these explicitly sized child windows. The
original `ProgressBar::SetMinSize` therefore replaces the earlier constructor
radius with `m_miniHeight / 2.4`. The fixture now requires precisely `40.0/2.4`
and `14.0/2.4` after creation and logs both actual native states before any
constructor assertion. This is a source-supported correction pending native
confirmation, not a reconstruction of an unlogged value from the failed run.

`minimum_size_rejects_exact_height_floor` now has its exact failure in the
constructor scenario: rejecting the native creation callback for height fourteen
leaves the earlier radius seven instead of fourteen divided by 2.4. Its completed
case prefix is therefore zero. All other selected assertion/prefix contracts
remain unchanged.

`minimum_size_changes_current_geometry_instead_of_constraint` remains in the
original registry. Its replacement `SetSize` call occurs during native creation,
before `m_widget` exists, whereas GTK `DoSetSize` begins by checking that widget.
The `linux_gtk` profile records this control as `UNEXECUTED`, with no semantic
rejection or coverage credit. Its intended later constraint-versus-geometry
obligation remains pending. No framework assertion is reclassified as a product
assertion. The `full_unvalidated` profile retains selection of all 31 definitions
for future diagnosis and continues to reject framework failures.

The three policy alternatives concern the foreground-named setter's destination,
whether a negative progress request retains custom disabled mode, and the
twenty-pixel number reservation. They characterize differences from the existing
implementation without claiming those alternatives are intrinsically invalid.

## Inventory and gaps

The source-only Clang inventory records 18 handwritten bodies in the original
translation unit and the inline `SetHeight` body in its header. The
`BEGIN_EVENT_TABLE` invocation generates both `GetEventTable` and
`GetEventHashTable` definitions. Their distinct symbols share an original
invocation span, so inventory deduplication preserves semantic identity as well
as source location. Both generated obligations are retained separately, and raw
compiler records are never filtered to remove them.

The inactive Windows memory-DC/GCDC branch is preserved as a lexical obligation,
without a Windows SDK parse or execution claim. The default constructor is
declared but has no definition in the original translation unit; no implementation
or execution is invented.

The fixture uses valid native parents and positive range maxima. Null native
owners, nonpositive maxima that can produce invalid drawing geometry, and offset
values whose doubling overflows signed `int` remain unforced and unexcluded.
All raw compiler exception alternatives remain included.

Source parsing retains the original header warning that `DoSetSize` overrides a
virtual method without an `override` marker. Production source is unchanged and
the warning is not suppressed. All original and fixture units and all 31 control
variants parse without errors. Their complete mutated source bytes remain
unchanged by this correction; only the one exact failure expectation changes.

The source inventory is limited to this Linux configuration. It does not
establish full-application or cross-platform completeness. Missing compiler
emissions are unavailable denominators, not a successful empty 100 percent.

## Native execution

The parent must use the official Colab CLI and a fresh component build directory:

```sh
xvfb-run -a --server-args="-screen 0 1280x1024x24 -nolisten tcp" \
  python3 tests/flashforge/progress_controls/run.py \
  --profile linux_gtk \
  --build-dir build/colab-progress_controls --cxx g++ --gcov gcov
```

The runner requires the real GUI runtime even though its primary raster oracle
uses memory DCs. The parent manages strict shared-assessor registration and the
fixed Colab component profile separately. The development-only `--skip-mutations`
flag leaves verification incomplete.

Before accepting selected-profile coverage, require all twelve positive scenarios,
all 30 selected exact controls, the explicit pending control record, no framework
errors, valid raw counts and unchanged retained source,
fixture and original profile hashes. Native text metrics, clipping, zero-width
rounded drawing, native minimum-size behavior and original paint dispatch still
need execution. A source-only parse establishes none of those outcomes.
