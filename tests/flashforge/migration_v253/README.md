# Flashforge profile-default migration

The application uses OrcaSlicer v2.5.3, commit
`40c05129f566f3aef354ef4f9a6b3761fc678365`, with a bounded default-reference
overlay. The source evidence and original-source coverage gate remain separate.
This directory does not change the frozen original scope, denominator, assessor,
accepted coverage, or rebase eligibility.

## Decision contract

`profile-default-decisions.json` contains exactly one decision for each of the
119 unresolved default references in the preserved original native receipt.
The original receipt is copied byte-for-byte into `inputs/` and checked against
SHA-256 `b80b5802c208e2ebd09e23e61a26ee5de0ce10ad39a8a727031c1c40c6705e8d`.

| Disposition | References | Meaning |
| --- | ---: | --- |
| Adopt the pinned upstream mapping | 76 | The target owner declares a selectable, explicitly compatible default. Model material renames use only the successor's own `renamed_from`. |
| Align a machine with its declared model material | 8 | Exactly one compatible material of the same family appears in the upstream model's `default_materials`. |
| Remove an incompatible model-default reference | 33 | No declared variant supports that default. The material preset and its compatibility list remain available and unchanged. |
| Leave a process unspecified | 2 | The two Custom 0.2 mm printers have several valid quality tiers and no unique source-backed replacement. Their leaf default becomes empty. |

The eight machine selections are:

| Machine | Target filament |
| --- | --- |
| AD5X, Adventurer 5M, Adventurer 5M Pro, each 0.25 mm | `Generic PLA @FF AD5M 0.25 Nozzle` |
| Adventurer A5, 0.25 mm | `Generic PLA @FF Adventurer A5 0.25 nozzle` |
| Adventurer A5, 0.4, 0.6 and 0.8 mm | `Flashforge PLA Basic @FF Adventurer A5` |
| Guider 2s, 0.4 mm | `Generic PLA @Flashforge G3U` |

The A5 selections at 0.4, 0.6 and 0.8 mm adopt an explicitly model-declared
commercial Flashforge material in place of an incompatible Generic default.
That product change is recorded in every affected ledger row. No claim is made
that its print settings equal the old generic template's settings.

Removing the 33 unusable setup references leaves A5's two supported defaults
and six defaults each for Guider4 and Guider4 Pro. Every declared variant of
these models still has at least one compatible setup material. No preset,
printer variant, alias, identity, tuning value, or compatibility list is deleted
or widened by this overlay.

`MyKlipper 0.2 nozzle` and `MyToolChanger 0.2 nozzle` receive an explicit empty
`default_print_profile` on the leaf. This overrides the incompatible inherited
0.20 mm Standard process without changing sibling printers. The pinned native
`PresetBundle.cpp` skips empty preferred process names and later invokes
`update_compatible(PresetSelectCompatibleType::Always)`. This retains the host's
compatibility selection; it is neither a fixed quality-tier selection nor a
claim that the UI forces a user prompt. The ledger binds that source and
`Preset.cpp` by Git blob and SHA-256 identities.

## Reproduction and validation

From the repository root:

```sh
python3 tests/flashforge/migration_v253/profile_defaults.py
python3 -m unittest discover -s tests/flashforge/migration_v253 -p 'test_profile_defaults.py' -v
```

The pinned upstream commit must be present in the Git object database. The
checker reads its profile inputs using `git show`, recomputes all 119 decisions,
checks the committed ledger, and verifies all 165 profile dependencies used by
the audit. Only the 13 affected profile leaves may contain the declared default
edits. The two sibling vendor manifests
receive version increments, Custom `02.04.00.10` and Flashforge `02.04.00.15`.
`--apply --write-ledger` can reproduce the overlay on the pinned source or an
already matching tree; it refuses independent edits to these files.

The source check covers 125 remaining default references in the affected
fields, with zero incompatible references and two deliberately unspecified
process defaults. It uses exact system-printer names and literal inherited
JSON. It refuses compatibility expressions, native include composition, and
unrestricted library alias exclusions that would require a native evaluator.
Raw `renamed_from` belongs to its declaring preset and is never inherited for
identity matching.

This check does not establish native normalized settings equality, slicing
output equivalence, print quality, hardware support, or original-source
execution coverage. Native profile checks and the full application build are
separate acceptance requirements:

```sh
./scripts/check_profile.sh --base 40c05129f566f3aef354ef4f9a6b3761fc678365 --work-dir /tmp/orca-v253-profile-check
```

The 16 focused Python tests pass. Profile authoring dry runs for `normalize`,
`update-index` and `generate-id` report no further changes for either vendor.
The whole-tree profile tool checks 72 vendors with zero errors or warnings.

The full upstream `check_profile.sh` run passes all seven stages: profile tool,
version bump, legacy compatibility, system validation, slicing, filament
subtypes and custom profiles. The slice sweep completes 1,336 slices across
1,201 printer presets, 10 additional process presets, 124 additional filament
presets and one by-object case. All 11 retained legacy fixture versions pass.
The command, per-stage results and validator SHA-256 are recorded in
`validation/full-check-profile.json`, alongside the actual command log.

That run uses the official published nightly profile validator obtained by the
upstream script. It qualifies the edited resource tree against that validator;
it is not a rebuilt Release host for this migration, native execution of the
new C++ tests, physical-printer validation or original-source gate completion.
