# HLS customization characterization

This suite executes the complete original `resources/web/orca/js/hls.js` from frozen fork commit `c45cc8216c184574c36873314ae7caea67c7a1ad`. It tests the two changed functions through the bundled CMCD controller, its actual playlist-loader wrapper, and its serializer method. Production bytes are never rewritten for the positive run.

## What changed in the fork

The canonical npm `hls.js` 1.5.6 `dist/hls.min.js` reconstructs the fork byte for byte after exactly three deletions:

1. Remove the five bytes `var n` from minified function `os`.
2. Remove the five bytes `var e` from minified function `ps`.
3. Remove the final LF byte.

The npm metadata, archive integrity, source hashes, original Git blob, and exact byte offsets are recorded in `fixtures/provenance.json`. The untouched canonical comparator and its package license are retained in `fixtures/`. The primary package source is <https://registry.npmjs.org/hls.js/1.5.6>.

Although the declarations appear after `return`, JavaScript hoists their bindings. Their deletion changes which variables the earlier assignments write:

| Function | Upstream binding | Fork binding | Observed consequence |
|---|---|---|---|
| `os`, the minified `throwError` with inlined `format` | Local `var n` | The enclosing factory's property-key conversion function `n` | A CMCD serialization error corrupts subsequent controller construction. Non-callable values cause `TypeError: n is not a function`; a callable value can silently replace loader getters. |
| `ps`, `serializeByteSequence` with inlined `base64encode` | Local `var e` | Outer IIFE parameter `e`, used for worker initialization | The lexical binding changes. The finite public-input comparisons have not demonstrated a user-visible output difference from this deletion alone. |

`inventory.cjs` independently parses both complete sources with the pinned Node runtime's actual Acorn parser. It checks the missing local declarations, the enclosing bindings, and both function extents. The V8 coverage records must join those exact UTF-16 definition extents.

The frozen application's `resources/web/orca/js/home.js` constructs `new Hls()` without a CMCD option. These tests establish reachability through HLS's exposed CMCD configuration. They do not establish that the normal printer-camera workflow currently activates CMCD or triggers this defect.

## Tests and controls

The positive run has 56 cases, each exercising a loader-wrapper operation and a direct serializer operation in fresh VM realms. Wrapper cases repeat the request and check that the original request, configuration, and callback objects reach the transport boundary. Every case checks subsequent controller construction and its loader getters.

Inputs include ordinary, empty and control-containing strings; numeric limits; arrays and nested arrays; Map, Set, object, BigInt, function and Symbol values; Date; real typed arrays; typed-array proxies and prototype objects; cyclic objects; query and header serialization; key filtering; and an explicitly injected `btoa` failure. The oracle records expected encoded fields, error categories, request preservation, and the existing shared-binding defect.

Four separate complete-bundle controls use the same corpus:

- The untouched canonical HLS 1.5.6 bundle.
- The fork with only local `var n` restored.
- The fork with only local `var e` restored.
- The fork with both declarations restored. These bytes equal the canonical bundle with its one final LF removed.

The runner compares 448 original/control observations. Only the declared subsequent-construction differences are accepted. Restoring `var n` prevents the demonstrated corruption. Restoring only `var e` leaves the existing corruption in place and produces no observed difference in this corpus. These finite comparisons are not a universal equivalence proof.

Three further semantic mutants alter the byte-sequence delimiter, invert its type guard, or change the serialization error class. A mutant counts as rejected only if the expected case produces actual assertion failures. Syntax errors, missing files, execution exceptions in the harness, and unrelated process failures do not qualify.

## Runtime and evidence

Run from the repository root with the already preserved Node executable:

```bash
python3 tests/flashforge/hls/run.py \
  --build-dir build/hls-characterization \
  --node build/web-bridge-final/node-runtime
```

Use a fresh output directory for each run. The runner requires the verified Node v24.22.3 executable hash, preserves the executable as a regular hardlink or byte-identical copy, and runs that preserved file. It snapshots all executed fixtures, retains every subprocess stdout/stderr and exit status, saves the actual bundled parser source, and hashes all evidence artifacts. The original V8 profile is collected before any mutated-source process runs.

The completed run in `build/hls-characterization/RESULT.json` records:

- 56 original-source cases and 1,428 original-source assertions passed.
- 26 cases deliberately characterize the existing shared-helper defect.
- Both affected original function bodies executed.
- All 12 observed V8 ranges in those two functions had positive counters.
- All 448 finite control comparisons met their explicit expected outcomes.
- Three semantic mutants were rejected by the intended assertion failures.

The reported V8 ranges are not a control-flow-graph branch denominator, a statement denominator, or line coverage. They must not be reported as 100% coverage of this file or of Flashforge's custom code. The untouched vendor bundle contains many other functions outside the two-function customization target.

The suite uses real Node VM, V8 profiling, JavaScript built-ins, `btoa`/`atob`, and original HLS classes. Its explicit external collaborators are the `self` global, a fixed clock reading, a no-op console, HLS event-registration methods, and an underlying transport-loader recorder. It does not exercise a browser DOM, media decoding, real network transport, the native WX bridge, or worker/transmux execution. Linux results do not establish Windows or macOS behavior. No JavaScript TurboLean refinement proof is claimed.

Passing characterization tests preserve the current defect as observed behavior. A later production fix should deliberately update that expectation and retain the restoration and regression controls, rather than silently reclassifying the defect as correct behavior.
