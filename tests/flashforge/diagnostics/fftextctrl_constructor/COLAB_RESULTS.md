# FFTextCtrl constructor diagnostic: collected Colab result

The original FFTextCtrl constructor encountered the predicted wxGTK framework assertion on the recorded Linux profile. The paired ordinary wxPanel + original Label control completed first. This is an uninstrumented diagnostic with **zero coverage credit**. It is not an accepted regression suite or a claim about the historical production SDK.

The run finished on December 6, 2026 at 18:35 PST, corresponding to `2026-12-07T02:35:45.800356+00:00` in the retained final job record. Root executed and collected it through the user-selected Colab connector. The complete archive was verified and saved before the owned connector session was closed. The runtime was retained under the connector's lifecycle policy.

## Actual native observation

The same retained executable ran as two separate processes, in this order:

| Process | Recorded behavior | Exit |
|---|---|---:|
| `panel_label` | Actual assertion-handler admission; original font initialization; genuine wxPanel parent and original Label construction; Unicode value retained; one observed native panel paint; visible label; original window destruction and wx shutdown | 0 |
| `fftextctrl` | Actual assertion-handler admission after wx initialization and again immediately before the unchanged constructor; wxGTK `AddChildGTK` assertion before the constructor returned | 86 |

The exact target diagnostic was:

```text
WX_ASSERT mode=fftextctrl stage=fftextctrl_construct file=./src/gtk/window.cpp line=2611 function=AddChildGTK condition=m_wxwindow message=Cannot add a child to a window without a client area
```

The diagnostic handler records the genuine framework assertion and immediately calls `std::_Exit(86)`. It does not resume into the source-predicted invalid access. **No downstream null dereference, SIGSEGV, or constructor return was observed.** There was no timeout or interruption in either native process.

The evidence agrees with the previously reviewed source chain: original `FFTextCtrl.cpp` creates `Label(this, "0/150")` inside its constructor, and the genuine wxStaticText child route reaches `wxWindowGTK::AddChildGTK`. The assertion's actual file, line, function, condition, message, mode, and construction stage match that chain. The constructor's later public `SetMaxLength` initialization in the witness was never reached.

Both processes reported compiled and loaded wxWidgets 3.2.4, the wxGTK port, genuine `wxDEBUG_LEVEL=1`, `NDEBUG=1`, and `C.UTF-8`. The handler pointer was checked against the installed callback using the genuine wx headers. No wx debug macro was forced and no artificial assertion was issued.

The ordinary control recorded `unicode_bytes=30`, `unicode_units=27`, `panel_paints=1`, `label_shown=1`, and `label_value_retained=1`. This establishes the specific native environment control. It does not establish pixel-perfect Label rendering or any FFTextCtrl editing behavior. Original `Label::sysFont` reported the unavailable HarmonyOS font and selected the native Sans fallback in both processes; those original warnings are retained.

## Actual build and source identities

The five complete original translation units and the separate witness compiled successfully with GCC 13.3.0. Each compile log contains its exact command and no subsequent diagnostic text. The native link completed successfully using the genuine wxWidgets, Boost.Log, and Boost.Thread dependencies.

| Compilation input | Status |
|---|---|
| Original `src/slic3r/GUI/FlashForge/FFTextCtrl.cpp` | Compiled, original object retained |
| Original `src/slic3r/GUI/Widgets/Label.cpp` | Compiled, original object retained |
| Original `src/slic3r/GUI/Widgets/StaticBox.cpp` | Compiled, original object retained |
| Original `src/slic3r/GUI/Widgets/StateHandler.cpp` | Compiled, original object retained |
| Original `src/slic3r/GUI/Widgets/StateColor.cpp` | Compiled, original object retained |
| Frozen diagnostic `witness.cpp` | Compiled, separate witness object retained |

The checkout and original source pin are `c45cc8216c184574c36873314ae7caea67c7a1ad`. Root's independent native evidence review compared all 50 original compiler/source dependencies against that Git commit and their retained copies. All eight executed fixture/helper/header inputs matched the reviewed Inputs002 package. The source and compiled-input guards completed without errors, and no production source change was reported.

The actual compiler dependency files contain 3,204 distinct paths: 50 original source/header files, the witness, the retained generated version header, and 3,152 external compiler dependencies. The genuine original application PCH was included. The 595-byte generated version header retains SHA-256 `45bcb9fba6aa95bc764bddea6738ba05cd5823b11e8f88401a15b7b88baa276b` and its original provenance record.

The retained native link log records 36 input-path entries and 7,716 section-removal diagnostics. Function/data section splitting and linker garbage collection were enabled. Successful whole-TU compilation therefore does not establish that every original method remained linked or executed. No coverage denominator is inferred from this build.

The observed package profile includes Ubuntu 24.04.5, wxGTK package `3.2.4+dfsg-4build1`, GTK 3.24.41, Boost 1.83, genuine Xvfb, and the native Sans font fallback. System dependencies are recorded hash identities rather than a complete saved SDK, operating system, font, or theme image. The environment record describes the bootstrap interpreter before package installation; it must not be conflated with the separately recorded distro `python3` package version or an unrecorded post-install interpreter-version probe.

## Scope and remaining obligations

The result keeps `coverage_credit=false`, `verification_complete=false`, `registered_accepted_suite=false`, and `eligible_for_rebase=false`. Credited cases, assertions, and mutations are all zero. There are no coverage profiles, accepted-suite registration changes, or aggregate coverage changes from this diagnostic.

The source-supported constructor blocker is now observed on this particular stock wxGTK 3.2.4 profile. The original repository's dependency configuration names an unpinned wx fork and defaults to GTK2 with wx debug level zero. Its historical dependency binary has not been identified, so this result does not establish equivalence to that production build. GTK2/debug0, Windows, macOS, and other wx configurations remain unexecuted.

Unicode editing, clipboard/paste capacity, event rollback, caret and selection behavior, hint painting, and the uninitialized state before public `SetMaxLength` remain outside this diagnostic. The original source is preserved; no parent substitution, direct paint-handler invocation, compatibility shim, or weakened constructor was introduced to turn those obligations into passing tests.

## Evidence and review

The complete evidence archive contains 180 payloads, totaling 11,639,268 uncompressed bytes, plus its export manifest. Its compressed size is 2,194,573 bytes and SHA-256 is:

```text
b0f39a366ece413af67386e675f7603f62e01a63bde9820fb8003cd205a22692
```

The unchanged native result SHA-256 is `b9267cdc6365d3b4d40cabe2d28beb78d248d2dbced8a9f9fd541fbc9db7a907`. The retained executable SHA-256 is `e71ab1b253abfb28a4a4f380cd20b97adba1d1f6cc9edeb435b78497a943c4df`.

Root's independent review is preserved separately from the author's handoff. Its receipt SHA-256 is `17b0423ddd34ef4084fafe7b05316b794ec06dadef5a29959b0d38305e72d931`; it records the exact native assertion and conservative scope above. The author review does not present itself as independent acceptance.

[Complete collected diagnostic evidence](https://chatgpt.com/library?file_id=libfile_fde3_f-fe58841363d08191837e67eba4bc8c23_c44702440d7481919f3597ef8fe106b6&account_id=personal) is saved at version 0. The exact frozen fixture README and Inputs001/Inputs002 remain unchanged; this document is a separate results supplement.
