# Guide selection customization characterization

This suite exercises the two guide entrypoint changes in frozen fork commit `c45cc8216c184574c36873314ae7caea67c7a1ad`:

- `resources/web/guide/21/21.js`: `GotoFilamentPage` calls `OnExit` before deciding whether to navigate.
- `resources/web/guide/24/24.js`: `ConfirmSelect` calls `OnExit` before deciding whether to send the finish command.

The upstream content reference is `70931e5321fa66966a5bfb251efca0e82307d427`. Both upstream entrypoints call `OnExitFilter`. The tests execute complete source files. They do not extract, wrap, replace or stub the `OnExit` result or the original `SendWXMessage` helper.

## Observable behavior of the customization

`OnExit` collects the checked inputs currently present in the DOM. `OnExitFilter` collects the cached selection map. Filtering saves selection state in that map, then removes nonmatching printers from the DOM. The two save paths can therefore produce different counts and messages.

| Scenario | Fork behavior | Upstream-call control behavior |
|---|---|---|
| No printer nozzle selected | Actual `OnExit` returns zero, shows both notice elements, and sends no save message. The entrypoint does not continue. | Sends an empty save, returns zero, and leaves the notice hidden. The entrypoint does not continue. |
| One selected nozzle with no filter | Saves that nozzle and continues. | Same result when the cache and DOM agree. |
| Two nozzles on one model | Actual `OnExit` returns two, while the payload contains one model with both nozzle values. | Same count and payload for matching cache order. |
| Selected Alpha hidden by filtering to unselected Beta | Shows the zero-selection notice, sends no save and does not continue. | Saves cached Alpha and continues. |
| Selected Alpha and Beta, filtered to Beta | Saves Beta only and continues. | Saves both cached models and continues. |
| Nozzle 0.6 selected before 0.4 | Serializes DOM order as `0.4;0.6`. | Serializes cached insertion order as `0.6;0.4`. |
| Duplicate profile appended | Counts and serializes both checked DOM inputs. | Serializes the single cached nozzle entry. |
| Selection made after a zero-selection notice | Saves and continues, while the existing notice stays visible until actual `ShowNotice(0)` is called. | The initial empty save did not show that notice. |

These outcomes characterize existing behavior. The suite does not decide whether omission of filtered selections is intended product behavior. It preserves the distinction so a later change or rebase cannot silently erase it.

“Continue” means a call to `window.open("../22/index.html", "_self")` on page 21, or a `user_guide_finish` message with `data.action = "finish"` on page 24. The native and navigation boundaries are recorders, so these tests establish attempted calls, ordering and return/error propagation, not native persistence or actual navigation.

## Execution environment and original collaborators

The harness loads each page's complete original HTML in pinned jsdom 26.1.0. It serves the original common, page-specific and dark CSS bytes through an offline resource loader. It executes the external and inline scripts in their original order, using real bundled jQuery 3.6.0, JSON2, translation data and guide helpers.

Page 21 includes its original `test.js` and `common.js`; page 24 comments them out, and the harness preserves that difference. Both original final inline scripts establish the lexical `pModel` and `ModelNozzleSelected` bindings. They are not replaced with window properties.

The original `HandleStudio`, `HandleModelList`, `CheckBoxOnclick`, vendor selection helpers, inline `textInput`, `FilterModelList`, `OnExit`, `ShowNotice`, `SendWXMessage` and `IsInSlicer` run as appropriate for each scenario. Each entrypoint operation and direct `OnExit` operation has a fresh DOM/VM realm. A repeated profile is loaded only in the explicitly named duplicate-profile scenario.

The boundaries replaced by the harness are:

- `window.wx.postMessage`, recording the original serialized JSON string and injected transport failures.
- `window.open`, recording navigation arguments and an injected failure.
- The clock used for deterministic sequence IDs.
- Interval scheduling, recording the original dark-mode timer registration.
- Resource loading, serving only exact retained local CSS bytes.
- Event delivery in jsdom's `outside-only` mode. The harness explicitly runs original `onload`/accept attribute text and invokes original checkbox/input handlers.

