# FFUtils: collected and reviewed Colab execution

The FFUtils002 run passes the selected Linux business, text and loopback HTTP lane: **27 cases, 262,365 assertions and 10 exact semantic controls**. Its complete saved archive, original raw counters, all command receipts and HTTP transcripts have been independently reviewed. The byte-exact report closure also passes the current assessor's strict `validate_run("ffutils", ...)` gate.

This document is prepared for owner-controlled adoption. It does not update the aggregate. The original result retains `coverage_credit: false`, `complete_source_inventory: false` and `whole_component_coverage_complete: false`. All seven unexecuted original methods remain in the coverage denominators.

## Original identity and preserved evidence

The source commit is `c45cc8216c184574c36873314ae7caea67c7a1ad`. The lane compiles the complete original `src/slic3r/GUI/FFUtils.cpp` and an instrumented fixture against the original header, genuine application PCH, actual wxGTK and actual libcurl. Function and data sections with linker garbage collection allow the selected routes to link without constructing the full application. No application singleton, target method, HTTP callback or native library API is replaced.

| Artifact | SHA-256 |
| --- | --- |
| Complete FFUtils002 archive | `c1b20dd03af2ade55ce05b057b859bf2d5def6520eba689f5bc1bc6899f82a1a` |
| Original `results.json` | `65d9a8cc2ee9fd3b399ccf3135dfea07e028f6753b932ae51a294c993107268d` |
| Independent collected-evidence review | `ccb4c0efa2bbd7813fa5a5a0b6e1b4e9285576e3ae5ce094960f41500f336553` |
| Relocation receipt | `6ce31e5bd9930d0cd19599f2c5e9de002734c49dae649b2d300c70619ef53b76` |
| Strict single-run validation receipt | `7b87310f42f335faf455016643db9c2252399faa8f1b43112f036d204f5bdbbb` |
| Assessor used for that bounded gate | `9c2a7566e967d3dcecde9abf5822bee9217d810737f314b17da10c7ee46704b4` |
| Original positive executable | `22d28962a5cef7db771a9d6c61898ff6dc3827bac2818ad9e8526f1ca5b3835a` |

The complete archive is 7,964,687 bytes with 871 payloads. All payloads and the collected extraction match their hashes. The independent review verifies 553 distinct retained report identities, 1,328 binding occurrences and 666 external identity references. The sixteen outer job stages exit zero; the component stage records 511.302 seconds. The owned runtime was stopped after collection and durable saving.

The report is retained at `build/ffutils-colab-final/results.json`. Its complete 554-file closure occupies 30,330,007 bytes. There are 361 files in the original component layout and 193 original repository inputs below `export-context/Orca-Flashforge/`. The relocation changes paths only in the surrounding receipt, never inside any original report or log. Captured fixture and README bytes remain unchanged. The captured README describes preparation revision three; the actual runner reports revision four after the separately reviewed link-trace correction.

## Observed cases and assertions

Every completed native case emits its actual assertion delta and cumulative total. The review verifies every row, not just the final total.

| Case | Actual assertions |
| --- | ---: |
| `preset_constructors` | 4 |
| `printer_catalog` | 41 |
| `capability_pid_domain` | 262,144 |
| `public_preset_map_updates` | 6 |
| `status_aliases_and_colors` | 45 |
| `device_error_codes` | 23 |
| `utf8_substring_byte_characterization` | 10 |
| `truncation_byte_characterization` | 7 |
| `wx_utf8_roundtrip` | 3 |
| `dc_trim_boundaries` | 5 |
| `window_elision_boundaries` | 6 |
| `multiline_elision` | 6 |
| `window_wrap_progressing_inputs` | 4 |
| `dc_ascii_wrap_delimiters` | 6 |
| `newline_counting` | 6 |
| `contained_rectangles` | 12 |
| `real_clock_timestamp` | 3 |
| `real_curl_binary_url_decode` | 7 |
| `http_selected_ascii_headers` | 6 |
| `http_prefix_key_precedence` | 3 |
| `http_preserves_existing_and_first_duplicate` | 4 |
| `http_empty_key_characterization` | 3 |
| `http_status_survives_body_callback_abort` | 2 |
| `http_empty_selection` | 2 |
| `http_connection_closed_without_response` | 2 |
| `http_connection_refused` | 2 |
| `http_real_response_timeout` | 3 |
| **Total** | **262,365** |

The PID domain traversal is one case. It tests every one of the 65,536 unsigned-short values against four capability expectations. All four original predicate functions have exactly 65,536 raw calls. The literal domain, actual case output and original execution counts agree.

Text and geometry cases use genuine wx strings, a shown wxFrame and a wxMemoryDC. The actual font observations are 10-pixel `M`, 30-pixel ellipsis and 200-pixel twenty-character text for both measurement routes. Environment admissions use a separate harness-failure path. Valid UTF-8 inputs that produce partial-byte output are compared as bytes, without claiming that the production behavior is desirable. The timestamp is compared with a real system-clock bracket. Binary URL decoding preserves the embedded NUL expectation.

All positive and control executables run with only their executable path as argv. A hashed `execution-input.json` binds each binary's own fresh canonical `http-transcripts` directory through `FFUTILS_HTTP_ARTIFACT_DIR`. Actual logs report wxWidgets 3.2.4, wxGTK, libcurl 8.5.0 and C.UTF-8. The 38 command receipts retain unmodified command headers, numeric exits and logs; none records a timeout or interruption.

## HTTP observations and controls

