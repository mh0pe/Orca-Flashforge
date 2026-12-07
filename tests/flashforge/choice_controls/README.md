## Linux execution scope

The default `linux-native-bitmap-subset` profile selects nine original scenarios and nineteen exact controls. It tests public FFCheckBox and RadioBox bitmap, value, layout, rescale and event behavior, plus native parent destruction. The full twelve-scenario fixture remains selectable with `--profile full`.

Native GTK toggle buttons do not provide an ordinary `wxPaintEvent` bridge. The three original RadioButton visual scenarios and eight associated controls therefore remain **UNEXECUTED** in this Linux profile. They require a validated native paint backend. All four original files, all twenty-two active body obligations and every raw emitted branch remain in the coverage denominator. No source or branch is excluded. `verification_complete` refers to the selected profile; `full_fixture_complete` remains false for this subset.

This profile has passed source preparation only. Native execution and exact controls must still pass before measurement credit is accepted. The previously frozen full-profile input package remains unchanged as historical preparation.

# Original checkbox and radio controls

This suite prepares characterization of four complete original files from fork
commit `c45cc8216c184574c36873314ae7caea67c7a1ad`:

- `src/slic3r/GUI/Widgets/FFCheckBox.cpp` and `FFCheckBox.hpp`
- `src/slic3r/GUI/Widgets/RadioBox.cpp` and `RadioBox.hpp`

The classes are `FFCheckBox`, `Slic3r::GUI::RadioBox`, and
`Slic3r::GUI::RadioButton`. Both original translation units compile at their
original paths. The source-only preparation has **12 scenarios**, **27 exact
controls**, and an independent inventory of **22 active explicit bodies**.
Preparation, inventories and successful syntax parsing supply no runtime
coverage credit.

## Native and asset boundaries

The controls, wx event dispatch, parent/child ownership, native bitmap storage,
screen captures and wx image objects are real. The fixture uses public methods,
constructed native events and public bitmap getters. It does not change target
access controls, recreate target bodies or replace widget implementations.

The sole external asset collaborator supplies three existing `ScalableBitmap`
definitions: its parameterized constructor, `GetBmpSize`, and `msw_rescale`.
The original class declaration, inline `bmp()` accessors and destructor remain
in use. These collaborator definitions initialize their own original class
fields and return actual opaque wxBitmap payloads. Target private data is never
exposed or changed by the fixture.

The collaborator records all constructor arguments and rescale requests. Asset
generation zero supplies the requested 16 or 18 pixel dimensions. Generation
one supplies twice those dimensions and distinct colors. The tests use this
controlled dependency response to observe target size updates, stored bitmap
refresh and retention of constructor minimum sizes. They do not establish
production DPI scaling, asset caching, SVG conversion, image files or the
implementation of `wxExtensions.cpp`. That translation unit is neither copied
into this fixture nor granted coverage credit.

`prelude.hpp` supplies standard library prerequisites and the actual
`<wx/dcclient.h>` header used by the application PCH. All wx declarations come
from genuine headers.

## Public behavior scenarios

| Scenario | Observation |
| --- | --- |
| Constructors | Parent/id, native value, border style, checkbox white background, radio parent background, dimensions, minimum dimensions and all twelve asset requests |
| Checkbox values | Programmatic true/false values and all normal, disabled, pressed and current bitmap slots |
| Checkbox enable | Native enabled state and value-dependent bitmap payloads while disabled |
| Checkbox toggle | Native base values deliberately opposed to command payloads; original refresh follows the native value and propagates the original command |
| Checkbox rescale | Every one of six assets is requested once, visible bitmap dimensions/colors refresh, current size changes and minimum size remains |
| RadioBox values | True/false refresh and both inline enable/disable wrappers, including repeated-call return values |
| RadioBox rescale | Both assets refresh, current dimensions change and minimum dimensions remain |
| RadioBox toggle | The unbound command propagates but leaves the stored bitmap unchanged until an explicit custom update path |
| Native RadioButton display | Actual normal/false paint and consumed leave event in a shown frame |
| RadioButton states | All four value/hover bitmap choices, hover preservation across SetValue and consumption of enter/leave events |
| RadioButton enable | Both inline wrappers preserve native value and the selected paint behavior |
| Lifetime | Parent destruction clears all weak references and delivers matching destruction events |

