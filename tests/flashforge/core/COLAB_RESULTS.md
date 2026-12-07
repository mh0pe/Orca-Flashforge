# Core Colab result and adoption

**The third replacement-runtime attempt passed all 40 native cases and 1,338
assertions, its separate semantic and pressure controls, and seven TurboLean
model laws with 440 native/model comparisons.** The complete export was collected,
saved and independently reviewed before this result entered the coverage
assessment. The original production source remains unchanged.

The measured core contribution has 162 / 162 changed emitted lines, 265 / 402
changed raw branch outcomes and 41 / 46 emitted functions overlapping the changed
scope. These observations cover 19 original native candidate files. They do not
establish a complete source-body denominator or 100% contribution coverage. The
rebase gate remains incomplete.

## Exact evidence

| Item | Identity |
| --- | --- |
| Original production commit | `c45cc8216c184574c36873314ae7caea67c7a1ad` |
| Attempt | `retry003-0771be6e64ca` |
| Positive report | `/orca-coverage-evidence/core003/Orca-Flashforge/build/colab-core/RESULT.json` |
| Positive report SHA-256 | `193f7489e560ed915a60314bf7861b45fcb2aae567cf1557a33750bba96a145f` |
| Formal report | `/orca-coverage-evidence/core003/Orca-Flashforge/build/colab-core-contracts/RESULT.json` |
| Formal report SHA-256 | `360903603de3044259b3d1671778c7c6d7b7912fac12e854ee283b50d9ab86ee` |
| Complete export SHA-256 | `03fe584f5d725e5f38ec9bd6c9ac4fff530011342ee1d994e4617b15c2297b4e` |
| Complete export bytes | 378,987,728 |
| Accepted native executable SHA-256 | `b112345f58938966e82a2453ad1324b3a168bd0db2dc25e9793200c768de521d` |
| Accepted native executable bytes | 256,038,064 |
| C++ fixture SHA-256 | `d1d1045503ae83d9d20ce1fb72e54b6e4581ad4979b49fd35434112f66498aca` |
| Fixture runner SHA-256 | `61ad372a735eca477cd1eebab9cd1d6c5c05a388f2035249c9dcc9d6a4e44f8a` |
| Adopted aggregate SHA-256 | `db180f5515f459ad8109fecd6774a1ea25a0f251b871b296a307c51c4ffd6aed` |

The original report bytes retain their absolute Colab runtime paths. The
assessment resolves their relocated artifacts through the recorded paths and
hashes. Adoption does not rewrite a report, profile or captured fixture README.
The original [README.md](README.md) remains part of the recorded fixture; this
separate document records the completed run and its acceptance.

The independent receipts are copied byte for byte:

- [Archive and report bindings](colab-archive-review.json): all 2,017 payloads,
  1,164 distinct retained bindings and 1,513 binding occurrences; no export errors.
- [Positive execution and preservation](colab-native-review.json): every case
  log, exact execution profiles, actual archive members, source identities and
  both retained failed attempts.
- [Original raw coverage](colab-raw-review.json): all fourteen GCC JSON groups
  decoded independently, with no negative or invalid counts discarded.
- [Controls, pressure and formal evidence](colab-supporting-review.json): exact
  failure witnesses, separate pressure configuration and the executed proof and
  comparison corpus.
- [Assessment artifact closure](colab-assessment-closure.json) and
  [extraction receipt](colab-extraction-review.json): 431 mandatory payloads,
  1,558,400,238 expanded bytes, plus five small audit-context files, all verified
  after selective extraction.
- [Assessment invocation](colab-assessment-run.json) and
  [adoption recipe](colab-adoption.json): the exact accepted inputs, unchanged
  assessment bytes, metadata updates and resulting hashes.

The independent review receipts retain their original statements that the
reviewers had not yet modified the aggregate. The later adoption is recorded
separately in `colab-adoption.json`.

## What executed

The official Google Colab CLI ran the owned CPU job with one compiler job. The
positive executable links actual original core and CGAL archives. Its cases
exercise application configuration and bindings, cache formatting and ordering,
real slicing and vendor/firmware exports, G-code flow calculations, model and
preset behavior, CGAL geometry and the pressure-gap boundary characterization.

The retained cache has 229 production objects and 22 inherited-test objects.
Independent comparison verified 697 unchanged cache artifacts and 251 admitted
source identities. Of those sources, 229 production files match the original
Git blobs exactly; seventeen inherited-test sources also match. Five inherited
test sources carry previously admitted compatibility adaptations, with a sixth
repair in their shared test helper. These inherited tests supply build/link
inputs and receive no positive core release coverage credit.

