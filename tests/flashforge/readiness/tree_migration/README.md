# Immutable-tree migration and deletion decision map

This map accounts for **all 7,382 original contribution/deletion obligations**:
**5,869 deletions** and **1,513 surviving custom paths**. It compares exact Git
leaf identities at three immutable commits. It performs no merge or rebase,
selects no resolution, changes no branch/index/source, and adds no execution
coverage.

| Role | Commit | Root tree | Leaf entries |
| --- | --- | --- | ---: |
| Coherent content reference | `70931e5321fa66966a5bfb251efca0e82307d427` | `5ddc84bdc772b8fdbad6a18193715f8673e0ca1a` | 11,286 |
| Original fork snapshot | `c45cc8216c184574c36873314ae7caea67c7a1ad` | `220290836e8204f0d00221a602d18a05ffad4865` | 6,582 |
| Pinned upstream target | `cb660ecfa5cd3913dcda7a73f892801bf3359d31` | `51fc4d0b6c66e3176107fa5006bd6063ba878072` | 22,859 |

The frozen `scope.json` is validated against the complete base-to-fork tree
delta. Every `before` and `after` identity, path, status and enabled obligation
must agree. A separate `git diff-tree --no-renames` check independently verifies
the complete path/status set. Identity includes **mode, object kind and object
OID**, so executable bits, symlinks and submodules are not reduced to payload
equality. Seven current obligations contain mode differences.

## Exact partition

| Target relationship at the same exact path | Added by fork | Modified by fork | Deleted by fork | Total | Decision dependency |
| --- | ---: | ---: | ---: | ---: | --- |
| Target still equals the content reference | 661 | 35 | 274 | **970** | The original leaf delta is mechanically separable at this path; integration and deletion intent still require review. |
| Target already equals the fork | 1 | 0 | 0 | **1** | No original leaf payload change is needed for identity equality; caller/resource integration remains unproved. |
| Fork and target both omit the leaf | 0 | 0 | 1,098 | **1,098** | Review removal intent, consumers and possible relocation. |
| Fork and target added different entries at a new path | 503 | 0 | 0 | **503** | Determine ownership and integrate the competing implementation/resource semantics. |
| Fork and target changed the original entry differently | 0 | 252 | 0 | **252** | Review hunks, interfaces and behavior; byte identities cannot select a result. |
| Fork modified an entry that target removed | 0 | 61 | 0 | **61** | Determine whether upstream removed, replaced or relocated the feature before porting it. |
| Fork removed an entry that target changed | 0 | 0 | 4,497 | **4,497** | Decide deletion intent against the newer upstream implementation/resource. |
| **Total** | **1,165** | **348** | **5,869** | **7,382** | No class is a conflict-resolution decision. |

The single identical surviving entry is
`resources/profiles/Flashforge/Flashforge Adventurer A5_cover.png`.

The 1,513 survivors retain every frozen scope category: 271 native paths,
747 printer-profile paths, 403 resources/documentation paths, 41 scripts/web
paths, 37 web resources, 13 build/CI paths and one existing-test change. Verified
dependency copies and historical upstream reuse retain their integration
obligations. They are not subtracted from this tree map.

## Deletion decisions remain explicit

Of the 5,869 deletions, **274** still address the unchanged original upstream
entry, **1,098** are also absent at the target, and **4,497** address an entry
upstream has changed. These three groups are exhaustive and disjoint.

The deletion category totals are 5,807 printer-profile paths, 58
resource/documentation paths, three native paths and one build/CI path. Of the
4,497 upstream-modified deletion paths, 4,493 are printer profiles. The remaining
four are `.github/workflows/check_locale.yml`, `src/OrcaSlicer.cpp`,
`src/OrcaSlicer.hpp` and `src/OrcaSlicer_app_msvc.cpp`.

This inventory does not decide whether vendor pruning should be retained,
whether a removed feature has a replacement, or whether a renamed entry should
be deleted under its new name. Those are behavior, product-support and packaging
decisions. The map makes their source identities and dependencies reviewable.

## Rename, copy and namespace uncertainty