The real server binds IPv4 loopback and accepts one connection per scenario. The review independently checks all 36 request/configured-response/written-response payloads: eight positive accepted connections and four control connections. The separate refused-port case has no accepted request. All recorded requests are real GET requests to `/fixture` on `127.0.0.1`; none transmits the supplied marker header. Every configured and written response matches the literal fixture.

The native assertions verify selected case-insensitive headers, prefix-key precedence, preservation of caller-owned values and the first duplicate, empty-key behavior, 404 status and selected headers despite the zero-returning body callback, empty selections, peer closure, refusal and timeout. The original counters record nine calls to `getHttpHeaders`, 32 header callback calls and one body callback call. The timeout records 150 ms for a requested 150 ms. Written response bytes do not prove that libcurl consumed the complete body.

The exact whole-source controls are:

| Control | Intended rejection |
| --- | --- |
| `wrong_printer_model_identifier` | Printer model identifier expectation |
| `wrong_ams_pid` | Exhaustive AMS capability expectation |
| `wrong_error_status_color` | Exact error color expectation |
| `wrong_filament_error_message` | Filament error-message mapping |
| `discard_substring_start` | Literal substring byte expectation |
| `empty_text_has_zero_lines` | Empty text has one line |
| `invert_containment_axis` | Literal containment rectangle |
| `drop_decoded_binary_length` | Embedded NUL in decoded bytes |
| `case_sensitive_header_matching` | Selected mixed-case HTTP header |
| `overwrite_existing_header` | Caller-owned header value |

Each control compiles its complete TU with one exact edit, retains a real ELF binary, exits one at its exact intended assertion and reports the prescribed completed-case prefix. Crashes, framework failures, interruptions and unrelated assertions do not count. The controls are uninstrumented, have no `__gcov_init`, produce no coverage profiles, and preserve all nine positive object, binary and profile hashes before and after their runs.

## Coverage that remains incomplete

| Original file | Covered emitted lines | Covered raw branch records | Executed merged functions |
| --- | ---: | ---: | ---: |
| `FFUtils.cpp` | 283 / 358 | 395 / 724 | 26 / 33 |
| `FFUtils.hpp` | 3 / 3 | 2 / 8 | 2 / 2 |
| **Raw-record total** | **286 / 361** | **397 / 732** | **28 / 35** |

The two original raw files contain 5,948 line, 4,489 branch and 1,896 function records across all included code. All counters are integers at least zero. No negative count is ignored, no counter is clamped and no throw branch is excluded.

The header is emitted in two instrumented TUs. Applying the current assessor's original-source and compiler-cohort branch identity merges four repeated uncovered header records. The component-only measurement is therefore **286/361 changed emitted lines, 397/728 changed branch identities and 28/35 functions**, with 75 uncovered lines, 331 uncovered branch identities and seven unexecuted functions. The missing branch identities include 231 throw edges and 100 other edges. The complete raw report and all of its 732 branch records remain intact. The 23-report aggregate, SHA-256 `fa5ae4336794a9b27989fce01f8b0ef599ff675a151d9f60edda793298edef9b`, first admitted this component and combines it with the previously accepted evidence.

The source inventory retains 30 out-of-line methods, three nested lambdas and two inline constructors. It is a byte-bound lexical census. The 28 executed source-span observations are candidates, not a claim of a complete compiler-derived application inventory.

Seven original methods remain unexecuted: `getPid`, `flashforgeWebsite`, `privacyPolicy`, `userAgreement`, `userRegister`, `passwordForget` and `CreateWebView`. Their text exists in the complete original object; the retained linker diagnostics remove it from the lane binary. Their zero counters and all line, branch, function and body obligations remain visible. Application state, translations and Windows/macOS WebView routes are unmeasured.

The following also remain unresolved: window-wrap liveness below the first glyph, malformed non-ASCII inputs to C character classification, allocation failures, TLS/public-network behavior and complete application integration. The tests characterize current empty-key, prefix-key and partial UTF-8 behavior without changing production code.

## Dependencies, historical failures and credit semantics

Both actual compiler dependency files contain the genuine 595-byte generated header at `generated-input/libslic3r/libslic3r_version.h`, SHA-256 `45bcb9fba6aa95bc764bddea6738ba05cd5823b11e8f88401a15b7b88baa276b`. Both original include spellings resolve to it. All 183 original compiler dependencies match the frozen Git objects and both retained source copies. The current header bytes also match their preserved historical provenance review; this review does not turn the historical failed core run into coverage evidence.

The corrected link parser retains its exact command header, all 2,170 diagnostics and 31 actual file traces. Two are the retained original and fixture objects. The other 29 have runtime identity records, including repeated occurrences. External SDK/tool/library bytes and the SDK symlink graph are not reconstructed locally. `-MMD` omits system-header coverage; fonts, themes and operating-system bytes also remain external requirements.

FFUtils001 remains a failed attempt. Its original TU and fixture compiled and linked, but the runner failed while treating its link command header as a filename. It executed zero native cases and receives no case, assertion or coverage credit. The exact failed archive remains preserved. FFUtils002 is a fresh run with the reviewed link-trace correction.

The original false `coverage_credit` flag is intentional and unchanged. The captured runner explicitly separates successful limited-lane execution from owner-controlled independent aggregate assessment; the captured README says the runner always leaves aggregate credit false. Strict validation verifies the report's bindings, actual cases, raw profiles and exact controls without changing that field. This accepted profile neither establishes whole-source completion nor marks the rebase ready.

No native execution, C++ compilation, source-parser run, gcov re-extraction, network request, remote operation or full aggregate assessment occurred during this independent review and bounded relocation.
