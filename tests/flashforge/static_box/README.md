# Original StaticBox selected native profile

This is an **unexecuted V4 fixture successor**, not an accepted coverage report. The component name is registered in the shared runner and strict assessor; this revised fixture still requires its own native execution and independent review. This preparation does not change any accepted report or aggregate assessment.

The intended profile compiles the complete unchanged `StaticBox.cpp`, `StateHandler.cpp` and `StateColor.cpp` from production commit `c45cc8216c184574c36873314ae7caea67c7a1ad`, with their genuine headers, application PCH and retained original generated version header. It uses stock wxGTK 3.2.4, Cairo and a genuine parent-owned Xvfb display. It supplies no target method, replacement wx widget, GUI application shim, direct paint-handler call or application asset boundary. Linker section garbage collection is not enabled.

Only `StaticBox.cpp` is a custom-scope candidate. Its header, `StateHandler` and `StateColor` are original unchanged upstream dependencies. Their raw observations remain available without becoming additional custom-file credit.

## Planned behavioral observations

| Scenario | Assertions | Saved native captures |
|---|---:|---:|
| Native constructors, actual child handle/size/parent and initialized inherited background | 9 | 0 |
| Null/native/StaticBox parent fallback, primary color, odd integer channel mean and restoration | 8 | 0 |
| Absent Normal entry, flat fills, replacement and constructor-selected borderless rendering | 32 | 4 |
| Native square/rounded geometry and positive odd/even border widths | 40 | 4 |
| Exact mixed/reversed gradient remainders, unchanged gradient under geometry setters and 1-by-1 extent | 36 | 4 |
| Bound hover, press, release and focus-alias transitions | 64 | 7 |
| Native Enable state, cached color and explicit custom notifications | 38 | 4 |
| Known original dark-map entry and observed light-mode restoration | 28 | 3 |
| Weak native lifetimes, child removal, parent preservation and application cleanup | 9 | 0 |
| **Total** | **264** | **26** |

The assertion count includes seven actual capture checks per native PNG: fresh native paint, positive screen geometry, genuine bitmap, actual screen blit, valid decoded image, configured capture destination and successful PNG save. Pixel scans and gradient comparisons count as one assertion each. There are also three separately retained expected-raster PNGs, one for each mixed, reversed and one-pixel gradient. Their construction, profile, save and exact PNG readback checks are uncounted harness admissions, not extra product assertions or native target captures. The census remains 9 cases, 264 assertions and 26 target captures. This is a case census, not a count of possible user inputs or proof of complete behavior.

The fixture calls both public construction routes. Because `Create` returns true without propagating the base return value, it separately observes actual native handles, parent/ID and client size. The genuine wx assertion handler must be active after application initialization and immediately before both constructors and the two-phase `Create`. No debug macro is forced and no synthetic assertion is triggered. A disabled or changed handler rejects the selected profile.

`StateHandler` initializes before the native window is created. The retained wx source shows that its constructor reads initialized logical enable/focus state and links an event handler. The new native constructor remains an actual admission obligation; the earlier diagnostic's successful compilation of these translation units is not positive StaticBox execution evidence.

## Paint and input boundaries

The target is an original `wxWindow` child of an ordinary native panel. The panel receives the frame's single-child layout, while the target retains its explicit client size. A forwarding observer witnesses paint events; it never draws or replaces the original event-table handler. `capture.hpp` is copied byte-for-byte from the already reviewed scroll fixture. It requests a fresh paint, processes the GTK frame clock, flushes and marks the genuine Cairo screen surface dirty, performs the actual native blit, and retains each PNG.

Flat and gradient oracles compare every target RGB pixel exactly. The gradient arithmetic uses integer division of `(stop-start)*row/height`, independently of the original remainder/while loops. A fresh genuine 24-bit, unit-scale `wxBitmap` and `wxMemoryDC` is cleared to the independently established host background and draws those calculated row colors with ordinary `wxPen` and `DrawLine`. This preserves the SDK's actual round-cap endpoint raster, including the leftmost and sole one-pixel pixels. No observed pixel values are fitted, no endpoint is masked, and antialiasing is not disabled. The reference never calls a target method or paints on the target.

The seven-row example uses red/green changes of opposite sign and magnitude greater than the height, plus a small fractional blue change. The final row need not equal the stop color. The reversed case and positive one-pixel extent are separate observations using the same exact raster oracle. Both the requested 79-by-7 and 1-by-1 client extents are checked again on the captured image after native paint/GTK settling, so a changed extent cannot silently redefine those boundary cases.

Each expected image is saved under that executable's fresh `references` directory, read back through the genuine wx PNG decoder and checked against the in-memory reference before comparison with the target. The native log records the exact size, opaque input/background colors, unit scale, 24-bit depth and default one-pixel round pen. The runner verifies the three declared observations and complete RGB PNG structure, retains their ordinary path/hash bindings, and requires the exact reference prefix for every control. Reference failures are harness failures and cannot count as a semantic rejection. The native target `capture.hpp` is unchanged.

Rounded/bordered observations use declared exact interior, edge and corner pixels plus image differences. They do not claim a complete independent rounded-raster oracle or permit a tolerance. A genuine native DC must report unit content scale; `SetUserScale` is not used to manufacture that property.