This is a DOM implementation running in Node VM realms. It does not render browser layout. Notice assertions use computed `display`, not layout-dependent jQuery visibility. It does not test native WX persistence, media, real network traffic, operating-system navigation, or automatic browser event-handler dispatch.

The actual original UA gate is retained. A UA containing `BBL-Slicer` reaches the native recorder. The nonmatching-UA scenario verifies that messages are dropped by the real helper while a positive `OnExit` count still allows page 21's navigation call.

## Corpus and controls

The explicit fixture table contains 29 scenarios expanded into 56 page cases. It covers empty and unselected profiles, existing selections, checkbox toggles, vendor all/none operations, multiple nozzles and vendors, filtering and restoring hidden selections, selection ordering, repeated entrypoint calls, notice persistence/dismissal, duplicate profile markup, model-name collisions across vendors, UA gating, missing native support, and partial effects when save, finish or navigation boundaries throw.

Each page case runs an entrypoint operation and a separate direct call to actual `OnExit`. The entrypoints return `undefined`; the direct calls assert the numeric count without altering the entrypoint's callee. Multiphase scenarios retain their own state between phases.

Two full-source controls run the same corpus:

1. The untouched upstream-reference page scripts, with the same frozen fork HTML, CSS and helpers. This isolates the two page-script changes; it is not a reconstruction of the entire upstream application.
2. Complete fork scripts with only the changed entrypoint call and the page 21 comment formatting restored. Every resulting byte equals the corresponding upstream script after CRLF-to-LF normalization only.

The controls use separately specified expected entrypoint outcomes. Their direct `OnExit` operations retain the fork oracle, since that function is unchanged between these source versions. The runner requires identical observations in every field without a declared difference and requires all declared differences to occur. These comparisons are finite regression evidence, not universal equivalence or TurboLean refinement proofs.

Four semantic mutations are applied separately to each complete page script:

| Mutation | Intended failing observation |
|---|---|
| Change the entrypoint guard to `nChoose >= 0` | A zero-selection call incorrectly continues. |
| Change actual `OnExit` to return zero after a positive save | The direct count and entrypoint continuation fail. |
| Include unchecked checkboxes in the selection query | An unselected profile incorrectly saves nozzles and continues. |
| Replace the nozzle separator with a comma | The explicit multi-nozzle payload fails. |

Each mutant must exit through actual failed assertions in its intended case. Syntax failures, missing dependencies, setup exceptions and unrelated process failures do not qualify as rejected mutants. Controls and mutants receive no additional original-source coverage credit.

## Frozen result

The completed report is `build/guide-characterization/RESULT.json`, SHA256:

`f13511159407bdcca856bff2defd42cd080ab0c9c02a0a7c15e4ff2a048c9401`

Its positive result is `runs/fork.json`, SHA256:

`2eb7402a1063649580b5ded0632cfd2a1f441ca58053a9f95aadf67723529b5c`

Independent root review passed with no evidence blockers. The exact receipt is retained in [review.json](review.json), SHA256 `861408103f039611a9fdf9bcf05a5fc6fa4c9f26622959466c640313a1285b04`. The review verified every artifact and fixture binding, the original Git sources, subprocess streams and DOM dependency archives. It independently recomputed the semantic observations, finite comparisons and intended mutant failures, then reparsed the original scripts and checked all six exact AST/V8 joins. The coverage, platform and native-boundary limits below remain unchanged.

| Measurement | Result |
|---|---:|
| Logical scenarios | 29 |
| Page cases | 56 |
| Entry/direct operations | 112 |
| Phase observations | 124 |
| Passing assertions | 2,516 |
| Phase behavior and state assertions | 1,060 |
| Setup and source-integrity assertions | 1,456 |
| Changed entrypoints executed | 2 |
| Actual `OnExit` and `ShowNotice` dependency bodies executed | 4 |
| Observed V8 ranges in those six bodies with positive counters | 26 of 26 |
| Finite original/control comparisons | 248 |
| Expected differing entry-phase observations in each control | 28 |
| Semantic mutants rejected | 8 |