**108 obligations** have an exact complete identity at another path in at least
one compared tree. There are **144 correspondence groups**. **31 obligations**
have nonunique identity correspondence, accounting for 39 groups in which the
source or destination tree contains duplicate entries with that identity.

Each hint records its origin/destination tree, other paths, identity
multiplicity, and whether the same original path also retains that identity.
These observations can identify possible moves or copies, but **none proves a
rename or copy**. A unique equal object can still be a copy; a changed-content
rename may have no equal object anywhere. No similarity or directory-rename
heuristic is used to alter the exact-path partition.

There are **33 casefold peer observations**, including differing `FlashForge`
versus `Flashforge` spelling and `.STL` versus `.stl` assets. Fifteen occur in the
970 entries whose exact target path is unchanged from the content reference.
They require namespace review before any cross-platform application of a delta.
Python casefold is an advisory comparison, not an executed Windows/macOS
filesystem equivalence test. No current obligation has a target file/directory
ancestor conflict; the mapper and tests retain that distinction explicitly.

## Relation to the retained merge preflight

The supplied preflight has **5,334 unmerged paths** and 5,439 conflict messages.
Of its paths, **5,252** occur in the original scope and **82** are outside that
exact base-to-fork leaf delta. The map preserves all 82 as separate context rows
with their three tree identities. It does not invent an original contribution
for them or drop them from migration review.

**22 of the 970 exact-path-separable obligations are still unmerged in the
retained rename-aware preflight.** Five both-absent leaves are also reported
unmerged. This is why same-path identity classifications cannot be treated as a
resolved merge or used to replace rename-aware review.

The preflight's conflict classes are aggregate counts. The map records whether
each exact path appears in its unmerged set; it does not infer a per-path
conflict class from those aggregate counts. The preflight command is recorded
as provenance and is **not executed** by this mapper.

## Review dependencies

Each path row names its additional decision dependencies. All rows retain four
common prerequisites: the unchanged original-source completion gate, explicit
reconciliation of the later repair overlay, consumer/resource integration
checks, and native platform validation. Additional dependencies distinguish
semantic hunk integration, upstream removal/relocation, deletion policy, new
path ownership, file mode/kind differences, case-sensitive namespace issues,
and retained preflight conflicts.

The map contains the original fork snapshot, not the subsequent repair branch.
The OBJ/GLB, profile-default, text-control, packaging and build repairs must be
carried as an explicit later overlay when integration is authorized and the
required evidence is available. No resolution, acceptance of deletions, or
replay strategy is selected here.

## Files and reproduction

- `summary.json`: compact counts, tree/input identities, preserved preflight
  totals, invariants and checksums of the detailed map.
- `path-map.json.gz`: one row per original obligation, plus the 82 outside-scope
  preflight context rows; exact identities and decision dependencies included.
- `preflight-input.json.gz`: byte-preserving compressed copy of the supplied
  preflight receipt, including its original raw-log SHA-256.
- `map_trees.py`: standard-library-only metadata reader and deterministic report
  writer. It uses `git ls-tree`, `rev-parse`, `for-each-ref` and `ls-files`; no
  original source/profile blob body is required.
- `test_map_trees.py`: 14 partition/provenance/namespace tests. These check all
  seven relationships, mode/symlink/gitlink distinctions, unusual path bytes,
  ambiguous and unique object correspondences, file/directory and case peers,
  tampered inputs, complete real-corpus accounting and the unchanged Git state.

```sh
python -m unittest discover \
  -s tests/flashforge/readiness/tree_migration -p 'test_*.py' -v
python tests/flashforge/readiness/tree_migration/map_trees.py \
  --output /tmp/orca-tree-migration.json.gz \
  --summary /tmp/orca-tree-migration-summary.json
```

The three pinned commit and recursive tree objects must already be present.
Optional Git locks and lazy fetching are disabled for the reader. Generation
checks that HEAD, all refs, index entries, scope bytes and preflight bytes are
unchanged. Writing the report files is separate from Git integration. The
report commit records evidence only and does not migrate the application.
