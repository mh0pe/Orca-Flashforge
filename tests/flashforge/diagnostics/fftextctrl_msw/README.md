# FFTextCtrl wxMSW diagnostic and format-repair control

These are unaccepted diagnostics. They add no original-source coverage or completed-suite credit. The production source remains pinned to `c45cc8216c184574c36873314ae7caea67c7a1ad`; the execution checkout was `77f60fc50cb2f80ef106e681602a94d21898b484`, whose production source matches that pin.

## Observed results

| Execution | Compiled target | Native exit | Observed outcome |
| --- | --- | --- | --- |
| Original 011 | Complete original FFTextCtrl.cpp and original support sources | 86 | Zero completed fixture cases. The constructor returned, then the first public SetMaxLength call triggered wxArgNormalizer's format-type assertion. |
| Repair control 012 | Separate complete FFTextCtrl.cpp copy with exactly two format-string replacements | 1 | One completed case, then failure after 13 successful assertions at `rollback caret at end`. No format assertion recurred. |

Original GCOV records show constructor completion, entry into `SetMaxLength`, and no execution of its final `SetLabel` statement. Both custom event callbacks and `OnPaint` have zero entry counts in original 011. The assertion is at the actual wxWidgets `include/wx/strvararg.h:484`: the `%d` specifier receives a `size_t` argument.

The authorized control changes exactly the two first-field formats from `%d/%d` to `%zu/%d`, in `SetMaxLength` and the text-event callback. `candidate.patch` is the unapplied proposal. The same fixture, wx debug level, original utility object and dependency linkage were retained. Five fresh instrumented GUI objects keep its raw profiles separate. Before-and-after hashes confirm the original five profiles, notes and objects are unchanged.

Repair 012 passed `constructor_and_public_limit` with 10 cumulative assertions. In the next case, the accepted edit and counter checks passed, and the oversized edit restored the previous text. The following predicate, `GetInsertionPoint() == 3`, failed. The actual caret position was not logged. This is a failure of this specific fixture path through `SetValue`; it does not establish a general caret defect or a complete source repair. Exactly one repair execution occurred. No further semantic change or rerun was made.

The planned nine-case, 62-assertion fixture did not complete in either execution. The five original-source semantic mutation controls remained blocked and were never executed.

## Execution boundary

The binaries are real Windows PE executables using genuine static wxMSW 3.2.4 with `wx_debug_level=1`, executed by Wine 9.0 on Linux x86_64. This is not evidence from an actual Windows operating system or from the historical application SDK.

`WINEDEBUG=-all` suppresses Wine host logging channels; the wx debug-level-1 and application assertion logging remain active. These logs do not establish capture of every platform diagnostic.

The pinned dependency recipe `deps/wxWidgets/wxWidgets.cmake` declares `wxBUILD_DEBUG_LEVEL=0` and an unpinned `SoftFever/Orca-deps-wxWidgets` repository. The pinned GUI CMake file separately defines `wxDEBUG_LEVEL=0` when `SLIC3R_STATIC` is enabled. Those declared configurations were not executed here. The debug1 assertion must not be generalized to them.

The original code was compiled as complete translation units: FFTextCtrl, Label, StaticBox, StateHandler, StateColor and `libslic3r/utils.cpp`. No application function, wx control or target method was replaced. The witness initializes public Label font globals with genuine wx system fonts. Its frozen comment claiming application logging is unexecuted is stale: the complete original utils.cpp logging initializer runs. The recorded source hashes and raw execution evidence take precedence over that comment or the witness's literal `source_unmodified=1` success string.

Remaining obligations include editing or pasting before the first `SetMaxLength`, negative limits, paste when existing text already exceeds a lowered limit, actual keyboard paste, native clipboard-open failure and rendered paint behavior. Neither execution reached the fixture's third case about lowered limits. The constructor's uninitialized `m_max_length` is a source observation; these runs initialize it through the public setter before dispatching edits.

## Files and evidence