The two changed entrypoints account for four of the observed ranges; the two `OnExit` bodies and two `ShowNotice` bodies account for the other 22. V8 ranges are not a CFG branch, statement or line denominator. No whole-file or whole-custom-source 100% coverage is claimed. The rebase gate remains false.

Both changed entrypoints have positive and zero-selection behavior cases and error-propagation cases. The raw profile and exact AST joins are retained separately so the executed source and measured function extents can be audited directly.

## Evidence identities

`fixtures/sources.json` and `RESULT.source_bindings` bind all 14 original script, HTML and CSS inputs to frozen Git blob IDs, byte lengths and SHA256 values. The runner verifies those values against `git show` and checks present working-tree source against the same bytes.

The run uses the preserved Node v24.22.3 executable, SHA256 `acbe4b8d9153b841ed0697cbfc4f93e767386620edb745ab9358306c0a6f31aa`. The actual Acorn 8.18.0 parser source is retained with SHA256 `fc3ed7b81e58464715d0291402892f22c3d86ea75302645a330390f85d8015c9`. The parser is obtained through Node's undocumented bundled-module exposure, tied to that exact executable.

The DOM lock file pins 39 packages. `dependency-provenance.json` verifies the integrity of all retained archives and exact equality of all 1,233 installed archive members. The primary jsdom metadata is retained. `dependency-files.json` and `dependency-links.json` bind the installed tree and its internal command link. No package-signature verification is claimed.

The positive report binds 1,367 artifacts, eight executed/read test inputs and all stdout/stderr streams and exit statuses from 13 subprocesses. Key evidence files are:

- `inventory.json` and `parser-source.cjs` for source parsing and function extents.
- `v8-precise-raw.json.gz` and `coverage-observations.json` for original-source V8 records and joins.
- `runs/fork.json` for every assertion and observed phase.
- `finite-comparisons.json` for all 248 paired comparisons.
- `mutation-controls.json` and `runs/` for the eight exact mutants and their intended assertion failures.

The `preparation/` development runs are explicitly uncredited. The positive profile is collected before any mutated-source execution. The README, summary document and independent-review receipt were added after execution and are not part of the executed fixture set.

## Reproduce and verify

From the repository root, a fresh execution can reuse the retained Node and DOM dependency evidence without installing packages again:

```bash
python3 tests/flashforge/guide/run.py \
  --build-dir build/guide-characterization-rerun \
  --node build/guide-characterization/node-runtime \
  --dependency-evidence build/guide-characterization
```

The runner refuses to overwrite an existing report or execution directory. A rerun has its own source snapshots, subprocess streams, raw profile, controls, mutations and artifact inventory.

For a smaller offline integrity check of the existing evidence, run:

```bash
python3 - <<'PY'
import hashlib, json, os
from pathlib import Path

base = Path('build/guide-characterization')
report_bytes = (base / 'RESULT.json').read_bytes()
if hashlib.sha256(report_bytes).hexdigest() != 'f13511159407bdcca856bff2defd42cd080ab0c9c02a0a7c15e4ff2a048c9401':
    raise SystemExit('Frozen report hash mismatch')
report = json.loads(report_bytes)
for relative, expected in report['artifact_sha256'].items():
    actual = hashlib.sha256((base / relative).read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit('Artifact mismatch: ' + relative)
for relative, expected in report['fixture_files_sha256'].items():
    actual = hashlib.sha256(Path(relative).read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit('Fixture mismatch: ' + relative)
for relative, target in report['dom_implementation']['dependency_symlinks'].items():
    if os.readlink(base / 'dependencies' / relative) != target:
        raise SystemExit('Dependency link mismatch: ' + relative)
print('Verified', len(report['artifact_sha256']), 'artifact hashes and',
      len(report['fixture_files_sha256']), 'fixture bindings')
PY
```

That command verifies integrity only. It does not reexecute the tests or independently assess the semantic oracle.