FFCheckBox and RadioBox assertions inspect bitmap dimensions and two opaque
pixels using genuine `GetBitmap`, `GetBitmapDisabled`, `GetBitmapPressed`,
`GetBitmapCurrent` and image-conversion methods. These observations do not depend
on screen presentation timing.

RadioButton assertions capture the real X11 screen through wxScreenDC and
wxMemoryDC and retain PNG images. After a witnessed paint callback, the helper
performs twelve real event-loop passes with five-millisecond sleeps before
sampling. That wait alone does not establish valid screen presentation; the
separate button diagnostic demonstrated stale Cairo screen snapshots, and a
validated capture adapter remains required for any future use of this full
visual profile on GTK.
It does not replay state-changing input events or alter the color assertions.
An incidental native state change or incompatible presentation behavior still
fails the expected pixel checks.

Only marked constructed mouse and command events count toward propagation
checks. The RadioButton mouse events explicitly request parent propagation;
the original handlers consume them. Physical pointer, keyboard, accessibility
and IME delivery are outside this profile.

## Exact fault and policy controls

The 27 controls comprise 24 injected faults and three policy alternatives.
Faults challenge constructor asset/geometry arguments, native value forwarding,
each checkbox bitmap category, toggle refresh/propagation, rescale completeness,
radio values, paint selection and event wiring. The policy alternatives change
the checkbox background to the parent's color, refresh RadioBox automatically
on toggle commands, or propagate RadioButton enter events. Each differs from
current source behavior without asserting that the alternative policy is wrong.

Every control changes one unique anchor within one complete original definition.
The mutation helper handles both multiline definitions and the original one-line
RadioBox update definition. It retains every other source byte, including
inactive platform blocks. The unchanged companion translation unit, fixture and
asset collaborator link with the changed unit in an uninstrumented build.

Success requires each control to exit at its preselected exact assertion after
exactly the recorded completed-scenario prefix. Compilation errors, unrelated
assertions, crashes, timeouts, GTK critical messages, native assertions and
surviving controls are failures of verification. They are not semantic kills.
Mutant profiles are forbidden and original profile hashes must remain unchanged.
The development-only `--skip-mutations` option leaves verification incomplete.

## Source inventory and unavailable paths

The independent libclang inventory uses genuine retained wxWidgets 3.2.4 headers.
It records these active explicit bodies:

| Original file | Active bodies |
| --- | ---: |
| FFCheckBox.cpp | 5 |
| FFCheckBox.hpp | 0 |
| RadioBox.cpp | 13 |
| RadioBox.hpp | 4 |

The inventory separately retains four inactive definitions in FFCheckBox.cpp:
Windows `GetNormalState`, and macOS `Enable`, `DoGetBitmap`, and `updateBitmap`.
Their exact source spans and guards come from lexical inspection of the original
source. They were not parsed against Windows/macOS SDKs, compiled or executed.
Their presence in the inventory grants no platform credit.

Both constructor null-parent alternatives and RadioButton's invalid-enum switch
default are explicitly recorded as unforced paths. Native child controls require
a parent, and the private mode reaches Normal and Hover through valid public
event dispatch. The fixture does not manufacture invalid states to increase a
percentage. These paths and all compiler exception alternatives remain unexcluded
from raw reporting.

A declaration-only header or absent compiler emission does not yield a 100%
empty denominator. The full application, all platforms and complete custom-source
coverage remain unestablished. This component alone cannot qualify the rebase.

## Execution and retained evidence

Use a fresh build directory under the parent-owned official Colab CLI job:

```sh
xvfb-run -a --server-args="-screen 0 1280x1024x24 -nolisten tcp" \
  python3 tests/flashforge/choice_controls/run.py \
  --build-dir build/colab-choice_controls --cxx g++ --gcov gcov
```

The runner retains complete original source/dependency files, fixture inputs,
all compile/link commands and logs, original and mutant objects/executables,
positive and mutant screenshots, raw original GCC counters, JSON coverage and
exact rejection logs. Every artifact is hash-bound. Asset collaborator objects
and all negative-control objects are uninstrumented; original target objects and
the positive fixture are instrumented.

The profile fixes locale and GTK scale and requires a real 24-bit X11 display.
External compiler, wx/GTK, system header and runtime identities are recorded.
They are not complete retained SDK payloads. Reproduction requires compatible
dependencies and a newly verified run. Global strict-assessor and Colab component
integration are managed separately by the parent.
