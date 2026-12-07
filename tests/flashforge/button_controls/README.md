# Original Flashforge button controls

This suite prepares native characterization of the complete original
`src/slic3r/GUI/Widgets/FFButton.cpp` and `FFButton.hpp` from fork commit
`c45cc8216c184574c36873314ae7caea67c7a1ad`. It covers the public behavior of
`FFButton` and `FFPushButton` with real wxGTK objects. Production code is unchanged.

The complete fixture retains **43 independently inventoried explicit bodies**,
12 original scenarios and all 33 original exact controls. The default
**`linux-text-subset`** profile selects the first nine scenarios and the final
destruction scenario, for **10 cases and 29 applicable controls**. Its two icon
visual scenarios and four associated controls remain explicitly **UNEXECUTED**
and uncredited.

**A passed Linux subset is not a completed full fixture.** Its report always
states `execution_profile: "linux-text-subset"` and `full_fixture_complete: false`.
Preparation and source parsing provide no native coverage credit. Native results
must come from a new verified execution and retained compiler data.

## Execution profiles and pending obligations

The recorded wxGTK native `wxButton` backend does not route its ordinary draw
through `wxEVT_PAINT`. Consequently, the original `FFPushButton::OnPaint` cannot
be exercised by ordinary native painting in this profile. Calling `OnPaint`
directly or inventing a paint event would not establish its production behavior
and is not used.

Both original icon scenarios remain compiled in the fixture and available through
explicit `--profile full` selection. The full profile retains all twelve cases
and 33 controls for a later suitable, independently validated backend. The present
Cairo/X11 capture adapter does not itself establish other backend support.

Pending Linux scenarios are:

- `icon_handlers_select_real_bitmaps_and_retain_press_on_leave`
- `icon_native_disable_and_focus_handlers_keep_expected_bitmap`

Pending Linux controls are:

- `icon_press_paints_hover_bitmap`
- `clear_icon_press_on_leave`
- `icon_disabled_paints_normal_bitmap`
- `icon_focus_stops_parent_propagation`

Each pending report record uses `status: "UNEXECUTED"`, `coverage_credit: false`
and `excluded_from_source_or_branch_denominator: false`. All original files,
function bodies and compiler branch alternatives remain in the denominator.
The original icon constructor's asset requests and parent-owned lifetime still
execute in the selected ten-case profile.

`verification_complete` and `selected_profile_complete` mean that the selected
cases and applicable controls passed. They do not override the separate false
`full_fixture_complete` flag. The runner and every control require a matching
native `PROFILE` marker, so silently running a different selection is rejected.

## Scope and collaborator

The positive build compiles the whole original translation unit at its original
path. The original header supplies all six inline icon-button input/focus handlers
and both destructors. Seven text-button lambdas remain the original bound event
handlers. There are no target-body copies, mocked windows, substitute wx headers,
private-access changes, application method replacements or dead-section removal.

The only production collaborator is `create_scaled_bitmap`, using the exact
nine-argument declaration from the original `wxExtensions.hpp`. `icons.cpp`
records each resource name, owner, size and option before returning an opaque
14 by 14 real wxBitmap. Four distinct RGB fills identify the requested assets
in the retained full-fixture icon pixel assertions, which remain unexecuted in
the Linux subset. This boundary does not test application
asset loading, image files, SVG conversion or scaling policy.

`prelude.hpp` supplies standard library prerequisites and the actual
`<wx/dcclient.h>` header. The original application's
`src/slic3r/pchheader.hpp` includes that same wx header. The standalone original
`FFButton.hpp` otherwise uses `wxPaintDC` before it has been declared. The prelude
does not replace any declaration or change the original include graph afterward.

## Behavior scenarios

This table describes all twelve retained original scenarios. The two icon visual
rows are pending in the default Linux subset; every other row is selected.

| Scenario | Public observation |
| --- | --- |
| Construction | Parent, id, Unicode label, border style, copied background, enabled state, icon size limits and all four icon requests |
| Label overloads | Stored text, default DIP padding, explicit pixel padding and both sides of minimum-size clamps |
| Native painting | Shown frame, text/background/border pixels, empty labels, rounded corners and borderless rectangles |
| Text input | Hover/press priority, release, leave clearing both flags and propagation to the actual parent |
| Enabled states | Native Enable return values, repeated enable calls, independent soft enable and disabled color priority |
| Uniform colors | Font, border and background replacement in normal, hover, press and soft-disabled states |
| Border width | Zero removing the outline and a wider outline changing sampled pixels |
| Queued commands | Release without preceding press, asynchronous delivery, original event id/object and soft-disabled release behavior |
| Text focus/erase | Bound handlers preserving events for parent propagation |
| Icon input | Normal, hover and press bitmaps, press priority, retained press on leave, and release restoring hover or normal |
| Icon disable/focus | Disabled bitmap, re-enable, focus handlers, and no further asset requests |
| Lifetime | Real parent destruction clears weak references and delivers destruction events for all four controls |

