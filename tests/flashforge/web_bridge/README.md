# Frozen web bridge execution evidence

This suite executes the complete original `resources/web/orca/js/globalapi.js` from fork commit `c45cc8216c184574c36873314ae7caea67c7a1ad`. It reads the file directly from Git, checks its Git blob identity, and saves the exact bytes under the run's `source/` directory. It does not edit production files, copy target functions into a replacement module, prepend a wrapper, or replace any of the 22 custom function implementations.

The scope is one complete script under a declared Node profile. `home.js` is retained as an explicitly unexecuted source obligation. This suite does not make the repository eligible for rebase and does not establish 100% coverage of the custom code.

## Run

Use a new empty evidence directory:

```sh
python3 tests/flashforge/web_bridge/run.py \
  --build-dir build/web-bridge-final \
  --node "$CODEX_PRIMARY_RUNTIME_NODE"
```

`--node` can name another real Node executable. The selected runtime must expose its bundled Acorn parser through `process.binding('natives')`; the runner fails if that API is unavailable. This is an undocumented Node interface, recorded explicitly in the report. No npm dependency installation or network call is required.

The runner retains and executes a regular `node-runtime` file inside the evidence directory. It first attempts a hardlink and otherwise makes a byte-for-byte copy, verifies the SHA-256 before execution, and verifies it again afterward. This makes the reported executable bytes recoverable. The run also retains the exact bundled Acorn source, its version and digest, all fixture files, complete original source files, per-function source slices, stdout/stderr, mutant sources and results, the original V8 result, and the derived observations. A later run can use an earlier retained executable with `--node build/web-bridge-final/node-runtime`, allowing a hardlink without another runtime allocation.

## Behavior exercised

The fresh successful fixture has 75 cases and 151 assertions. Expected values are constants, exact callback/payload identities, external call traces, or explicitly supplied state transitions. The expectations do not call a second copy of a target function.

| Original functions | Exercised behavior |
| --- | --- |
| `GetFullToday`, `GetFullDate`, `Unixtimestamp2Date` | Padded and double-digit fields, UTC day and year boundaries, leap day, negative epoch, fractional and string inputs, invalid date |
| `Array.prototype.in_array` | Exact delimiter boundaries, absent values, coercion, duplicates, comma-containing elements, empty values, custom separator |
| `String.prototype.trim`, `ltrim`, `rtrim` | Both ends and one end, empty input, whitespace-only input, Unicode whitespace, non-string receiver |
| `GetQueryString`, `GetGetStr` | Percent decoding, legacy Unicode decoding, duplicates, empty and missing values, query-name regex behavior, malformed regex, fragments |
| `IsJson` | Objects, arrays, scalars, JSON null, malformed input and undefined input |
| `HttpReq` | Case-insensitive GET and POST dispatch, exact argument/callback forwarding, unsupported methods, invalid action, collaborator failure |
| `setCookie`, `getCookie`, `checkCookie`, `clearCookie` | All four expiry/path construction combinations, default arguments, numeric coercion, read positions, missing/empty values, legacy encoding, clear expiry, recorded implicit globals |
| `IsInSlicer`, `SendWXMessage` | Case-insensitive user-agent match, ordinary browser behavior, exact message identity, log/dispatch order, missing bridge, bridge error |
| `RemoveCssLink`, `AddCssLink`, `CheckCssLinkExist` | Link attributes, exact matching counts, duplicate removal, absent matches, unrelated links |
| `SwitchDarkMode`, `ExecuteDarkMode` | Top-level initial registration, light and dark states, idempotent insertion, existing duplicates, user-agent substring behavior, both poll-driven transitions, repeated interval registration |

The fixture verifies at its end that all 18 global function identities and four prototype method identities remain those installed by the original file.

## External collaborators and limits

`collaborators.cjs` supplies recorded external surfaces: a minimal head/link collection, jQuery-shaped selection and HTTP methods, navigator user-agent, WX `postMessage`, a cookie-header getter and write recorder, a controlled clock, and captured timer registrations. These expose arguments and output state for assertions. They do not implement the custom functions under test.

Date operations, regular expressions, JSON parsing, strings, arrays, legacy escape functions and decoding are the actual runtime operations. A `Date` subclass changes only the time supplied by a no-argument constructor; explicit timestamps and date calculations use the actual `Date` implementation. Tests use UTC. Location values use Node's real `URL` implementation.

The captured string interval is dispatched manually against the original functions. There is no real asynchronous scheduler. Cookie writes are recorded without a simulated browser cookie jar. The selector collaborator recognizes only the literal selector shape used by the source, without implementing jQuery escaping or selector parsing.

The following remain outside the evidence: a real browser DOM and layout, actual jQuery, network requests, a native WX host, browser cookie persistence/path/expiry behavior, timer scheduling, CSP, other timezone profiles, homepage behavior, other custom JavaScript, and execution on Windows or macOS. No TurboLean JavaScript importer or universal equivalence result is claimed.

