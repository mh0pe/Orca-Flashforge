# FFUtils original-source characterization

## Status and scope

This is runner revision three. Both prior preparations and their receipts are
preserved separately. Revision two changed input retention, dependency
classification and command interruption cleanup. Revision three changes only
fixture entry admission, the actual native invocation/log protocol and the
retained generated-header directory layout. All 27 case bodies, their assertion
census, all ten controls and all 35 original body obligations remain unchanged.

This suite is prepared for native execution. It has not been compiled or run as
C++ during preparation. The Python preflight checks inventory, parser rejection
rules and evidence preservation using explicitly synthetic records. Those
checks earn no native source coverage.

The standalone fixture is parsed against genuine header dependencies using the
retained local wx SDK and libclang. The version-specific review receipt records
its exact source hash and diagnostics. That check
performed no object generation, linking or execution and did not parse the
complete original TU or its full application PCH. Its separate review receipt
binds the exact fixture and actual headers.

The proposed lane compiles the complete original `src/slic3r/GUI/FFUtils.cpp`
against its original header, the original application PCH, actual wxGTK and
actual libcurl. It uses function/data sections and linker garbage collection
to link the business, text and HTTP routes without constructing the full
application. There are no replacement declarations, application singletons,
copied target methods, fake HTTP callbacks or modeled positive implementations.

**This lane cannot establish complete FFUtils or fork coverage.** The 35-body
inventory retains `getPid`, all five `GUI_App` language-dependent URL methods,
`CreateWebView`, both inline constructors and all three lambdas. Windows,
macOS and Linux WebView routes remain explicit obligations. Missing compiler
emission is reported as unknown, never as successful coverage or an exclusion.
The inventory is a byte-bound lexical census, not a native AST. Native compile
success and emitted-body observations remain separate evidence.

## Original identity and attribution

| Original file | SHA-256 | Attribution in the frozen scope |
| --- | --- | --- |
| `src/slic3r/GUI/FFUtils.cpp` | `64e4a705e9a5ab5874eac74759ea25a278d1e6f36ab7ee0e1443a92441f92896` | Added native file, 551 changed lines, `custom_or_unresolved_candidate` |
| `src/slic3r/GUI/FFUtils.hpp` | `95296bf0aaa0b334eb41d4c1550c4b6eb36544e63cdcb0a06397c29f244ec8fa` | Added native file, 91 changed lines, `custom_or_unresolved_candidate` |

The source pin is `c45cc8216c184574c36873314ae7caea67c7a1ad`. The scope compares
against content reference `70931e5321fa66966a5bfb251efca0e82307d427`. Neither file
has verified-upstream-reuse attribution in that scope. This identifies a
coverage obligation; the available restored Git history does not establish
individual authorship for every line.

## Planned native behavior

The fixture contains 27 cases and an independently tallied 262,365 assertions.
Of those assertions, 262,144 are the four capability predicates over the
65,536-value unsigned-short domain. That finite-domain traversal is one case,
not 65,536 independent regression cases. Every completed case emits its actual
assertion delta, which the runner checks against the frozen census.

The cases cover:

- Both real preset constructors, the eight printer catalog tuples, unknown
  lookups and changes through the class's public mutable preset map.
- Every PID capability value, status alias/color and listed error code, with
  unknown, differently cased and empty inputs where defined.
- Valid UTF-8 input and byte-exact substring/truncation results, including the
  existing partial-lead-byte behavior. Invalid outputs are never decoded.
  Positive byte offsets are bounded except for a defined `std::out_of_range`
  characterization beyond the end. Negative indices and enormous lengths are
  not manufactured.
- Actual wx string round trips, including an embedded NUL, and real font
  measurements through a shown `wxFrame` and a `wxMemoryDC`.
- Elision boundary comparisons, multiline behavior, progressing window
  wrapping, ASCII word/hyphen/tab wrapping and newline counts.
- Literal rectangle expectations for both scaling axes, exact fits, odd
  dimensions, enlargement and zero dimensions without signed overflow.
- A real system-clock timestamp bracket and actual libcurl URL decoding,
  including embedded NULs, Unicode escapes and the distinction between plus
  signs and percent-encoded spaces.
- Real libcurl requests to a real one-connection IPv4 loopback server, selected
  and case-insensitive headers, prefix-key precedence, preexisting map values,
  duplicate headers, an empty key, HTTP errors with a response body, empty
  selections, peer closure, a refused port and an actual response timeout.

The HTTP server only binds `127.0.0.1`. Proxy variables are removed and loopback
is explicitly excluded from proxying. It retains the received request, intended
response and bytes actually written. It handles a client closing after full
headers without pretending that the entire response body was consumed. The
fixture asserts that the method is GET and that the supplied marker header is
not sent, reflecting the original commented-out `CURLOPT_HTTPHEADER` line.
No public endpoint, certificate, account or authenticated session is used.

All header and key bytes are ASCII because the original callback applies C
`tolower` to plain `char`. All inputs to the DC wrapping lambda are ASCII
because it applies C `isspace` to a wx character. Malformed non-ASCII inputs
would require separate, explicitly uncredited sanitizer witnesses.

## Deliberately unresolved behavior

`wrapString(wxWindow*)` can fail to advance if the supplied width is less than
the first glyph. The normal positive process does not invoke that unbounded
path. Its liveness obligation remains in the source inventory. Width admission
for the tested literal strings uses actual measured glyph extents and fails as
a harness error when the selected font cannot support the specified boundary.

The substring and truncation tests characterize partial UTF-8 bytes without
calling that behavior correct. Similarly, the empty header key and prefix
matching tests freeze current behavior without claiming that the API policy
is desirable. The suite does not repair production behavior.