Constructed mouse, focus and custom enable events reach the real bound production handlers and a forwarding delivery observer. They are not claims about physical input devices. Plain `StaticBox::Enable` does not emit `EVT_ENABLE_CHANGED`, so the fixture explicitly observes the cached original color both before and after sending that custom notification. It does not change the implementation to supply an automatic notification. The original second-edge unbind behavior is not represented as symmetric or correct.

The Normal color setters only replace an existing Normal entry. The fixture tests the absent-entry behavior and later replacement. Arbitrary colors are used only in light mode. The dark-mode case uses the original mapped white entry, observes its declared dark RGB value, restores light mode and checks the restored image. An unwinding guard restores light mode on an assertion failure.

## Controls and evidence contract

`controls.py` declares **19 exact full-source controls**. Each changes one unique span in one complete original translation unit. Controls cover null/native parent fallback, one-color selection, each averaging channel, Normal replacement, borderless creation, border width, corner radius, border replacement, gradient signs/thresholds/repeated increments/final row, state set/clear edges, and the real StateColor replacement helper.

Each control is uninstrumented and must exit 1 at its designated exact assertion, after its exact completed-case prefix, screenshot count and gradient-reference count. All 19 original production edits are unchanged in V4; only the five gradient controls' expected assertion strings add the explicit known background argument. Compilation failure, timeout, signal, wx/GTK diagnostic, harness failure, a different assertion or an unexpected pass is not a rejected semantic control. Full mutated sources, build dependencies, objects, binaries, linker traces, process receipts, logs, screenshots and reference rasters remain in the output. No StaticBox native control has yet been executed.

The runner requires a new absent build directory within a declared work root. It records all actual compiler dependency files with `-MD`, verifies every original repository dependency against the production Git pin, and records actual tool, linker and loaded-library identities. The generated version header is retained at the exact nested include route used by the compiler; its provenance remains separate from external SDK dependencies.

All four instrumented units, including the fixture, must produce notes/data and raw GCC JSON. Raw data is retained before counter validation or aggregation. Negative or malformed line/function/branch counts fail without repair, clamping or exclusion. Controls have separate uninstrumented objects. All positive artifacts and original/input dependencies are checked again after controls, including on failure.

The existing failure-collection boundary is unchanged: a native exit or protocol failure before the GCC extraction loop retains original `.gcno`/`.gcda` bytes, logs and images but does not attempt GCC JSON extraction. Such a failed run receives no coverage credit.

`status: passed` and `verification_complete: true` would mean only that this complete selected profile and all declared controls finished under their exact gates. `coverage_credit` deliberately remains false: the runner does not grant aggregate, full-source or rebase credit. Independent evidence review and an explicitly registered strict assessment are still required. A missing source denominator does not become coverage success.

## Source obligations and unresolved limits

The lexical inventory retains **60 handwritten bodies** across the six original files, plus the distinct generated `StaticBox::GetEventTable` and `StaticBox::GetEventHashTable` obligations. Lexical spans are not C++ parsing, complete ABI inventory or equivalence proofs. Actual GCC symbol/line/branch records will be retained separately, including records with zero counts and missing-emission body obligations.

The following remain pending and are not excluded:

- Windows render/erase paths, including custom changed line 156, and macOS execution.
- The original `eraseEvent`, which is not bound by the current event table and is never invoked directly by this fixture.
- Non-unit native content scale, zero or negative native geometry, negative radius/width, failed window creation and allocation failures.
- StateHandler child attachment/removal and direct state-setting routes, the second-edge unbind issue and invalid borrowed-object lifetimes.
- Unexecuted StateColor color-science and other support methods, implicit ABI functions and uninstantiated template variants.
- A complete preserved OS, SDK, font/theme and display environment. Recorded external identities do not form a hermetic SDK. Stock wxGTK 3.2.4 is a declared test backend, not a claim about the original repository's historical patched dependency binary.

## Future execution

Execution belongs to the parent coordinator after independent source/input review. No native launch is authorized by this README alone. A real complete checkout and the exact reviewed overlay are required; this sparse author worktree is for source preparation.

```sh
xvfb-run -a -s '-screen 0 1280x1024x24' python3 tests/flashforge/static_box/run.py \
  --job-work-root /content/OWNED_JOB \
  --build-dir /content/OWNED_JOB/Orca-Flashforge/build/static-box-001
```

The preserved Colab002 attempt compiled all three original translation units and the V3 fixture, linked with the genuine TBB dependency, then failed the original flat-row gradient assumption after four completed cases and nine captures. Its 79-by-7 image has seven differing endpoint pixels at x=0; all 546 other pixels match the closed-form row colors. The failed archive SHA256 is `1eb779cba5945539e3f765b2ab462ae192b784d959b14702df67123edb0e3514`. It remains uncredited and unchanged. Its diagnosis and exact tagged wx source witnesses are retained outside this candidate in the V4 preparation package.

The V4 oracle and remaining native cases/controls have not run. `packages.json` remains the preserved package proposal, and complete success or failure evidence must be collected from the next owned run. The selected execution profile is `linux-wxgtk3.2.4-cairo-v2`.