## Coverage and source-body inventory

The fixture starts Node Inspector precise coverage with `callCount: true` and `detailed: true` before loading the complete source through `vm.Script`. The full `Profiler.takePreciseCoverage` response is saved as `v8-precise-raw.json`, including non-target runtime/fixture entries. Mutant runs execute separately without coverage collection and cannot contribute to the positive profile.

Acorn parses the entire original script independently of V8's executed function list. Its 22 explicit function definitions include the four assigned prototype functions. The inventory records syntax kind, definition/body locations, UTF-16 start and exclusive end offsets, and retained source-slice hashes. Every definition joins uniquely to one V8 function outer extent using both exact offsets. The single remaining V8 function record must span the whole script. A missing, duplicate or unexpected body mapping fails the runner.

The fresh run reports:

| Observation | Count |
| --- | ---: |
| Explicit AST function bodies | 22 |
| Bodies with an exact V8 extent and positive execution count | 22 |
| Source V8 function records, including whole-script entry | 23 |
| Emitted V8 range records | 58 |
| Emitted range records with positive counts | 58 |
| Emitted range records with zero counts | 0 |

These are observations of V8's hierarchical range format. The range count is not an independently enumerated control-flow graph denominator. It is not a line, statement or CFG branch coverage percentage. The original range records are retained, and any zero-count records would remain in the derived report. Executing all explicit bodies does not prove all possible behaviors, input values, exceptions, generated functions or browser integration paths.

## Semantic controls

Eleven deliberate mutants each change a precise, count-checked anchor in a temporary copy of the whole file. A mutant is credited as rejected only when the process exits with code 1, produces a normal failed test result, has no source-load or coverage error, and the named expected case records `ERR_ASSERTION`. A parse failure or unrelated exception does not satisfy this condition.

| Mutation | Required rejecting case |
| --- | --- |
| Remove month padding | `today_padded` |
| Replace delimiter membership with substring membership | `array_element_boundaries` |
| Remove query decoding | `query_percent_decoding` |
| Return an object for invalid JSON | `json_invalid_is_null` |
| Forward a payload through the GET wrapper | `get_forwards_only_url_and_callback` |
| Treat cookie seconds as milliseconds | `cookie_expiry_and_path` |
| Reverse the WX user-agent guard | `wx_without_slicer_logs_but_does_not_dispatch` |
| Skip the last matching stylesheet during removal | `remove_multiple_css_links` |
| Append another stylesheet on every dark-mode call | `dark_mode_idempotent` |
| Keep the dark stylesheet in light mode | `light_mode_removes_matching_links` |
| Halve the polling interval | `startup_light_theme_and_interval` |

All eleven were rejected by their specified semantic assertion in the fresh run. This demonstrates sensitivity to those changes, not completeness against arbitrary mutations.

## Characterized source behavior

Several surprising behaviors are intentional test expectations because they occur in the original source:

- Membership uses comma delimiters and coercion. `['a,b'].in_array('a')` and `[].in_array('')` both return true.
- Cookie lookup does not check the start of a cookie name. With `userid=prefix; id=correct`, `getCookie('id')` returns `prefix`.
- Cookie writing uses legacy `escape`, while reading uses `decodeURI`. The retained Unicode write `%u4E2D` causes `URIError` when read; reserved `%3F` remains encoded.
- Cookie reads and checks assign the globals `c_start`, `c_end`, and `username`.
- Query names are inserted into a regular expression without escaping. A name such as `a.b` matches a wildcard character, and an unmatched bracket throws.
- Theme detection accepts any case-insensitive `dark` substring, and each `SwitchDarkMode` call registers another interval.

These are source characterization results. The suite does not modify them.

## Report contract

`RESULT.json` has `coverage_kind: "v8_precise"`. Its `source`/`source_sha256` pair binds the retained whole-file source. `source_binding.original_path` and `git_blob` identify the original frozen path; `source_commit` is the immutable fork pin. `fixture_files_sha256` binds the executed fixture snapshots. `runtime.executable`/`executable_sha256` bind the retained executed Node binary. `parser.source`/`source_sha256` bind the actual parser source.

`positive_execution`, `independent_inventory`, `coverage.raw` and `coverage.observations` identify their separately hashed artifacts. `mutation_controls` records changed source bytes, expected failing case, rejection, result and explicit exclusion from positive coverage. `steps` preserves each command, exit code and stdout/stderr digest. `artifact_sha256` binds every other retained file, including all source slices and negative-control sources. Paths in artifact maps are relative to the report directory. Command records also retain the actual absolute paths used at execution.

`whole_custom_source_inventory_complete`, `whole_custom_source_100_percent_coverage`, `universal_javascript_equivalence_proved` and `eligible_for_rebase` remain false. The only complete inventory claim is the explicit function syntax in this one parsed file. A consumer must validate the raw artifacts and exact source-body joins before aggregating this evidence, and must keep V8 observations separate from GCC and coverage.py denominators.