Allocation failures in libcurl, TLS validation, public networking, redirects,
translated catalogs, `MultiComMgr` state, `GUI_App` configuration, WebView
creation, inactive platforms and all missing emission remain unmeasured.
Exception edges and every other raw compiler branch remain in the report.

## Native prerequisites and execution

The complete TU transitively includes application headers through `GUI_App` and
`MultiComMgr`, even though seven routes are not linked. A real compatible SDK
must provide the actual wxGTK headers, libcurl, GTK3, Boost, Eigen, TBB, cereal
and any further genuine dependencies reported by the application headers.
The repository's bundled libraries and its unchanged PCH are used as source.
The runner does not download or install dependencies.

The suite contains the exact genuine prior CMake-generated
`inputs/libslic3r_version.h`, SHA-256
`45bcb9fba6aa95bc764bddea6738ba05cd5823b11e8f88401a15b7b88baa276b`.
Its 595 bytes were checked against the complete saved failure001 archive, that
archive's evidence manifest and the previously extracted genuine build metadata.
`inputs/generated-header-origin.json` records the archive, member, source pin,
actual saved-artifact identity and template reference. Historical descriptors
are explicitly provenance references, not claims that old runtime paths exist
in a fresh job. The failed origin tests earn no coverage credit.

The runner copies this input into its fresh evidence directory and compiles
against `generated-input/libslic3r/libslic3r_version.h`. Its include directory
resolves both the original bare filename and the original
`../libslic3r/libslic3r_version.h` spelling to that exact retained file. It
verifies both path routes and the actual compiler dependency records
to ensure the exact file was used. An optional `--generated-header` may locate
another copy of the same pinned bytes; other hashes are rejected. No header is
regenerated and no generated ABI macro is forged or redefined.

Under the execution owner's existing real Xvfb display, the invocation is:

```bash
python3 tests/flashforge/ffutils/run.py \
  --job-work-root /absolute/owned/job \
  --build-dir /absolute/owned/job/Orca-Flashforge/build/ffutils-run
```

An optional `--deps-prefix` accepts a genuine wxGTK SDK prefix. An optional
`--skip-mutations` is diagnostic only; verification remains incomplete. Existing
nonempty build directories are always rejected. This profile performs fresh
compilation of the original TU and fixture; it does not reuse unrelated cached
production objects or reset existing counters.

The repository and build directory must both be under the declared job WORK.
The default WORK is the repository's parent directory. Any genuine dependency
inside that boundary is an ordinary hash-bound retained job artifact, including
the generated header. Installed compile dependencies outside it use the existing
`third_party_compile_dependency` role; observed loaded libraries use the existing
`loaded_shared_library` role. Configuration tools and actual linker inputs use
the exporter's existing ordinary path/SHA binding mechanism. It retains their
bytes when inside WORK and records a verified external reference otherwise.
No new environment-role synonym or shared exporter schema change is required.

Each positive/control binary is invoked with no arguments. The actual command
log begins with its single shell-quoted executable token, matching the existing
strict assessor contract. The runner supplies only the explicitly recorded
`FFUTILS_HTTP_ARTIFACT_DIR` input through the environment, binds its value in a
hashed `execution-input.json`, and requires the directory to be the fresh
`http-transcripts` child of that exact binary directory. The fixture independently
checks the environment variable, absolute/canonical path, empty directory and
relationship to its own executable. No logged command is substituted for the
actual argv, and no shared parser rule is relaxed.

The source is compiled with GCC coverage, atomic counters, absolute profile
paths, `-O0`, function/data sections and the application's real prerequisite
headers. The fixture is instrumented so both original inline constructors can
produce genuine header records. Positive metrics are filtered back to the two
original paths. Uninstrumented controls are isolated below `mutants/`.

## Evidence gates and controls

The runner requires exact original Git/source identities, the serialized
35-body census, every named positive case and its assertion delta, actual
wxGTK/libcurl/locale output, no framework errors and unchanged inputs.

Ten semantic controls each change one exact source anchor in a separate whole
TU: printer model mapping, AMS PID, error color, filament error message,
substring start, empty-text line count, containment axis, binary decode length,
case-sensitive header matching and overwriting caller-owned headers. Each must
exit with its named assertion after its exact completed-case prefix. A crash,
timeout, missing case, unexpected assertion, GTK failure or harness error is
not an accepted control result. Each control verifies all original/fixture
bindings and positive binary, object and profile bindings before and after.

The command helper terminates and reaps its owned process group on timeout,
KeyboardInterrupt, SIGINT, SIGTERM or SIGHUP while a command is active, including
surviving members after the leader exits. It records interruption separately and
never accepts it as a passing case or control. SIGKILL cannot be caught; the
execution owner must still establish cleanup before considering evidence from
a forcibly killed runner immutable.

Raw GCC JSON is collected before judging positive test success. Any negative or
noninteger line, branch or function count fails validation without changing the
raw bytes. A failed run or failed collector remains uncredited, with all
available logs, objects, counters, transcripts and raw records retained. No
coverage percentage is available until genuine native execution and independent
acceptance. The runner itself always leaves aggregate `coverage_credit` false.

The result preserves actual compiler and linker commands, tool/shared-library
identities, original dependencies, fixture inputs, generated header, compiled
objects, executable, link section-removal log and complete raw records. It is
not a complete SDK snapshot: system headers omitted by `-MMD`, fonts, theme and
operating-system bytes remain external requirements.

## Preparation check

Run only the following to check source and admission rules without native work:

```bash
python3 -B tests/flashforge/ffutils/inventory.py
python3 -B tests/flashforge/ffutils/preflight.py \
  --receipt /absolute/review/ffutils-preflight.json
```

The preparation receipt explicitly distinguishes synthetic validator tests
from C++ compilation, execution and original-source coverage.