The actual thin main-core archive resolves to all 191 recorded original objects.
The original dependency-module link attempt remains recorded with exit 1. The
explicit real-module fallback then passed. It uses real available libraries and
the original NanoSVG header for the documented headless link support. This
adaptation does not prove equivalence to every pinned upstream SDK arrangement,
and the earlier original CMake graph was not fully restored.

The positive fixture compiles with the original release flags. Only the fixture
receives `-fno-access-control`; production class tokens and archive objects remain
unchanged. The genuine generated header retains
`ORCA_CHECK_GCODE_PLACEHOLDERS=0`, and the fixture retains `NDEBUG`.

Every case executes inside a genuine `tbb::task_arena(1)` while a genuine
`tbb::global_control` limits allowed parallelism to one. All forty logs contain
the matching single case result, and all eighty before/after snapshots contain
exactly these typed values:

```json
{
  "ndebug": true,
  "orca_check_gcode_placeholders": 0,
  "tbb_max_allowed_parallelism": 1,
  "tbb_task_arena_max_concurrency": 1
}
```

The first observation precedes case directory, resource and main-thread setup.
The second follows the complete case body. This establishes the recorded release
scheduling configuration. Concurrent execution, other build configurations and
other platforms remain obligations.

## Raw coverage and remaining gaps

The fourteen selected notes match their admitted original objects byte for byte.
Their selected counters match the isolated positive profile tree, and every
GCNO/GCDA pair has matching version and stamp fields. Independent decoding
validated 504,409 line records, 327,553 branch records and 139,470 function records
across 3,797 source records. These raw censuses include dependencies and the
fixture, so they are not the original-code coverage denominator.

Coverage is attributed only to bound original source identities in the frozen
changed-source scope. The independent reconstruction and gcovr projection agree
on every measured candidate file:

| Core changed emitted scope | Executed / emitted |
| --- | ---: |
| Physical lines | 162 / 162 |
| Raw branch outcomes | 265 / 402 |
| Functions overlapping the changed scope | 41 / 46 |

All 137 uncovered branch outcomes remain counted, including exception outcomes.
A source record with no changed emitted line does not establish execution of a
missing or deleted source obligation. The compiler's emitted-function inventory
does not establish a complete independent function-body inventory.

The inherited suite, failed attempts, semantic mutants and pressure variants
have separate profile locations. None is merged into the positive release
cohort. The run no longer contains the earlier negative raw counters, but this
does not prove their underlying cause or correct concurrent profiling behavior.

## Exact controls and pressure comparison

Two distinct complete-TU semantic mutations produce four intended failures:

- Inverting the placement guard fails `binding_add_and_update` at the required
  retained-placement assertion.
- Ignoring the flow ratio fails the linear, clockwise and counterclockwise
  flow cases at their respective volume-per-distance assertions.

Each execution must return the ordinary assertion-failure exit code and the
exact designated failure text, with the required execution profile. Compilation
failures, timeouts, crashes and unrelated assertions do not count as semantic
rejections.

Pressure validation is separate. Only the original `PressureEqualizer.cpp` is
rebuilt with `-UNDEBUG`; its fixture object remains release-compiled, so the
fixture's `ndebug: true` observation is expected. The unchanged original case
passes exactly seven assertions. Restoring the historical assertion fails with
`SIGABRT` and the exact `m_gcode_lines[idx_orig].extruding()` diagnostic. This is
one assertion-restoration comparison, not an additional positive release run.

The positive core report's standardized `mutants_rejected` value is zero.
Accordingly, the aggregate's existing 95 native/Python and 35 JavaScript rejected
semantic-control totals remain unchanged. The two core source mutations, four
intended failures and one pressure restoration are recorded explicitly and
separately in `latest-runs.json`.

All four variant executables were deliberately retired after their identities
and outcomes were recorded. Their bytes are absent. The exporter lists the two
semantic retirements; the pressure runner uses a different retirement field, so
its two retirements are documented directly from the pressure report. Their
objects, profiles where applicable, commands and failure evidence remain.

## TurboLean evidence

The actual public TurboLean source is pinned to
`cf2b536909b0c2ef1ee006dcea66e55e3e287d3a`, and its admitted executable hash is
`09448f8b0733a90c5ce59971af2e44bff93d9854787af948b21705ed101dd9a5`.
Lean 4.35.0 uses the standard kernel. The seven verified declarations are:

- `reorder_length`
- `reorder_membership`
- `reorder_header_prefix`
- `update_preserves_id`
- `disabled_placement_preserved`
- `enabled_placement_replaced`
- `binding_update_idempotent`

Review checked twelve actual process records and twenty-four retained output
streams, theorem results and the fresh independent axiom audit. Only the allowed
standard axioms `propext`, `Classical.choice` and `Quot.sound` may occur. Both the
deliberately false ordering claim and the admitted-proof control were rejected.

The native/model comparison corpus contains eight exact cache-byte comparisons
and 432 distinct typed binding rows covering the full recorded Cartesian input
set. All 440 comparisons match. The report has nine file-comparison records
because the 432 binding rows share one JSON corpus. Their raw JSON byte hashes
can differ while the independently parsed, typed values compare exactly.

The retained theorem logs disclose the Git 2.43 fallback: locality optimization
was disabled and Lake rechecked dependent declarations. Tool executable bytes
are external environment references with admission/report identities, not newly
downloaded or independently rehashed local executables. These standard-kernel
models and finite comparisons do not prove arbitrary C++ refinement or increase
native branch coverage.

## Failed attempts remain visible

| Attempt | Retained outcome | Positive coverage treatment |
| --- | --- | --- |
| Interrupted historical continuation | Its final outcome remains unknown | No inferred pass or failure |
| Core001 | 39 / 40 cases passed; an incompatible release-template expectation failed, and raw GCC JSON contained two branch counts of `-1` | No credit; complete failed archive and omitted-output supplement retained |
| Core002 | 18 cases and 1,010 assertions completed before `export_bbl_vendor` timed out at the unchanged 90-second limit | No credit; complete failed archive and final metadata retained |
| Core003 | All forty cases, separate controls, pressure comparison and native/model checks passed; complete export verified | Accepted only for its measured original release cohort |

Source inspection supports a global-limit/task-arena barrier mismatch as a
possible explanation for Core002. Its blocked stack and actual arena value were
not captured, so that explanation remains inferential. Core003 passed the
previously blocked case under the two observed limits of one; it does not turn
the missing historical observation into a measured fact.

The retry preserved all fifteen mutable link/support artifacts, the complete
previous failed tree, both prior launch records and the original immutable
inputs before applying the two reviewed fixture changes. It rechecked the
protected cache, sources, prior input sets and historical destinations after the
unchanged frozen continuation completed. The historical physical staging trees
are outside the exported WORK directory. Their recorded before/after checks are
supported by the complete earlier archives and exact supplemental payloads.

## Canonical assessment and reproduction

The accepted aggregate now contains nineteen native/Python reports and four
separately reviewed JavaScript reports. It measures 77 / 264 native candidate
files, 5,266 / 5,284 changed emitted native lines, 4,619 / 7,066 changed raw branch
outcomes and 633 / 640 emitted functions. It records 2,503 native regression
cases excluding protocol vectors, 570,130 native assertions, 44 Python cases and
237 JavaScript cases, for 2,784 regression cases excluding protocol vectors.
The three formal suites contribute twenty-one theorems and 16,588 comparisons.

The exact adopted assessment is copied from the completed provisional assessor
output into both `tests/flashforge/coverage-assessment.json` and
`build/coverage-assessment.json`. Its evidence validation has zero invalid
reports and zero current test/proof-fixture drift. The full completeness gate
still exits with status 2, with `eligible_for_rebase: false` and unset
whole-source percentages. There remain 186 nonempty unmeasured native candidate
files, one empty translation-unit integration obligation, missing measured
branches, script/deletion/packaging obligations and Windows/macOS execution.

To reproduce assessment, first restore the complete hash-verified export and
the exact selectively extracted closure under `/orca-coverage-evidence/core003`.
Preserve original report bytes and paths, including every transitive binding.
Use the full nineteen-run, three-formal-report command recorded in
`colab-assessment-run.json`; retain its source, fixture and assessor hashes.
The adoption recipe records the exact copy operations and resulting metadata
hashes. This documentation update runs no additional native or formal tests.

The owned core runtime was stopped through the official CLI after the complete
export was saved. Button job004 also has a complete collected and saved export
with its runtime stopped, but its independent acceptance is pending at this
adoption checkpoint. Choice and progress have launched separately without
accepted results here. None adds a report, case, control or coverage count to
this aggregate.
