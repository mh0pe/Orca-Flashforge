# Remaining default-pointer equivalence census

This follow-up examines the **22 incompatible process defaults** and **32
filament defaults naming templates** left after the sixteen reference repairs.
It finds **no unambiguous settings-preserving pointer repair**. No profile,
numerical setting, compatibility list, vendor manifest, or original report was
changed by this follow-up.

| Default references | Result |
| --- | --- |
| 22 process defaults | No compatible candidate has equal inherited configured settings. |
| 25 filament defaults | No compatible candidate has equal inherited configured settings. |
| 7 filament defaults | Several compatible products have equal settings and the same inherited filament ID. Product identity is ambiguous. |

The full machine/default/candidate mapping is in `summary.json`. The compressed
`census.json.gz` additionally contains every eligible comparison, all differing
setting keys, concrete value witnesses, full differences for process candidates
sharing the intended class and layer height, source hashes, and recovered public
input provenance. These are new files; the original sixteen-witness reports are
frozen.

## What was compared

The existing auditor resolves the 800 declared configurations in manifest order,
including local inheritance and global filament-library fallback. This census
then considers **140 instantiated process profiles** and **532 instantiated
filament profiles** across all three bundled vendors. It does not enroll any of
the 40 dormant profiles. The full bundle still has 888 files, including all 747
custom profile obligations.

The selected machine must occur as a complete name in the candidate's effective
`compatible_printers` list, or the list and condition must both be empty. This
preserves normal/HF and nozzle-variant distinctions. Expression-only candidates
would remain unevaluated; there are none for these 54 references. Unrestricted
global-library candidates are included conservatively. Runtime alias exclusions
could remove candidates, never establish an absent equality. No replacement is
selected from this pool.

The comparison removes only the metadata fields routed outside the config by
`ConfigBase::load_from_json` and the exact UI/identity exclusions in
`Preset.cpp::profile_print_params_same`. The latter exclusion list is extracted
and checked against the current source when the census runs. The remaining
inherited JSON values must match exactly, including value types and
missing-versus-present distinctions. Numeric normalization, implicit ConfigDef
defaults, compatibility expressions and legacy substitutions are not executed.

There are **1,696 eligible candidate comparisons**. The **1,638 unequal
comparisons** each have at least one witness where the differing value exists
explicitly on both sides and its option is declared by the current
`PrintConfigDef`. The remaining **58 equality comparisons** belong to the seven
ambiguous filament references. This evidence establishes why a pointer-only
repair cannot preserve the supplied settings and identify the intended product.
It is an offline integration result, not native application coverage or print
quality validation.

## Process findings

Similar Standard labels do not imply equal settings. Several exact class and
layer-height descendants exist, but they deliberately override the inherited
process. Examples from the complete report:

| Machine and compatible process | Explicit setting difference from the current default |
| --- | --- |
| A5 0.25, `0.12mm Standard @FF Adventurer A5 0.25 nozzle` | `infill_wall_overlap`: `50%` to `15%`; `only_one_wall_top`: `0` to `1`. Three configured settings differ. |
| AD5X 0.4, `0.20mm Standard @FF AD5X` | `infill_wall_overlap`: `50%` to `15%`. Twenty-four configured settings differ. |
| Guider4 0.6, `0.30mm Standard @FF G4 0.6 nozzle` | `infill_wall_overlap`: `40%` to `20%`. Forty-eight configured settings differ. |
| Guider4 0.4 HF, `0.20mm Standard @FF G4 HF` | `support_top_z_distance`: `0.2` to `0.16`. Twenty-six configured settings differ. |

The MyKlipper/MyToolChanger 0.2 defaults currently point at a 0.20 mm Standard
process compatible with 0.4/0.6/0.8 machine variants; no compatible process has
the same class and layer height. Guider4 and Guider4 Pro 0.6 HF and 0.8 HF also
have no compatible candidate with the current 0.30 mm Standard class and layer
height. Their current references point to a G3U 0.6 process. Choosing a different
process would require a deliberate behavior choice, not a recovered pointer
correction.

## Filament ambiguity

For each of **Adventurer 5M and Adventurer 5M Pro at 0.4, 0.6 and 0.8**, the
following eight products are compatible descendants of `Flashforge Generic
PLA`, have equal compared settings, and inherit the same `filament_id`:

- Flashforge HS PLA
- Flashforge PLA Basic
- Flashforge PLA Color Change
- Flashforge PLA Galaxy
- Flashforge PLA Luminous
- Flashforge PLA Metal
- Flashforge PLA Pro
- Flashforge PLA Sparkle

For **Guider 3 Ultra 0.4**, the equal-settings descendants of `Flashforge Generic
PLA @G3U` include all eight products with ` @G3U` appended, plus `Flashforge PLA
Matte @G3U` and `Flashforge PLA Silk @G3U`. Neither the generic template name nor
the shared inherited filament ID identifies one of these ten products. Selecting
the first matching descendant would silently make a material choice.

The other 25 machine/template pairs have no equal-settings candidate. The full
census records all comparisons instead of recommending a nearest material.

## APK reversing reuse

The supplied source-closure archive is pinned to SHA-256
`af3ddde18f62c063cf33dcf12785f213a36ac57cc1dc453b22600688b3da73ae`.
The follow-up opens only the recipe's public-source provenance and its
`public-input-blobs`. Among the 719 source paths needed by this census, **677
current payloads** exactly match recovered public inputs, **612 paths** match a
recipe leaf, and **560 complete ordered inheritance chains** match. Every matched
payload is checked byte for byte against the archived public blob, and the full
report preserves its public origin commit/path/hash.

These matches establish source correspondence for the input comparisons. They
do not identify intended material choices. APK target profiles, target-derived
overrides, mobile recipe policies and proprietary native results are not inputs
to the comparison. A leaf match without an ordered-chain match is not treated as
an equivalent inherited configuration. No APK private payload is committed.

## Reproduction and guard tests

```sh
python -m unittest discover -s tests/flashforge/profile_contracts/default_pointers -p 'test_*.py' -v
python tests/flashforge/profile_contracts/default_pointers/audit_defaults.py \
  --archive /path/to/FlashStudio-Orca-Source-Closure-20261207.zip \
  --output /tmp/default-pointer-census.json.gz \
  --summary /tmp/default-pointer-summary.json
```

The archive is optional for ordinary local/CI use. Omitting it reruns the full
bundled-profile comparison without the recovered-source provenance step.
Twelve tests cover unsafe equality shortcuts and the real corpus: missing versus
null, booleans versus numbers, complete nozzle variant names, unevaluated
conditions, identity fields versus print settings, ambiguous material IDs,
process-class and original-nozzle mismatches, all 54 references, all 1,638 concrete mismatch witnesses,
the exact ambiguous product lists, and the A5 overlap/top-wall regression.

The result calls for retaining the native invalid-default suppression and
diagnostics already implemented by the profile-loading repair. Selecting new
default materials or intentionally different process settings is a separate
maintainer/product decision. This report does not claim those 54 declarations
have become valid.
