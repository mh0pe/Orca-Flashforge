# Original device-filter public behavior profile

## Status and boundary

This fixture has reached native execution on Better Colab. Its first attempt failed because a transient popup immediately lost activation on an Xvfb display without a window manager. A separate diagnostic under Openbox completed all ten positive cases, but also exposed a fixture call to the wx input simulator before any native widget had focus. That diagnostic receives no accepted coverage. The fixture now maps and focuses its genuine host before input simulation, and `launch.py` supplies an owned Openbox session with recorded environment evidence. The corrected full run, controls and formal comparison must pass before acceptance. The selected native profile remains `linux-wxgtk3.2.4-cairo-public-v1`. Full-source coverage and rebase eligibility remain false.

The native runner compiles these complete original translation units from the production pin `c45cc8216c184574c36873314ae7caea67c7a1ad`:

| Original unit and paired header | Role |
| --- | --- |
| `src/slic3r/GUI/FlashForge/DeviceFilterPopup.cpp/.hpp` | Scoped contribution: base/status rows, custom event and Linux popup |
| `src/slic3r/GUI/FFUtils.cpp/.hpp` | Scoped dependency: the genuine native-window `elideString` overload; prior accepted overlap is reconciled only by the actual aggregate |
| `src/slic3r/GUI/Widgets/PopupWindow.cpp/.hpp` | Unchanged upstream native popup context, with no additional custom-file credit |

The complete real application PCH and genuine generated version header are used. Function/data sections and linker garbage collection are explicit: they can leave application-dependent and icon routes unlinked, but do not remove source obligations or raw denominators. There are no target-body extractions, replacement declarations, application stubs or private-handler calls.

The lexical source inventory retains **99 explicit bodies** across the six files: 48 in DeviceFilterPopup.cpp, 10 in its header, all 33+2 FFUtils bodies and 4+2 unchanged PopupWindow context bodies. This is a pinned lexical inventory, not a complete C++ AST or application inventory. Compiler-generated and inactive bodies remain unresolved when absent from raw emission. The runner preserves every original raw branch, including zero and throw branches; malformed or negative counters reject the report.

## Selected cases and exact controls

| Case | Planned assertions | Native captures |
| --- | ---: | ---: |
| Native construction and public state | 10 | 0 |
| Native font metrics and original elision | 10 | 0 |
| Clone custom payload and wx base reset | 9 | 0 |
| All eight press/hit transitions and valid-flag characterization | 48 | 0 |
| Status storage and queued display payload | 14 | 0 |
| Native color precedence and rectangular corner flags | 112 | 12 |
| Native hide resets transient state and retains selection | 13 | 1 |
| Linux popup empty and maximum-width layout | 8 | 0 |
| Clear/re-add, direct dismissal and native outside dismissal | 17 | 0 |
| Native owner and queued-event cleanup | 4 | 0 |
| **Planned total** | **245** | **13** |

The fixture uses public production setters and actual queued `wxPostEvent` delivery. It observes the original native text child through the public window tree. Every sender remains alive through a real application queue barrier. A separately owned direct `Clone()` copy distinguishes the custom fields from wx base metadata. Fresh genuine wx command-event defaults are admitted before the original clone is compared with them. The custom event object's borrowed pointer is never treated as ownership.

The initial default-font label extent plus 35 DIP must be strictly less than 80 DIP, so its exact minimum-size control is observable. A different native default font fails this profile admission rather than counting as a control rejection. The text oracle then measures real `DejaVu Sans Mono` glyph and ellipsis widths. It admits linear prefix metrics for the selected ASCII corpus and calculates the first overflowing prefix in closed form. This deliberately characterizes the original **double-ellipsis-width** stopping rule. It does not assert that the returned string is a maximal fitting label or repair that policy.

Color checks observe native paints through the unchanged accepted Cairo capture helper. They compare declared background pixels and the native child color properties. They do not invoke `onPaint` directly or claim a complete text raster oracle. Corner flags remain rectangular because the original rounded drawing is commented out. A physical X11 outside click is used only to exercise actual transient dismissal. Direct `Dismiss()` is separately characterized as hiding the popup without invoking `OnDismiss()`.

`controls.py` defines **20 exact one-edit controls**, each compiled as a complete source file with the genuine headers. These target the minimum size, elision call and original elision boundary, repeated press handling, hit guard, release callback, event payloads, status storage, color priority, hide reset, Linux maximum width, clear semantics and actual dismissal notification. Each control must exit 1 at its exact assertion with the exact preceding case/assertion and capture census. Framework assertions, admission failures, timeouts, crashes, missing paints, failed linking and unexpected diagnostics never count as semantic rejection.

