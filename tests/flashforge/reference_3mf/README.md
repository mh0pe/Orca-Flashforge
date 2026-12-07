# Original 3MF importer reference coverage

This suite calls the frozen Orca-Flashforge importers using nine public reference
files retained byte for byte in `tests/flashforge/reference_corpus/manifest.json`.
The production source pin is
`c45cc8216c184574c36873314ae7caea67c7a1ad`.

`oracle.py` independently reads package relationships, model XML, the recursive
object/component/build graph, declared affine transforms, and literal project
settings. It derives instanced triangle counts and world bounds without calling
the native importer. The C++ fixture compares the original native result with
those source-derived expectations.

## Scope

The default registry has 28 executions:

| Inputs | Native modes | Executions |
| --- | --- | ---: |
| Five official 3MF Consortium examples | Full BBS importer and legacy importer | 10 |
| Two complete multicolor projects | Full, model-only, configuration-only | 6 |
| Two negative package relationship examples | Full BBS importer, expected rejection | 2 |
| Official box and complete Kuwait project | Cancellation at stages 1, 2, 3, 5, 6 | 10 |

Positive geometry checks compare instanced triangle count, instance count, and
six world-bound coordinates. Project checks additionally compare the literal
filament colors, filament types, printer model and nozzle variant, and plate
count where present. Cancellation checks require that execution reach the
requested callback stage, stop callbacks there, and return false. Negative
packages must return false without manufacturing model objects.

The vertex-color pyramid and textured example exercise geometry import only.
Their presence does not establish preservation, display, or export of vertex
colors, materials, UV coordinates, or textures. Project filament settings are
checked as configuration values; no rendered-color equivalence is asserted.
All model parts in this bounded corpus use millimeters. Other units, GUI flows,
printer communication, slicing/export correctness, Windows, and macOS are not
exercised by this suite.

The legacy importer scans model entries differently from the BBS importer.
Malformed package relationships are therefore tested as rejection cases only
through the BBS entry point. Failures on valid files remain recorded failures;
the oracle does not replace expected geometry with native observations.

## Execution and evidence

The runner requires an independently restored, admitted original core cache.
It verifies the archive and every original member hash, checks the current
production tree against the frozen commit, and confirms the compiler and gcov
executables match the admitted GCC 13.3.0 cohort. It compiles only the new
fixture. Include/link path relocation does not rewrite the cached objects or
production source.

```sh
python tests/flashforge/reference_3mf/run.py \
  --core-cache /path/to/restored/core-cache \
  --corpus /path/to/reference-corpus \
  --dependency-records /path/to/package-restoration-records \
  --restoration-receipt /path/to/cache-restoration-receipt.json \
  --core-archive /path/to/Orca-Flashforge-Core-Retry-003-evidence.zip \
  --build-dir /path/to/fresh/reference-3mf-run
```

Each run requires a fresh directory. `GCOV_PREFIX` redirects all counters into
that run, so historical core counts and other runs cannot enter its coverage.
Every native case observes release ABI and the real TBB global/task-arena limit
of one before and after execution. The runner retains native logs and reports,
the independent oracle, original input files, actual dynamic library hashes,
compiler identities, original archive/link/flag records, selected unchanged
compiler notes, fresh runtime counters, and original compressed GCC JSON.
Credited original source and header bytes are bound to the frozen Git blobs.

`--case` explicitly registers a bounded diagnostic subset. Its report states
that selection and sets `verification_complete` to false, preventing admission
by the aggregate assessor. It is not a claim that omitted reference cases passed.
`--binary-from` can reuse a prior fixture binary only when its source bindings
and binary hash match exactly; runtime counters still use a fresh directory.

The suite does not claim exhaustive format conformance or whole-project
coverage. Aggregate coverage is calculated by the existing unchanged assessor.

## Assertion sensitivity

`controls.py` executes the same native binary with three deliberately incorrect
oracle values: one extra box triangle, an incorrect box world-bound coordinate,
and an incorrect Kuwait filament color. Each must fail at its specific native
assertion. These checks keep their own counter prefixes outside the positive
run, and their counters receive no coverage credit. They are fixture-sensitivity
checks, not production mutation tests.

```sh
python tests/flashforge/reference_3mf/controls.py \
  --positive /path/to/passed/reference-3mf-run \
  --build-dir /path/to/fresh/reference-3mf-controls
```

`bundle.py` exports the complete hash-bound positive run, both retained failed
setup attempts if supplied, the isolated sensitivity controls, and all seven
original license/attribution sidecars for the selected 3MF sources. Its outer
inventory binds the added attribution files without rewriting the native
execution report. The native report and its raw compiler artifacts stay
immutable after execution.