`witness.cpp` is the exact frozen fixture002, SHA256 `3f42fa4ef24fc85d4b21e8845c66a989286f0f69d35b27ec7e1c4d7e89e94249`. `original_driver.py` and `repair_control.py` are the exact executed drivers, with their recorded Colab paths. `inputs.json` binds 69 original repository prerequisites and both build configuration files. `observations.json` and the two native logs preserve the separate outcomes.

The complete final archive is `diagnostic-closure-012.tar.gz`, 52,586,369 bytes, SHA256 `2a052b2a2e8351f3eb03bcf42aa7efa626efc2e13b9ab97f60f078f173b06709`. Its manifest binds 439 entries, including both binaries and required runtime DLLs, complete source copies, compiler/link argv, dependency files, raw GCOV notes/profiles and JSON exports, all earlier failed preparation receipts, the exact proposed patch, the wx assertion header, and SDK source/build hashes. The SDK downloads and complete dependency trees are represented by hashes and recipes instead of being duplicated in the archive.

## Provenance correction

The captured original driver reused the local variable `depfile` while reading compiler prerequisites. As a result, original011 `dependency_result_sha256` actually hashes its final `utils.d`, rather than `windows-dependencies-005/RESULT.json`. The original driver, report and archives remain byte-identical. `metadata-correction.json` explicitly binds both the observed value and the intended dependency receipt, whose SHA256 is `0dffd8accb11a813e4fde738495995f7a13fbe6e0cfcfbfa12d6c56019c7b48d`. All 12 linked library hashes independently agree between that receipt and the final SDK inventory. No native rerun was performed for this metadata correction.

The correction sidecar accompanies the immutable archive; it is not silently substituted into its captured report. The earlier original-only archive also remains preserved separately. The final closure regenerates its summary and source-binding metadata to add the variant and build-configuration excerpts, while the original runtime evidence remains frozen.

## Rebuild recipe

Use a fresh Linux x86_64 build tree with the pinned source checkout and the MinGW/Wine package versions in the archive's `environment.json`. Recreate wxWidgets 3.2.4, Boost 1.83.0, oneTBB 2021.11.0 and OpenSSL 3.0.13 from the recorded source URLs and archive hashes. Preserve the original wx debug1 configure arguments. The recorded oneTBB final link removes only unsupported ELF `-z` flags from the PE link command; no dependency C++ body was edited.

Build the five original GUI units using the compiler argv in `runtime/fixture-build-004/steps.json`, and the corrected unchanged fixture using its compile argv in `runtime/fixture-run-008/steps.json`. Build the full original utility unit using `runtime/fixture-run-011/steps.json`: repository include roots retain precedence over the matching upstream Boost headers, and the utility uses its own original libslic3r PCH without the GUI-only module definition. All 2,146 remaining system Boost/TBB headers compared for the final original build match their upstream copies.

The exact original link, Wine invocation and GCOV exports are in the same 011 receipt. Its source/fixture hashes and pristine-profile guard must pass. GCOV output paths are compiled into objects, so rebuild into a fresh output tree for another experiment; retain the archived profiles as immutable evidence. `repair_control.py` records the single authorized full-copy change, fresh instrumented objects, unchanged fixture/link inputs and original-profile hashes. These recorded drivers depend on the archived setup; this directory is not a new accepted CI suite.

## Download and independent review

The [complete diagnostic package](https://chatgpt.com/library?file_id=libfile_fde3_f-3c39cf1943e0819194f246aa00bd4b1b_c44702440d7481919f3597ef8fe106b6&account_id=personal) contains the immutable final archive together with the explicit metadata correction, exact test/source delivery and [independent diagnostic review](independent-review.json). The 52,653,347-byte package has SHA-256 `ef6cbf3b8805f1189779a37326b8fc3f0cd45c12979c0e707935a49d51bfea10`. Its outer manifest verifies all 12 payload hashes, sizes and modes. The inner archive retains its original SHA-256 and 439-entry manifest.

The review accepts evidence integrity and the stated diagnostic outcomes only. It grants no original-source suite pass, native coverage or Windows operating-system credit.