The positive binary, object files, dependency lists, screenshots, raw profiles and transcript are retained before controls begin. Controls are rebuilt without instrumentation in separate fresh directories. All original, environment and positive hashes are checked again. Native code is never rerun by the source preparation checks.

## Remaining obligations

The selected profile leaves these obligations explicit:

- All DeviceTypeFilterItem/icon paths, including its ignored constructor `checked` parameter and genuine bitmap assets.
- Every macOS popup branch and Windows double-buffering route.
- Linux DeviceFilterPopupWindow::onPaint, which is defined but unbound in the original class. The fixture does not bind or call it.
- Physical item-button capture, label coordinate conversion, drag/release/capture-loss combinations and invalid-event routing. Incidental counters from genuine window activity do not establish exhaustive coverage of those states.
- Invalid, null, foreign, duplicate, dangling or prematurely destroyed row/parent pointers and borrowed event objects; allocation failures and failed native creation.
- All unused FFUtils overloads and application-dependent routes. Only the native-window single-line elision overload is intentionally exercised.
- Other DPI values, font substitutions, themes, wx versions and platforms; oversized or overflowing dimensions; every unexecuted exceptional branch.

Actual popup mapping, outside-click notification, font admission, source/PCH linking and raster checks can still fail on the selected native environment. The source-only syntax check does not establish their success. The dependency packages below are an initial source-derived closure, not a claim that the complete original TUs have already linked.

## Native execution prepared for an owned Colab job

Initial packages: `build-essential git pkg-config ca-certificates python3-venv libwxgtk3.2-dev libgtk-3-dev libcairo2-dev libcurl4-openssl-dev libssl-dev libboost-all-dev libeigen3-dev libtbb-dev libcereal-dev xvfb xauth x11-utils openbox fonts-dejavu-core`.

Use a fresh absent output directory within the owned job work root and a real X11 Xvfb server:

```bash
python tests/flashforge/device_filter/launch.py \
  --job-work-root /content/owned-device-filter-job \
  --build-dir /content/owned-device-filter-job/Orca-Flashforge/build/colab-device_filter \
  --launcher-dir /content/owned-device-filter-job/device-filter-launch
```

Those paths are examples for the future owner-created job. This preparation performs no remote operation. Root must independently register the suite's exact assessor/profile contracts before aggregate adoption. A passed selected profile will still report `coverage_credit: false`, `full_source_state_coverage_complete: false` and `complete_source_inventory: false`; only independently validated native evidence can later contribute raw measured records to the aggregate.

## Lean and TurboLean correspondence

`contracts/DeviceFilterContracts.lean` defines release emission, color precedence and popup dimensions as independent finite models. Eight intended theorems cover unchanged presses, outside hits, pressing versus releasing, color priority, the empty border and row-count height. They use ordinary Lean proofs with explicit axiom-audit commands. **None has been executed or kernel verified in this preparation.**

`observations.py` strictly reads 21 actual native rows: eight old/new/hit combinations, eight color combinations and five popup layout stages. It validates input shape and order but does not calculate expected outputs. The Lean oracle independently computes all 21 results. Its three layout arguments are the bound actual native row height and measured narrow/wide row minima. Natural-number proofs apply only to the admitted small positive native dimensions; C++ overflow semantics and universal C++ refinement are not proved.

After a complete native pass, the separately prepared runner can perform the real checks using the existing exact project pin:

```bash
python tests/flashforge/device_filter/contracts/run.py \
  --positive-run /content/owned-device-filter-job/Orca-Flashforge/build/colab-device_filter \
  --build-dir /content/owned-device-filter-job/device-filter-contracts \
  --turbo-lean /path/to/reviewed/turbo-lean \
  --turbo-source /path/to/pinned/turbo-lean-source
```

The intended toolchain is Lean 4.35.0 and TurboLean commit `cf2b536909b0c2ef1ee006dcea66e55e3e287d3a`. The runner requires the original successful native report, binary, fixture and observation hashes; a fresh standard-kernel axiom audit; strict TurboLean checks for all eight declarations; exact JSON equality for all 21 rows; rejection of a false release theorem; and rejection of a deliberate `sorry` control. It retains the real tool output and cannot substitute a source-only check for a proof result.

The fixture, native controls and model sources are independently reviewable. Native measurement, finite model correspondence and full custom-source coverage remain separate claims.
