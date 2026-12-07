# Public 3MF reference execution results

## Outcome

The frozen original native code passed all **28 registered executions and 328
assertions** on Better Colab slot 01. Three deliberately incorrect oracle
controls each failed at the intended assertion. The controls used isolated
counter directories and contribute no coverage or production-mutation count.

The source pin is `c45cc8216c184574c36873314ae7caea67c7a1ad`. Production source,
old fixtures, coverage assessor, and coverage gate were unchanged. The runner
verified the admitted original archive and all 191 of its object members, plus
the inherited link inputs, compiler notes, flags, and generated header. Only
the new fixture was compiled.

The runtime used the admitted GCC/gcov **13.3.0**, gcov JSON format **1**, Linux,
the recorded release ABI, and actual TBB global/task-arena concurrency **1**
observed before and after every case. Restoring the required system dependency
cohort added 46 packages with zero upgrades and zero removals; exact package
versions, library hashes, and the inspected package plan are retained.

## Native observations

The official examples passed through both the BBS and legacy import entry
points. Both complete projects passed full, model-only, and configuration-only
loading. Triangle counts below are exact; all six world-bound coordinates also
matched the independent XML/build-graph oracle within the declared tolerance.

| Source reference | Native objects | Native volumes | Build instances | Instanced triangles | Plates |
| --- | ---: | ---: | ---: | ---: | ---: |
| Official box | 1 | 1 | 1 | 12 | 0 |
| Official multiple cylinders | 6 | 6 | 6 | 528 | 0 |
| Official vertex-color pyramid | 1 | 1 | 1 | 4 | 0 |
| Official multiple textures | 1 | 1 | 1 | 96,692 | 0 |
| Official production-extension box | 1 | 1 | 1 | 12 | 0 |
| Kuwait complete project | 2 | 19 | 2 | 161,080 | 2 |
| Turkey complete project | 2 | 17 | 2 | 229,560 | 2 |

The projects preserved the literal source configuration values tested:

| Project | Filament colors | Filament types | Printer model | Nozzle variant |
| --- | --- | --- | --- | --- |
| Kuwait | `#00793D`, `#000000`, `#CD1126`, `#FEFEFE` | Four `PLA` entries | `Bambu Lab A1` | `0.4` |
| Turkey | `#E30A16`, `#FEFEFE` | Two `PLA` entries | `Bambu Lab A1` | `0.2` |

The two negative conformance references returned false and left zero model
objects because their declared package model targets do not exist. For the box
and Kuwait project, cancellation at stages 1, 2, 3, 5, and 6 reached the
requested stage, stopped callbacks there, and returned false.

The vertex-color and texture examples establish geometry import behavior.
Color/material/UV/texture preservation and rendering are outside these checks.
Project filament configuration is compared as data. Slicing, export,
interactive GUI workflows, printer behavior, and other platforms remain
outside this suite.

## Coverage evidence

The successful run retained **11 raw GCC reports**: ten unchanged production
translation units plus the fixture translation unit, whose emitted original
header bodies retain their original source bindings. The reports bind 74
original source/header files to the frozen Git blobs. Each raw report has its
unchanged compiler notes and fresh runtime counters. Historical core profiles
and sensitivity-control counters were excluded from the positive run.

The original translation units with emitted profiles were `AppConfig.cpp`,
`Config.cpp`, `Format/3mf.cpp`, `Format/bbs_3mf.cpp`, `Model.cpp`,
`PlaceholderParser.cpp`, `Preset.cpp`, `PresetBundle.cpp`, `PrintConfig.cpp`, and
`utils.cpp`.

Code-coverage percentages are calculated separately by the existing unchanged
scope assessor. Full importer execution and the reference pass rate do not
imply that all custom changed lines or branches are covered. In particular,
the scoped changes in `bbs_3mf.cpp` are comments, so custom changed-line gains
must come from measured supporting code/header bodies and the assessor's
function accounting.

## Retained attempts and integrity

| Attempt | Result | Retained explanation |
| --- | --- | --- |
| `run-001` | Failed before native execution | New fixture namespace alias conflicted with an original header; fixed only the fixture alias. |
| `run-002` | 28 cases and 328 assertions passed; export failed | Collector attempted a noncanonical `Format/../PrintConfig.hpp` Git path; fixed canonicalization and reran the entire suite. |
| `run-003` | Passed, complete raw coverage | Fresh profiles, complete native registry, all artifact and original-source bindings retained. |
| `controls-001` | Three intended assertion failures | Wrong triangle count, world bound, and filament color each rejected by the specific expected assertion. |

After the complete run, a transport timeout was followed by a same-identifier
retry that encountered the runner's fresh-directory guard. It performed no
native execution and received no counter credit. Its separate receipt records
the observed wrapper exit and the completed positive report identity.

The positive native report stayed immutable after execution. Seven upstream
license/attribution sidecars were added through the outer export inventory;
their bytes match the unchanged corpus manifest. The export retains complete
artifact closure for the positive run and both failed attempts, plus the
separate sensitivity-control logs.

| Evidence | SHA-256 |
| --- | --- |
| Export archive, 107,337,877 bytes, 494 bound payloads | `ed4ca42c037619251068772f28c8011987dbe8209ff0c9928cc893ec80404153` |
| Positive `RESULT.json` | `868c50dfb8ea971d1f68c5d8d7574c09a772bc92883078f830cc9d03ccf3dfce` |
| Sensitivity-control `RESULT.json` | `0737df240582ebd5110b9425a12c4405236e3901307e90d94549e8d635b2a82b` |
| Public corpus manifest | `8761cc87fb0bc7f6fcd877e43bd9cf81386f836b332d88b8cb031ba392dc46b0` |
| Reused admitted core evidence archive | `03fe584f5d725e5f38ec9bd6c9ac4fff530011342ee1d994e4617b15c2297b4e` |