Constructed wx mouse/focus/erase events are explicitly marked and request
propagation. A real parent receives them only after the original handler calls
`Skip`. These tests establish event dispatch and handler behavior, not physical
pointer, keyboard, accessibility, IME or operating-system input delivery.

Screen images come from `wxScreenDC` to `wxMemoryDC` blits of shown windows.
Before the blit, the fixture validates the real native Cairo context and target,
flushes that target and marks its external pixels dirty. This reviewed cache
notification prevents stale X11 pixels without changing target rendering,
replaying state events, changing metric lifetime or weakening any pixel oracle.
Each captured image is retained as PNG. Opaque background and border regions
require exact RGB equality. Text requires at least twelve pixels within three
RGB levels of the chosen font color inside the control's interior. The fixture
uses an explicit 24-point bold Swiss-family font and tests colors, not an exact
font raster or glyph shape. The display, GTK renderer and available fonts must
still be compatible with the recorded X11 profile. A different rendering result
is a failing or incomplete run, never silently accepted coverage.

## Exact controls

`controls.py` contains 31 injected faults and two explicit policy alternatives.
The faults cover icon request arguments, labels, minimum sizing, every individual
color setter, all three uniform color setters, pressed-state maintenance,
propagation, soft enable, border width, queued command delivery and identity, and
icon paint selection. The alternatives suppress release while soft-disabled or
clear icon-button press on leave. Both intentionally differ from current source
behavior; rejecting them does not prove that the alternative design is wrong.

Each variant makes one unique edit within one original function definition and
retains the entire resulting translation unit. Its exact expected assertion and
the number of completed scenarios are specified in advance. A successful
verification requires every variant to exit at that assertion after exactly the
expected scenario prefix. Crashes, native assertions, GTK critical messages,
timeouts, compilation errors, surviving controls and unrelated failed assertions
do not count as rejection evidence.

Applicable variants compile without coverage instrumentation in separate directories.
Their screenshot directories are also separate. The runner rejects any mutant
coverage files and verifies that every original profile remains unchanged after
all applicable variants. The other four remain preserved source-only obligations,
never successful rejections. `--skip-mutations` is for development only and leaves
both `verification_complete` and `selected_profile_complete` false.

## Inventory and unresolved bodies

`inventory.py` uses libclang independently of GCC counters to enumerate active
explicit bodies in the unchanged original files. The retained wxWidgets 3.2.4
headers are genuine Ubuntu package contents. The initial Linux/C++17 inventory
has 35 bodies in the `.cpp`, including seven lambdas, and eight in the header.
Both fixture translation units also passed source-only parsing.
The fresh Cairo preparation uses fifteen genuine Cairo 1.18.0 headers in a
separate retained prefix. The original header preparation is unchanged. Native
builds use the installed Cairo `pkg-config` flags and require `-lcairo`.

`FFButton::updateState` is a private body with no call site in the original
translation unit. The tests do not invent a caller or alter access to execute it.
Its independently recorded obligation remains visible even if emitted counters
show zero. `FFPushButton::OnPaint` also remains inventoried and uncovered in the
Linux subset. Neither a missing nor an unexecuted compiler emission is removed
because a scenario is pending. The native null-parent guard is not forced because wx child controls
require a parent. A failed `wxGraphicsContext::Create` return is also not
manufactured. Raw branch reporting retains every GCC alternative, including
exception edges. No empty denominator or missing emission is reported as 100%.

This profile does not establish other platform backends, uninstantiated generated
methods, the complete application, actual asset contents or full-source coverage.
It does not authorize or qualify the upstream rebase by itself.

## Native execution and retained evidence

Use a new build directory in the parent-owned Colab environment:

```sh
xvfb-run -a --server-args="-screen 0 1280x1024x24 -nolisten tcp" \
  python3 tests/flashforge/button_controls/run.py \
  --profile linux-text-subset \
  --build-dir build/colab-button_controls --cxx g++ --gcov gcov
```

The runner fixes the locale and GTK scaling, removes inherited GCOV path
redirection, sets the explicit `BUTTON_TEST_PROFILE` fixture environment value,
records Cairo/compiler/runtime identities, and fails on stale build
contents. Positive original objects and the fixture are instrumented. The asset
collaborator is uninstrumented. All target/dependency source bytes, fixture files,
commands, compile/link logs, positive and mutant executables/objects, screenshots,
raw GCC counters and JSON output are retained and hashed.

The result includes independent source-body observations and all raw branch
alternatives, together with the selected profile and all pending original
obligations. System dependencies recorded by hash are external identities, not
retained SDK payloads. Fonts, theme configuration and the complete operating
system are not snapshotted. Reproduction requires compatible dependencies and a
new verified run. No token, display-authentication cookie or account credential
is captured.

The global assessor must require this suite's exact controls before accepting
native execution credit. The global Colab component configuration and final
integration are managed separately from this suite's preparation.
