# FFUtils allocation-failure supplement

This is a prepared, unexecuted Linux supplement. It adds no accepted coverage and does not make the rebase gate complete. It compiles the entire original `src/slic3r/GUI/FFUtils.cpp` from the frozen fork, with its original headers and application PCH, genuine wxGTK and genuine libcurl. Function/data sections and linker garbage collection select a small callable dependency closure. Every one of the 35 original explicit source bodies remains an obligation, including unlinked GUI_App, MultiComMgr, WebView and platform paths.

The accepted `ffutils` suite and its reports are independent and unchanged. This supplement will need its own actual native evidence, all three controls, independent review and later shared assessor/transport integration. A successful runner itself leaves `coverage_credit` and whole-component completeness false.

## Selected behavior

| Case | Actual external condition | Original expectation | Successful restoration |
| --- | --- | --- | --- |
| URL handle failure | First real `curl_easy_init` handle `calloc` returns null | `urlUnescape` returns the original encoded bytes at line 479 | Same original method decodes `A%00B%2F` to four bytes, including NUL |
| URL buffer failure | Real decoder `malloc(encoded.size()+1)` returns null after a successful handle creation | `urlUnescape` returns the original encoded bytes at line 485 and frees the handle | Same original method decodes the binary output after injection is disarmed |
| HTTP handle failure | First real handle `calloc` returns null | `getHttpHeaders` returns -1 at line 520, preserves caller headers and makes no loopback connection | Same original method performs one genuine loopback GET, receives 204, keeps caller state and stores the selected ASCII response header |

There are three cases and sixteen product assertions. The disarmed probe, allocator bookkeeping, exact sequence checks and environment admissions are separate harness checks, not extra product cases or assertions. The loopback server listens before the failure but starts no accepting thread until that call has returned and the no-connection observation is recorded.

## Public allocator API and admission

The executable calls `curl_global_init_mem(CURL_GLOBAL_DEFAULT, ...)` before any ordinary libcurl initializer and never initializes wx. All five callbacks are genuine, nonthrowing, thread-safe C-allocation adapters: malloc, free, realloc, strdup and calloc. An atomic lock protects the real allocation operation and a fixed-capacity event/ownership ledger. Callback code uses no allocating containers, target substitutions, curl symbol replacement or global C++ allocator replacement.

The runner and fixture currently admit **libcurl 8.5.0**, the genuine profile observed in the accepted FFUtils execution. The tagged source establishes the selected first `calloc` and the decoder's one-buffer `malloc`; the runtime still must prove them. A disarmed call to the real APIs records handle creation, URL decoding, `curl_free` and `curl_easy_cleanup`. The native fixture and Python reader both compare each target operation against that actual sequence, including allocation identity and cleanup order. `CURLE_OK` alone does not prove hooks were installed: libcurl can return it after an earlier initialization without replacing callbacks. Missing callback activity therefore fails admission.

Only the selected allocation event is failed. Unexpected allocation order, size, ownership, an unplanned real allocation failure, a zero-size realloc, an exhausted record bound or a different library profile makes the run unaccepted. Nothing is repaired, inferred or substituted. Limits are 65,536 callback records, 8,192 simultaneously live callback allocations and a 32 MiB serialized trace. Raw pointers are never printed. At the end, every callback-managed allocation must have been released by actual cleanup. This is a callback ownership check, not a claim to observe every internal allocation in TLS libraries or the operating system.

Primary API and tagged implementation references:

- <https://curl.se/libcurl/c/curl_global_init_mem.html>
- <https://curl.se/libcurl/c/curl_easy_init.html>
- <https://curl.se/libcurl/c/curl_easy_unescape.html>
- <https://github.com/curl/curl/blob/curl-8_5_0/lib/easy.c>
- <https://github.com/curl/curl/blob/curl-8_5_0/lib/url.c>
- <https://github.com/curl/curl/blob/curl-8_5_0/lib/escape.c>

## Controls and evidence

Each of three uninstrumented controls copies the complete original TU and changes exactly one fallback return: each URL fallback returns an empty string, or the HTTP fallback returns zero. It must reach the expected ordinary assertion with the exact completed-case prefix, retain an admitted failure trace and complete global cleanup. A crash, timeout, interruption, wrong allocator sequence, unrelated assertion or framework error is not a kill. Original source, fixture, observed dependencies, positive objects/binary and raw counters are hash-checked before and after every control. Mutant compile dependencies must match the positive units apart from the one whole-source variant; linker inputs must come from the verified positive closure.

The positive build uses GCC coverage with absolute source paths and atomic counters. Raw GCC JSON is retained before validation. Every line, function and branch count must be a nonnegative integer. Acceptance additionally requires the original three return lines to each have one execution and the two selected methods to have their expected four and two calls. No branch is excluded, no negative count is clamped and absent emission never creates a covered obligation.

The native executable takes no command-line arguments. The runner records its actual bare executable command and supplies a new `allocation-transcripts` directory through `FFUTILS_ALLOC_ARTIFACT_DIR`. The fixture verifies that directory against its real executable path before writing. Callback traces, loopback request/response bytes, compiler dependency outputs, full logs, original source/fixture copies, objects and raw counters are retained. Catchable runner interruptions terminate its owned process group; an external SIGKILL still requires parent cleanup before evidence is immutable.

## Genuine build requirements

The requirements are the existing full FFUtils compile closure: GNU C++17 and matching gcov, pkg-config, genuine wxGTK 3.2, libcurl 8.5.0 and its linked libraries, GTK3 development headers, and the original application's Boost, Eigen, TBB, cereal, CGAL, OpenVDB, OpenCV and related PCH headers. The exact dependency set will be determined by actual `-MD` output, linker tracing and loaded-library identities. No display, clipboard, web view or GUI initializer is used by these selected calls.

The retained 595-byte genuine `libslic3r_version.h` has SHA256 `45bcb9fba6aa95bc764bddea6738ba05cd5823b11e8f88401a15b7b88baa276b`. Its original provenance JSON is copied unchanged and still names its original accepted-suite input path. The runner separately binds this supplement's copy and a fresh build copy at `generated-input/libslic3r/libslic3r_version.h`. Both original include spellings, `libslic3r_version.h` and `../libslic3r/libslic3r_version.h`, must resolve to the same bytes. It never regenerates an approximation.

After review and shared integration, the intended command is:

```sh
python3 tests/flashforge/ffutils_alloc/run.py --build-dir build/colab-ffutils-alloc --job-work-root /content/owned-job
```

The parent must supply a full original checkout and actual SDK in its owned job. The sparse preparation worktree contains only the inputs needed for source review. Source-only syntax and synthetic protocol checks do not establish native compilation, linking, runtime behavior or coverage.

## Remaining obligations

The source inventory retains all getPid, GUI_App, WebView, Windows/macOS/Linux branches and the other FFUtils methods, even if this lane does not emit them. All other allocation failures, allocator concurrency schedules, network/TLS/redirect behavior, callback exceptions, malformed non-ASCII character classification and branches absent from this configuration remain unmeasured. The three selected failure paths can only be credited after their real instrumented execution and complete control evidence are independently accepted.
